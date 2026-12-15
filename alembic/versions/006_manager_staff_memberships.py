"""Use a manager-authorized function for staff membership creation.

Revision ID: 006_manager_staff_memberships
Revises: 005_narrow_auth_lookup
"""

import os
import re

from alembic import op
import sqlalchemy as sa

revision = "006_manager_staff_memberships"
down_revision = "005_narrow_auth_lookup"
branch_labels = None
depends_on = None

STAFF_MEMBERSHIP_FUNCTION_SQL = r"""
CREATE OR REPLACE FUNCTION app_private.create_staff_membership(
    p_user_id integer,
    p_role text
)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_tenant_id text := COALESCE(current_setting('app.current_tenant_id', true), '');
    v_restaurant_id text := COALESCE(current_setting('app.current_restaurant_id', true), '');
    v_actor_id text := COALESCE(current_setting('app.current_user_id', true), '');
    v_actor_user_id integer;
    v_membership_id integer;
    v_now timestamp without time zone;
BEGIN
    IF NOT app_private.rls_context_is_valid()
       OR current_setting('app.auth_lookup', true) IS DISTINCT FROM 'false'
       OR current_setting('app.is_super_admin', true) IS DISTINCT FROM 'false'
       OR v_tenant_id = ''
       OR v_restaurant_id !~ '^[0-9]+$'
       OR v_actor_id !~ '^[0-9]+$' THEN
        RAISE EXCEPTION 'A valid signed restaurant context is required'
            USING ERRCODE = '42501';
    END IF;

    IF p_user_id IS NULL OR p_user_id <= 0
       OR p_role IS NULL OR p_role <> lower(btrim(p_role))
       OR p_role NOT IN ('manager', 'cashier', 'staff', 'kitchen') THEN
        RAISE EXCEPTION 'Invalid staff membership arguments'
            USING ERRCODE = '22023';
    END IF;

    v_actor_user_id := v_actor_id::integer;
    IF p_user_id = v_actor_user_id THEN
        RAISE EXCEPTION 'Managers cannot create memberships for themselves'
            USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.users actor
        JOIN public.restaurant_memberships manager_membership
          ON manager_membership.user_id = actor.id
         AND manager_membership.tenant_id = actor.tenant_id
        JOIN public.restaurant restaurant
          ON restaurant.id = manager_membership.restaurant_id
         AND restaurant.tenant_id = manager_membership.tenant_id
        WHERE actor.id = v_actor_user_id
          AND actor.tenant_id = v_tenant_id
          AND actor.is_active = true
          AND lower(actor.role) IN ('owner', 'admin')
          AND lower(manager_membership.role) IN ('owner', 'admin')
          AND manager_membership.restaurant_id::text = v_restaurant_id
          AND manager_membership.is_active = true
          AND lower(restaurant.status) = 'active'
    ) THEN
        RAISE EXCEPTION 'An active restaurant owner or admin membership is required'
            USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.users target
        WHERE target.id = p_user_id
          AND target.tenant_id = v_tenant_id
          AND target.restaurant_id::text = v_restaurant_id
          AND target.is_active = true
          AND target.is_verified = true
          AND lower(target.role) = p_role
          AND lower(target.role) NOT IN ('owner', 'admin', 'super_admin', 'superadmin')
    ) THEN
        RAISE EXCEPTION 'The target account is not an eligible active staff account'
            USING ERRCODE = '42501';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.restaurant_memberships existing
        WHERE existing.user_id = p_user_id
          AND existing.restaurant_id::text = v_restaurant_id
          AND existing.tenant_id = v_tenant_id
    ) THEN
        RAISE EXCEPTION 'The user already has a membership in this restaurant'
            USING ERRCODE = '23505';
    END IF;

    v_now := pg_catalog.timezone('UTC', pg_catalog.clock_timestamp());
    INSERT INTO public.restaurant_memberships (
        user_id, restaurant_id, tenant_id, role, is_active, created_at
    )
    VALUES (
        p_user_id, v_restaurant_id::integer, v_tenant_id, p_role, true, v_now
    )
    RETURNING id INTO v_membership_id;

    RETURN v_membership_id;
END
$function$;
"""


