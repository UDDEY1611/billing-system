"""Restrict auth lookup to reads and add controlled tenant registration.

Revision ID: 005_narrow_auth_lookup
Revises: 004_verified_rls_context
"""

import os
import re

from alembic import op
import sqlalchemy as sa

revision = "005_narrow_auth_lookup"
down_revision = "004_verified_rls_context"
branch_labels = None
depends_on = None

AUTH_TABLES = ("users", "restaurant", "restaurant_memberships")
REGISTRATION_TABLES = (
    "users",
    "restaurant",
    "restaurant_memberships",
    "restaurant_subscriptions",
)

REGISTRATION_FUNCTION_SQL = r"""
CREATE OR REPLACE FUNCTION app_private.register_restaurant_owner(
    p_username text,
    p_email text,
    p_password_hash text,
    p_full_name text,
    p_phone text,
    p_restaurant_name text,
    p_restaurant_address text
)
RETURNS TABLE (
    created_user_id integer,
    created_restaurant_id integer,
    created_tenant_id varchar
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_user_id integer;
    v_restaurant_id integer;
    v_tenant_id varchar(64);
    v_now timestamp without time zone;
    v_trial_end timestamp without time zone;
BEGIN
    IF p_username IS NULL
       OR p_username <> btrim(p_username)
       OR p_username !~ '^[A-Za-z0-9_.-]{3,50}$' THEN
        RAISE EXCEPTION 'Invalid registration username' USING ERRCODE = '22023';
    END IF;
    IF p_email IS NULL
       OR p_email <> lower(btrim(p_email))
       OR p_email !~ '^[^[:space:]@]+@[^[:space:]@]+[.][^[:space:]@]{2,}$'
       OR length(p_email) > 120 THEN
        RAISE EXCEPTION 'Invalid registration email' USING ERRCODE = '22023';
    END IF;
    IF p_password_hash IS NULL
       OR p_password_hash !~ '^\$argon2(id|i|d)\$'
       OR length(p_password_hash) > 255 THEN
        RAISE EXCEPTION 'Invalid registration password hash' USING ERRCODE = '22023';
    END IF;
    IF p_full_name IS NOT NULL AND length(p_full_name) > 100 THEN
        RAISE EXCEPTION 'Invalid registration name' USING ERRCODE = '22023';
    END IF;
    IF p_phone IS NOT NULL AND p_phone !~ '^[0-9+]{7,20}$' THEN
        RAISE EXCEPTION 'Invalid registration phone' USING ERRCODE = '22023';
    END IF;
    IF p_restaurant_name IS NULL
       OR p_restaurant_name <> btrim(p_restaurant_name)
       OR length(p_restaurant_name) < 1
       OR length(p_restaurant_name) > 100 THEN
        RAISE EXCEPTION 'Invalid restaurant name' USING ERRCODE = '22023';
    END IF;
    IF p_restaurant_address IS NOT NULL AND length(p_restaurant_address) > 255 THEN
        RAISE EXCEPTION 'Invalid restaurant address' USING ERRCODE = '22023';
    END IF;

    v_tenant_id := 'rest_' || replace(pg_catalog.gen_random_uuid()::text, '-', '');
    v_user_id := pg_catalog.nextval(
        pg_catalog.pg_get_serial_sequence('public.users', 'id')
    )::integer;
    v_restaurant_id := pg_catalog.nextval(
        pg_catalog.pg_get_serial_sequence('public.restaurant', 'id')
    )::integer;
    v_now := pg_catalog.timezone('UTC', pg_catalog.clock_timestamp());
    v_trial_end := v_now + interval '14 days';

    INSERT INTO public.restaurant (
        id, tenant_id, owner_id, name, address, phone, email,
        tax_percent, service_charge_percent, parcel_charge_default,
        currency_symbol, receipt_footer, is_open, status, setup_completed,
        setup_step, plan_code, subscription_status, trial_ends_at,
        created_at, updated_at
    )
    VALUES (
        v_restaurant_id, v_tenant_id, v_user_id, p_restaurant_name,
        NULLIF(btrim(p_restaurant_address), ''), NULLIF(p_phone, ''), p_email,
        5.0, 0.0, 0.0, '₹', 'Thank you! Visit again.', true,
        'active', false, 1, 'free_trial', 'trial', v_trial_end, v_now, v_now
    );

    INSERT INTO public.users (
        id, tenant_id, restaurant_id, username, hashed_password, full_name,
        email, phone, role, is_active, is_verified, token_version,
        last_login, created_at, updated_at
    )
    VALUES (
        v_user_id, v_tenant_id, v_restaurant_id, p_username, p_password_hash,
        NULLIF(btrim(p_full_name), ''), p_email, NULLIF(p_phone, ''),
        'owner', true, false, 1, NULL, v_now, v_now
    );

    INSERT INTO public.restaurant_memberships (
        user_id, restaurant_id, tenant_id, role, is_active, created_at
    )
    VALUES (v_user_id, v_restaurant_id, v_tenant_id, 'owner', true, v_now);

    INSERT INTO public.restaurant_subscriptions (
        restaurant_id, tenant_id, plan_code, status, started_at,
        trial_ends_at, current_period_end, cancelled_at, notes
    )
    VALUES (
        v_restaurant_id, v_tenant_id, 'free_trial', 'trial', v_now,
        v_trial_end, v_trial_end, NULL, NULL
    );

    RETURN QUERY SELECT v_user_id, v_restaurant_id, v_tenant_id;
END
$function$;
"""


def policy_expressions(table_name):
    if table_name not in AUTH_TABLES:
        raise ValueError(f"Unsupported auth policy table: {table_name}")

    valid = "app_private.rls_context_is_valid()"
    is_super_admin = "current_setting('app.is_super_admin', true) = 'true'"
    auth_lookup = "current_setting('app.auth_lookup', true) = 'true'"

    if table_name == "restaurant_memberships":
        tenant_access = f"""
            tenant_id = current_setting('app.current_tenant_id', true)
            AND user_id::text = current_setting('app.current_user_id', true)
            AND restaurant_id::text = current_setting('app.current_restaurant_id', true)
        """
        select = f"{valid} AND ({is_super_admin} OR {auth_lookup} OR ({tenant_access}))"
        write = f"{valid} AND ({is_super_admin} OR ({tenant_access}))"
        return {
            "select": select,
            "insert": write,
            "update": write,
            "delete": write,
        }

    tenant_access = f"""
        tenant_id = current_setting('app.current_tenant_id', true)
        AND EXISTS (
            SELECT 1
            FROM public.restaurant_memberships m
            WHERE m.user_id::text = current_setting('app.current_user_id', true)
              AND m.restaurant_id::text = current_setting('app.current_restaurant_id', true)
              AND m.tenant_id = {table_name}.tenant_id
              AND m.is_active = true
        )
    """
    write = f"{valid} AND ({is_super_admin} OR ({tenant_access}))"
    select = write
    if table_name in ("users", "restaurant"):
        select = f"{valid} AND ({is_super_admin} OR {auth_lookup} OR ({tenant_access}))"
    return {
        "select": select,
        "insert": write,
        "update": write,
        "delete": write,
    }


def _role_names():
    roles = {
        "app": os.getenv("POSTGRES_APP_USER", "uh_pos_app"),
        "migration": os.getenv("POSTGRES_MIGRATION_USER", "uh_pos_migration"),
        "security_owner": os.getenv(
            "POSTGRES_SECURITY_OWNER", "uh_pos_security_owner"
        ),
        "registration_owner": os.getenv(
            "POSTGRES_REGISTRATION_OWNER", "uh_pos_registration_owner"
        ),
    }
    if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", role) for role in roles.values()):
        raise RuntimeError("PostgreSQL role names must use only letters, digits, and underscores.")
    if len(set(roles.values())) != len(roles):
        raise RuntimeError(
            "Application, migration, security-owner, and registration-owner "
            "roles must be distinct."
        )
    return roles