def _role_names():
    registration_owner = os.getenv(
        "POSTGRES_REGISTRATION_OWNER", "uh_pos_registration_owner"
    )
    roles = {
        "app": os.getenv("POSTGRES_APP_USER", "uh_pos_app"),
        "migration": os.getenv("POSTGRES_MIGRATION_USER", "uh_pos_migration"),
        "security_owner": os.getenv(
            "POSTGRES_SECURITY_OWNER", "uh_pos_security_owner"
        ),
        "membership_owner": os.getenv(
            "POSTGRES_STAFF_MEMBERSHIP_OWNER", "uh_pos_staff_membership_owner"
        ),
    }
    if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", role) for role in roles.values()):
        raise RuntimeError("PostgreSQL role names must use only letters, digits, and underscores.")
    if len(set(roles.values())) != len(roles):
        raise RuntimeError(
            "Application, migration, security-owner, and membership-owner roles "
            "must be distinct."
        )
    if registration_owner in roles.values():
        raise RuntimeError("Registration-owner and membership-owner roles must be distinct.")
    return roles


def _check_prerequisites(bind, roles):
    inspector = sa.inspect(bind)
    if "app_private" not in inspector.get_schema_names():
        raise RuntimeError("The app_private schema from migration 004 must exist.")

    for table_name in ("users", "restaurant", "restaurant_memberships"):
        state = bind.execute(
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
        if not state["relrowsecurity"] or not state["relforcerowsecurity"]:
            raise RuntimeError(f"RLS and FORCE ROW LEVEL SECURITY are required on {table_name}.")
        if state["owner"] in (roles["app"], roles["membership_owner"]):
            raise RuntimeError(f"Neither app nor membership-owner may own {table_name}.")

    rows = bind.execute(
        sa.text(
            """
            SELECT rolname, rolsuper, rolbypassrls, rolcanlogin,
                   rolcreatedb, rolcreaterole, rolinherit
            FROM pg_roles
            WHERE rolname IN (:app, :migration, :security_owner, :membership_owner)
            """
        ),
        roles,
    ).mappings()
    role_state = {row["rolname"]: row for row in rows}
    if set(role_state) != set(roles.values()):
        raise RuntimeError("A required application, migration, security-owner, or membership-owner role is missing.")

    for name in ("app", "migration", "security_owner", "membership_owner"):
        state = role_state[roles[name]]
        if (
            state["rolsuper"]
            or state["rolbypassrls"]
            or state["rolcreatedb"]
            or state["rolcreaterole"]
            or state["rolinherit"]
        ):
            raise RuntimeError(
                f"The {name} role must be NOSUPERUSER, NOBYPASSRLS, "
                "NOCREATEDB, NOCREATEROLE, and NOINHERIT."
            )
    if not role_state[roles["app"]]["rolcanlogin"] or not role_state[roles["migration"]]["rolcanlogin"]:
        raise RuntimeError("Application and migration roles must be login roles.")
    if role_state[roles["security_owner"]]["rolcanlogin"] or role_state[roles["membership_owner"]]["rolcanlogin"]:
        raise RuntimeError("Security-owner and membership-owner roles must be NOLOGIN.")

    if bind.execute(
        sa.text("SELECT pg_has_role(:app, :membership_owner, 'MEMBER')"),
        roles,
    ).scalar_one():
        raise RuntimeError("The application role must not be a member of membership-owner.")
    if not bind.execute(
        sa.text("SELECT pg_has_role(:migration, :membership_owner, 'MEMBER')"),
        roles,
    ).scalar_one():
        raise RuntimeError("The migration role must be able to SET ROLE to membership-owner.")
    other_members = bind.execute(
        sa.text(
            """
            SELECT member_role.rolname
            FROM pg_auth_members m JOIN pg_roles grantor_role ON grantor_role.oid = m.grantor
            JOIN pg_roles member_role ON member_role.oid = m.member
            WHERE m.roleid = (SELECT oid FROM pg_roles WHERE rolname = :membership_owner)
              AND member_role.rolname <> :migration AND NOT (member_role.rolname = 'postgres' AND grantor_role.rolname = 'supabase_admin')
            """
        ),
        roles,
    ).scalars().all()
    if other_members:
        raise RuntimeError("Only the migration role may be a member of membership-owner.")

    sequence = bind.execute(
        sa.text(
            """
            SELECT n.nspname AS schema_name, c.relname AS sequence_name
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.oid = pg_catalog.pg_get_serial_sequence(
                'public.restaurant_memberships', 'id'
            )::regclass
            """
        )
    ).mappings().one_or_none()
    if not sequence:
        raise RuntimeError("Could not find the restaurant_memberships ID sequence.")
    return sequence


def _create_staff_membership_function(roles):
    owner = roles["membership_owner"]
    security_owner = roles["security_owner"]
    signature = "integer, text"

    op.execute(f'SET ROLE "{security_owner}"')
    op.execute(f'GRANT USAGE, CREATE ON SCHEMA app_private TO "{owner}"')
    op.execute(
        f'GRANT EXECUTE ON FUNCTION app_private.rls_context_is_valid() TO "{owner}"'
    )
    op.execute("RESET ROLE")

    op.execute(f'SET ROLE "{owner}"')
    op.execute(sa.text(STAFF_MEMBERSHIP_FUNCTION_SQL))
    op.execute(
        f"REVOKE ALL ON FUNCTION app_private.create_staff_membership({signature}) "
        "FROM PUBLIC"
    )
    op.execute(
        f'GRANT EXECUTE ON FUNCTION app_private.create_staff_membership({signature}) '
        f'TO "{roles["app"]}"'
    )
    op.execute("RESET ROLE")
    op.execute(f'SET ROLE "{security_owner}"')
    op.execute(f'REVOKE CREATE ON SCHEMA app_private FROM "{owner}"')
    op.execute("RESET ROLE")


def _create_scoped_policies(roles, sequence):
    owner = roles["membership_owner"]
    app = roles["app"]
    valid_context = """
        app_private.rls_context_is_valid()
        AND current_setting('app.auth_lookup', true) = 'false'
        AND current_setting('app.is_super_admin', true) = 'false'
        AND tenant_id = current_setting('app.current_tenant_id', true)
    """
    user_context = valid_context + """
        AND (
            id::text = current_setting('app.current_user_id', true)
            OR restaurant_id::text = current_setting('app.current_restaurant_id', true)
        )
    """
    membership_context = user_context

    for operation in ("insert", "update", "delete"):
        op.execute(
            sa.text(
                f"DROP POLICY IF EXISTS tenant_{operation}_restaurant_memberships "
                "ON public.restaurant_memberships"
            )
        )
    for policy, table_name in (
        ("staff_membership_select_users", "users"),
        ("staff_membership_select_restaurant", "restaurant"),
        ("staff_membership_select_memberships", "restaurant_memberships"),
        ("staff_membership_insert_memberships", "restaurant_memberships"),
    ):
        op.execute(sa.text(f"DROP POLICY IF EXISTS {policy} ON public.{table_name}"))

    op.execute(
        sa.text(
            "CREATE POLICY staff_membership_select_users ON public.users "
            f'FOR SELECT TO "{owner}" USING ({user_context})'
        )
    )
    op.execute(
        sa.text(
            "CREATE POLICY staff_membership_select_restaurant ON public.restaurant "
            f'FOR SELECT TO "{owner}" USING ('
            "app_private.rls_context_is_valid() "
            "AND current_setting('app.auth_lookup', true) = 'false' "
            "AND current_setting('app.is_super_admin', true) = 'false' "
            "AND tenant_id = current_setting('app.current_tenant_id', true) "
            "AND id::text = current_setting('app.current_restaurant_id', true))"
        )
    )
    op.execute(
        sa.text(
            "CREATE POLICY staff_membership_select_memberships "
            "ON public.restaurant_memberships "
            f'FOR SELECT TO "{owner}" USING ({membership_context})'
        )
    )
    op.execute(
        sa.text(
            "CREATE POLICY staff_membership_insert_memberships "
            "ON public.restaurant_memberships "
            f'FOR INSERT TO "{owner}" WITH CHECK ('
            f"{membership_context} "
            "AND user_id::text <> current_setting('app.current_user_id', true) "
            "AND role IN ('manager', 'cashier', 'staff', 'kitchen'))"
        )
    )

    op.execute(
        f'GRANT USAGE ON SCHEMA public TO "{owner}"'
    )
    op.execute(
        f'REVOKE ALL ON TABLE public.users, public.restaurant, '
        f'public.restaurant_memberships FROM "{owner}"'
    )
    op.execute(
        f'GRANT SELECT ON TABLE public.users, public.restaurant, '
        f'public.restaurant_memberships TO "{owner}"'
    )
    op.execute(
        f'GRANT INSERT ON TABLE public.restaurant_memberships TO "{owner}"'
    )
    preparer = op.get_bind().dialect.identifier_preparer
    qualified_sequence = (
        f"{preparer.quote_schema(sequence['schema_name'])}."
        f"{preparer.quote(sequence['sequence_name'])}"
    )
    op.execute(f'GRANT USAGE ON SEQUENCE {qualified_sequence} TO "{owner}"')


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    roles = _role_names()
    sequence = _check_prerequisites(bind, roles)
    _create_scoped_policies(roles, sequence)
    _create_staff_membership_function(roles)


def downgrade():
    raise RuntimeError(
        "Revision 006 is forward-only; downgrading would restore direct app-role "
        "membership writes or remove manager authorization."
    )