def _check_prerequisites(bind, roles):
    inspector = sa.inspect(bind)
    if "app_private" not in inspector.get_schema_names():
        raise RuntimeError("The app_private schema from migration 004 must exist.")
    missing_tables = set(REGISTRATION_TABLES) - set(inspector.get_table_names())
    if missing_tables:
        raise RuntimeError(
            f"Registration security migration requires existing tables: {sorted(missing_tables)}"
        )

    role_rows = bind.execute(
        sa.text(
            """
            SELECT rolname, rolsuper, rolbypassrls, rolcanlogin,
                   rolcreatedb, rolcreaterole, rolinherit
            FROM pg_roles
            WHERE rolname IN (:app, :migration, :security_owner, :registration_owner)
            """
        ),
        roles,
    ).mappings()
    role_state = {row["rolname"]: row for row in role_rows}
    if set(role_state) != set(roles.values()):
        raise RuntimeError("A required app, migration, security-owner, or registration-owner role is missing.")

    app_role = role_state[roles["app"]]
    migration_role = role_state[roles["migration"]]
    security_owner = role_state[roles["security_owner"]]
    registration_owner = role_state[roles["registration_owner"]]
    for role_name, state in (
        ("application", app_role),
        ("migration", migration_role),
        ("security-owner", security_owner),
        ("registration-owner", registration_owner),
    ):
        if (
            state["rolsuper"]
            or state["rolbypassrls"]
            or state["rolcreatedb"]
            or state["rolcreaterole"]
            or state["rolinherit"]
        ):
            raise RuntimeError(
                f"The {role_name} role must be NOSUPERUSER, NOBYPASSRLS, "
                "NOCREATEDB, NOCREATEROLE, and NOINHERIT."
            )
    if not app_role["rolcanlogin"] or not migration_role["rolcanlogin"]:
        raise RuntimeError("Application and migration roles must be login roles.")
    if registration_owner["rolcanlogin"] or security_owner["rolcanlogin"]:
        raise RuntimeError("Security-owner and registration-owner roles must be NOLOGIN.")

    unexpected_registration_members = bind.execute(
        sa.text(
            """
            SELECT member_role.rolname
            FROM pg_auth_members m JOIN pg_roles grantor_role ON grantor_role.oid = m.grantor
            JOIN pg_roles member_role ON member_role.oid = m.member
            WHERE m.roleid = (SELECT oid FROM pg_roles WHERE rolname = :registration_owner)
              AND member_role.rolname <> :migration AND NOT (member_role.rolname = 'postgres' AND member_role.rolsuper AND grantor_role.rolname = 'supabase_admin')
            """
        ),
        roles,
    ).scalars().all()
    if unexpected_registration_members:
        raise RuntimeError(
            "Only the migration role may be a member of registration-owner."
        )

    for privileged_role in ("security_owner", "registration_owner"):
        if bind.execute(
            sa.text("SELECT pg_has_role(:app, :privileged_role, 'MEMBER')"),
            {**roles, "privileged_role": roles[privileged_role]},
        ).scalar_one():
            raise RuntimeError(
                f"The application role must not be a member of {privileged_role}."
            )
        if not bind.execute(
            sa.text("SELECT pg_has_role(:migration, :privileged_role, 'MEMBER')"),
            {**roles, "privileged_role": roles[privileged_role]},
        ).scalar_one():
            raise RuntimeError(
                f"The migration role must be able to SET ROLE to {privileged_role}."
            )

    sequences = {}
    for table_name in (*AUTH_TABLES, "restaurant_subscriptions"):
        catalog_state = bind.execute(
            sa.text(
                """
                SELECT c.relrowsecurity, c.relforcerowsecurity, r.rolname AS owner
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                JOIN pg_roles r ON r.oid = c.relowner
                WHERE n.nspname = 'public' AND c.relname = :table_name
                """
            ),
            {"table_name": table_name},
        ).mappings().one()
        if not catalog_state["relrowsecurity"] or not catalog_state["relforcerowsecurity"]:
            raise RuntimeError(f"RLS and FORCE RLS must already be enabled on {table_name}.")
        if catalog_state["owner"] == roles["app"]:
            raise RuntimeError(f"The application role must not own protected table {table_name}.")
        if catalog_state["owner"] == roles["registration_owner"]:
            raise RuntimeError(
                f"The registration-owner role must not own protected table {table_name}."
            )

    for table_name in REGISTRATION_TABLES:
        sequence = bind.execute(
            sa.text(
                """
                SELECT n.nspname AS schema_name, c.relname AS sequence_name
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE c.oid = pg_catalog.pg_get_serial_sequence(:table_name, 'id')::regclass
                """
            ),
            {"table_name": f"public.{table_name}"},
        ).mappings().one_or_none()
        if not sequence:
            raise RuntimeError(f"Could not find the id sequence for public.{table_name}.")
        sequences[table_name] = sequence
    return sequences


def _replace_auth_policies(roles):
    registration_owner = roles["registration_owner"]
    app = roles["app"]

    for table_name in AUTH_TABLES:
        op.execute(sa.text(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY"))
        for policy in (
            f"tenant_isolation_{table_name}",
            f"tenant_select_{table_name}",
            f"tenant_insert_{table_name}",
            f"tenant_update_{table_name}",
            f"tenant_delete_{table_name}",
            f"registration_insert_{table_name}",
        ):
            op.execute(
                sa.text(f"DROP POLICY IF EXISTS {policy} ON public.{table_name}")
            )

        expressions = policy_expressions(table_name)
        op.execute(
            sa.text(
                f"CREATE POLICY tenant_select_{table_name} ON public.{table_name} "
                f'FOR SELECT TO "{app}" USING ({expressions["select"]})'
            )
        )
        op.execute(
            sa.text(
                f"CREATE POLICY tenant_insert_{table_name} ON public.{table_name} "
                f'FOR INSERT TO "{app}" WITH CHECK ({expressions["insert"]})'
            )
        )
        op.execute(
            sa.text(
                f"CREATE POLICY tenant_update_{table_name} ON public.{table_name} "
                f'FOR UPDATE TO "{app}" USING ({expressions["update"]}) '
                f"WITH CHECK ({expressions['update']})"
            )
        )
        op.execute(
            sa.text(
                f"CREATE POLICY tenant_delete_{table_name} ON public.{table_name} "
                f'FOR DELETE TO "{app}" USING ({expressions["delete"]})'
            )
        )

    for table_name in ("users", "restaurant", "restaurant_memberships"):
        if table_name == "users":
            insert_check = """
                left(tenant_id, 5) = 'rest_'
                AND restaurant_id IS NOT NULL
                AND role = 'owner'
                AND is_active = true
                AND is_verified = false
            """
        elif table_name == "restaurant":
            insert_check = """
                left(tenant_id, 5) = 'rest_'
                AND owner_id IS NOT NULL
                AND status = 'active'
                AND plan_code = 'free_trial'
            """
        else:
            insert_check = """
                left(tenant_id, 5) = 'rest_'
                AND role = 'owner'
                AND is_active = true
            """

        op.execute(
            sa.text(
                f"CREATE POLICY registration_insert_{table_name} "
                f"ON public.{table_name} FOR INSERT TO \"{registration_owner}\" "
                f"WITH CHECK ({insert_check})"
            )
        )

    subscriptions_insert = """
        left(tenant_id, 5) = 'rest_'
        AND plan_code = 'free_trial'
        AND status = 'trial'
    """
    op.execute(
        sa.text(
            "DROP POLICY IF EXISTS tenant_isolation_restaurant_subscriptions "
            "ON public.restaurant_subscriptions"
        )
    )
    for operation in ("select", "insert", "update", "delete"):
        op.execute(
            sa.text(
                f"DROP POLICY IF EXISTS tenant_{operation}_restaurant_subscriptions "
                "ON public.restaurant_subscriptions"
            )
        )

    subscription_tenant_access = """
        tenant_id = current_setting('app.current_tenant_id', true)
        AND EXISTS (
            SELECT 1
            FROM public.restaurant_memberships m
            WHERE m.user_id::text = current_setting('app.current_user_id', true)
              AND m.restaurant_id::text = current_setting('app.current_restaurant_id', true)
              AND m.tenant_id = restaurant_subscriptions.tenant_id
              AND m.is_active = true
        )
    """
    subscription_write = f"""
        app_private.rls_context_is_valid()
        AND (
            current_setting('app.is_super_admin', true) = 'true'
            OR ({subscription_tenant_access})
        )
    """
    op.execute(
        sa.text(
            "CREATE POLICY tenant_select_restaurant_subscriptions "
            "ON public.restaurant_subscriptions "
            f'FOR SELECT TO "{app}" USING ({subscription_write})'
        )
    )
    op.execute(
        sa.text(
            "CREATE POLICY tenant_insert_restaurant_subscriptions "
            "ON public.restaurant_subscriptions "
            f'FOR INSERT TO "{app}" WITH CHECK ({subscription_write})'
        )
    )
    op.execute(
        sa.text(
            "CREATE POLICY tenant_update_restaurant_subscriptions "
            "ON public.restaurant_subscriptions "
            f'FOR UPDATE TO "{app}" USING ({subscription_write}) '
            f"WITH CHECK ({subscription_write})"
        )
    )
    op.execute(
        sa.text(
            "CREATE POLICY tenant_delete_restaurant_subscriptions "
            "ON public.restaurant_subscriptions "
            f'FOR DELETE TO "{app}" USING ({subscription_write})'
        )
    )

    op.execute(
        sa.text(
            "DROP POLICY IF EXISTS registration_insert_restaurant_subscriptions "
            "ON public.restaurant_subscriptions"
        )
    )
    op.execute(
        sa.text(
            "CREATE POLICY registration_insert_restaurant_subscriptions "
            "ON public.restaurant_subscriptions "
            f"FOR INSERT TO \"{registration_owner}\" WITH CHECK ({subscriptions_insert})"
        )
    )


def _create_registration_function(roles):
    registration_owner = roles["registration_owner"]
    security_owner = roles["security_owner"]
    signature = "text, text, text, text, text, text, text"

    op.execute(f'SET ROLE "{security_owner}"')
    op.execute(
        f'GRANT USAGE, CREATE ON SCHEMA app_private TO "{registration_owner}"'
    )
    op.execute("RESET ROLE")

    op.execute(f'SET ROLE "{registration_owner}"')
    op.execute(sa.text(REGISTRATION_FUNCTION_SQL))
    op.execute(
        f"REVOKE ALL ON FUNCTION app_private.register_restaurant_owner({signature}) "
        "FROM PUBLIC"
    )
    op.execute(
        f'GRANT EXECUTE ON FUNCTION app_private.register_restaurant_owner({signature}) '
        f'TO "{roles["app"]}"'
    )
    op.execute("RESET ROLE")

    op.execute(f'SET ROLE "{security_owner}"')
    op.execute(f'REVOKE CREATE ON SCHEMA app_private FROM "{registration_owner}"')
    op.execute("RESET ROLE")


def _grant_registration_privileges(roles, sequences):
    registration_owner = roles["registration_owner"]
    op.execute(
        f'REVOKE ALL ON TABLE public.users, public.restaurant, '
        f'public.restaurant_memberships, public.restaurant_subscriptions '
        f'FROM "{registration_owner}"'
    )
    op.execute(
        f'GRANT INSERT ON TABLE public.users, public.restaurant, '
        f'public.restaurant_memberships, public.restaurant_subscriptions '
        f'TO "{registration_owner}"'
    )
    preparer = op.get_bind().dialect.identifier_preparer
    for table_name in REGISTRATION_TABLES:
        sequence = sequences[table_name]
        qualified_sequence = (
            f"{preparer.quote_schema(sequence['schema_name'])}."
            f"{preparer.quote(sequence['sequence_name'])}"
        )
        op.execute(
            f'GRANT USAGE ON SEQUENCE {qualified_sequence} TO "{registration_owner}"'
        )


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    roles = _role_names()
    sequences = _check_prerequisites(bind, roles)
    _replace_auth_policies(roles)
    _create_registration_function(roles)
    _grant_registration_privileges(roles, sequences)


def downgrade():
    raise RuntimeError(
        "Revision 005 is forward-only; downgrading would restore write access through auth_lookup."
    )
