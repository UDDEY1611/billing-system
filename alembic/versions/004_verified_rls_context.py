"""Verify signed, transaction-bound PostgreSQL RLS context.

Revision ID: 004_verified_rls_context
Revises: 003_tenant_security_hardening
"""

import os
import re

from alembic import op
import sqlalchemy as sa

revision = "004_verified_rls_context"
down_revision = "003_tenant_security_hardening"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "users",
    "restaurant",
    "categories",
    "menu_items",
    "customers",
    "dining_tables",
    "taxes",
    "inventory_items",
    "stock_movements",
    "recipe_ingredients",
    "suppliers",
    "purchase_records",
    "expenses",
    "orders",
    "order_items",
    "bills",
    "payments",
    "audit_logs",
    "restaurant_subscriptions",
)

COMPOSITE_FOREIGN_KEYS = (
    ("orders", "customer_id", "customers", "fk_orders_customer_same_tenant"),
    ("orders", "table_id", "dining_tables", "fk_orders_table_same_tenant"),
    ("orders", "created_by", "users", "fk_orders_user_same_tenant"),
    ("order_items", "order_id", "orders", "fk_order_items_order_same_tenant"),
    ("order_items", "menu_item_id", "menu_items", "fk_order_items_menu_same_tenant"),
    ("bills", "order_id", "orders", "fk_bills_order_same_tenant"),
    ("bills", "cancelled_by", "users", "fk_bills_user_same_tenant"),
    ("payments", "order_id", "orders", "fk_payments_order_same_tenant"),
    ("payments", "processed_by", "users", "fk_payments_user_same_tenant"),
    ("menu_items", "category_id", "categories", "fk_menu_category_same_tenant"),
    ("menu_items", "tax_id", "taxes", "fk_menu_tax_same_tenant"),
    ("inventory_items", "menu_item_id", "menu_items", "fk_inventory_menu_same_tenant"),
    ("stock_movements", "inventory_item_id", "inventory_items", "fk_stock_inventory_same_tenant"),
    ("stock_movements", "recorded_by", "users", "fk_stock_user_same_tenant"),
    ("recipe_ingredients", "menu_item_id", "menu_items", "fk_recipe_menu_same_tenant"),
    ("recipe_ingredients", "inventory_item_id", "inventory_items", "fk_recipe_inventory_same_tenant"),
    ("purchase_records", "supplier_id", "suppliers", "fk_purchase_supplier_same_tenant"),
    ("purchase_records", "inventory_item_id", "inventory_items", "fk_purchase_inventory_same_tenant"),
    ("expenses", "voided_by", "users", "fk_expenses_user_same_tenant"),
)


def _role_names():
    names = {
        "app": os.getenv("POSTGRES_APP_USER", "uh_pos_app"),
        "migration": os.getenv("POSTGRES_MIGRATION_USER", "uh_pos_migration"),
        "security_owner": os.getenv("POSTGRES_SECURITY_OWNER", "uh_pos_security_owner"),
    }
    if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) for name in names.values()):
        raise RuntimeError("PostgreSQL role names must use only letters, digits, and underscores.")
    if len(set(names.values())) != len(names):
        raise RuntimeError("Application, migration, and security-owner roles must be distinct.")
    return names


def _require_prerequisites(bind, roles):
    rows = bind.execute(
        sa.text(
            """
            SELECT rolname, rolsuper, rolbypassrls, rolcanlogin,
                   rolcreatedb, rolcreaterole, rolinherit
            FROM pg_roles
            WHERE rolname IN (:app, :migration, :security_owner)
            """
        ),
        roles,
    ).mappings()
    role_state = {row["rolname"]: row for row in rows}
    if set(role_state) != set(roles.values()):
        raise RuntimeError("Required PostgreSQL application, migration, or security-owner role is missing.")
    app_state = role_state[roles["app"]]
    if (
        app_state["rolsuper"]
        or app_state["rolbypassrls"]
        or app_state["rolcreatedb"]
        or app_state["rolcreaterole"]
        or app_state["rolinherit"]
    ):
        raise RuntimeError(
            "The application role must be NOSUPERUSER, NOBYPASSRLS, "
            "NOCREATEDB, NOCREATEROLE, and NOINHERIT."
        )
    if not role_state[roles["app"]]["rolcanlogin"]:
        raise RuntimeError("The PostgreSQL application role must be able to log in.")
    migration_state = role_state[roles["migration"]]
    if (
        migration_state["rolsuper"]
        or migration_state["rolbypassrls"]
        or migration_state["rolcreatedb"]
        or migration_state["rolcreaterole"]
        or migration_state["rolinherit"]
    ):
        raise RuntimeError(
            "The migration role must be NOSUPERUSER, NOBYPASSRLS, "
            "NOCREATEDB, NOCREATEROLE, and NOINHERIT."
        )
    if not role_state[roles["migration"]]["rolcanlogin"]:
        raise RuntimeError("The PostgreSQL migration role must be able to log in.")
    if role_state[roles["security_owner"]]["rolcanlogin"]:
        raise RuntimeError("The PostgreSQL security-function owner must be NOLOGIN.")
    security_owner_state = role_state[roles["security_owner"]]
    if (
        security_owner_state["rolsuper"]
        or security_owner_state["rolbypassrls"]
        or security_owner_state["rolcreatedb"]
        or security_owner_state["rolcreaterole"]
        or security_owner_state["rolinherit"]
    ):
        raise RuntimeError(
            "The security-function owner must be non-login, NOSUPERUSER, "
            "NOBYPASSRLS, NOCREATEDB, NOCREATEROLE, and NOINHERIT."
        )

    privileged_membership = bind.execute(
        sa.text(
            """
            SELECT pg_has_role(:app, :migration, 'MEMBER')
                OR pg_has_role(:app, :security_owner, 'MEMBER')
            """
        ),
        roles,
    ).scalar_one()
    if privileged_membership:
        raise RuntimeError("The application role must not inherit or assume migration/security-owner roles.")

    for table_name in (*TENANT_TABLES, "restaurant_memberships"):
        owner = bind.execute(
            sa.text(
                "SELECT tableowner FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename = :table_name"
            ),
            {"table_name": table_name},
        ).scalar_one_or_none()
        if owner == roles["app"]:
            raise RuntimeError(f"The application role must not own protected table {table_name}.")

    if not bind.execute(
        sa.text(
            """
            SELECT 1
            FROM pg_extension e
            JOIN pg_namespace n ON n.oid = e.extnamespace
            WHERE e.extname = 'pgcrypto' AND n.nspname = 'public'
            """
        )
    ).first():
        raise RuntimeError(
            "PostgreSQL extension pgcrypto must be installed in the public schema by an administrator."
        )

    signing_key = os.getenv("RLS_CONTEXT_SIGNING_KEY", "").strip()
    if len(signing_key.encode("utf-8")) < 32:
        raise RuntimeError("RLS_CONTEXT_SIGNING_KEY must contain at least 32 bytes.")
    return signing_key


def _create_context_verifier(bind, roles, signing_key):
    owner = roles["security_owner"]
    app = roles["app"]
    migration = roles["migration"]
    op.execute(f'SET ROLE "{owner}"')
    op.execute(f'CREATE SCHEMA app_private AUTHORIZATION "{owner}"')
    op.execute(
        """
        CREATE TABLE app_private.rls_context_signing_key (
            singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
            signing_key text NOT NULL
        )
        """
    )
    bind.execute(
        sa.text(
            """
            INSERT INTO app_private.rls_context_signing_key (singleton, signing_key)
            VALUES (true, :signing_key)
            ON CONFLICT (singleton)
            DO UPDATE SET signing_key = EXCLUDED.signing_key
            """
        ),
        {"signing_key": signing_key},
    )
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION app_private.rls_context_is_valid()
            RETURNS boolean
            LANGUAGE plpgsql
            VOLATILE
            SECURITY DEFINER
            SET search_path = pg_catalog, pg_temp
            AS $function$
            DECLARE
                v_xid text := COALESCE(current_setting('app.context_xid', true), '');
                v_signature text := COALESCE(current_setting('app.context_signature', true), '');
                v_tenant text := COALESCE(current_setting('app.current_tenant_id', true), '');
                v_restaurant text := COALESCE(current_setting('app.current_restaurant_id', true), '');
                v_user text := COALESCE(current_setting('app.current_user_id', true), '');
                v_super_admin text := COALESCE(current_setting('app.is_super_admin', true), '');
                v_auth_lookup text := COALESCE(current_setting('app.auth_lookup', true), '');
                v_signing_key text;
                v_payload text;
                v_expected text;
            BEGIN
                IF v_xid = '' OR v_xid <> txid_current()::text THEN
                    RETURN false;
                END IF;
                IF v_signature !~ '^[0-9a-f]{64}$'
                   OR v_super_admin NOT IN ('true', 'false')
                   OR v_auth_lookup NOT IN ('true', 'false') THEN
                    RETURN false;
                END IF;
                IF v_auth_lookup = 'true' THEN
                    IF v_tenant <> '' OR v_restaurant <> '' OR v_user <> ''
                       OR v_super_admin <> 'false' THEN
                        RETURN false;
                    END IF;
                ELSE
                    IF v_tenant = '' OR v_user !~ '^[0-9]+$' THEN
                        RETURN false;
                    END IF;
                    IF v_super_admin = 'false'
                       AND v_restaurant !~ '^[0-9]+$' THEN
                        RETURN false;
                    END IF;
                END IF;

                SELECT signing_key
                  INTO v_signing_key
                  FROM app_private.rls_context_signing_key
                 WHERE singleton = true;
                IF v_signing_key IS NULL THEN
                    RETURN false;
                END IF;

                v_payload := array_to_string(
                    ARRAY[
                        v_xid,
                        v_tenant,
                        v_restaurant,
                        v_user,
                        v_super_admin,
                        v_auth_lookup
                    ],
                    chr(31)
                );
                v_expected := encode(
                    public.hmac(
                        convert_to(v_payload, 'UTF8'),
                        convert_to(v_signing_key, 'UTF8'),
                        'sha256'
                    ),
                    'hex'
                );
                RETURN v_signature = v_expected;
            END
            $function$
            """
        )
    )
    op.execute("REVOKE ALL ON SCHEMA app_private FROM PUBLIC")
    op.execute(f'GRANT USAGE ON SCHEMA app_private TO "{app}"')
    op.execute(
        "REVOKE ALL ON TABLE app_private.rls_context_signing_key FROM PUBLIC"
    )
    op.execute(
        f'REVOKE ALL ON TABLE app_private.rls_context_signing_key FROM "{app}"'
    )
    op.execute(
        "REVOKE ALL ON FUNCTION app_private.rls_context_is_valid() FROM PUBLIC"
    )
    op.execute(
        f'GRANT EXECUTE ON FUNCTION app_private.rls_context_is_valid() TO "{app}"'
    )
    op.execute(
        f'GRANT USAGE ON SCHEMA app_private TO "{migration}"'
    )
    op.execute(
        f'GRANT EXECUTE ON FUNCTION app_private.rls_context_is_valid() TO "{migration}"'
    )
    op.execute("RESET ROLE")


def _policy_expression(table_name):
    auth_lookup = (
        "current_setting('app.auth_lookup', true) = 'true'"
        if table_name in ("users", "restaurant")
        else "false"
    )
    return f"""
        app_private.rls_context_is_valid()
        AND (
            current_setting('app.is_super_admin', true) = 'true'
            OR ({auth_lookup})
            OR (
                tenant_id = current_setting('app.current_tenant_id', true)
                AND EXISTS (
                    SELECT 1
                    FROM restaurant_memberships m
                    WHERE m.user_id::text = current_setting('app.current_user_id', true)
                      AND m.restaurant_id::text = current_setting('app.current_restaurant_id', true)
                      AND m.tenant_id = {table_name}.tenant_id
                      AND m.is_active = true
                )
            )
        )
    """


def _insert_policy_expression(table_name, tenant_expression):
    if table_name != "audit_logs":
        return tenant_expression
    return f"""
        (
            {tenant_expression}
            OR (
                app_private.rls_context_is_valid()
                AND current_setting('app.auth_lookup', true) = 'true'
                AND tenant_id IS NULL
            )
        )
    """


def _create_policies(bind, roles):
    tables = [table for table in TENANT_TABLES if table in sa.inspect(bind).get_table_names()]
    for table_name in tables:
        op.execute(sa.text(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY"))
        for policy in (
            f"tenant_isolation_{table_name}",
            f"tenant_select_{table_name}",
            f"tenant_insert_{table_name}",
            f"tenant_update_{table_name}",
            f"tenant_delete_{table_name}",
            f"migration_maintenance_{table_name}",
        ):
            op.execute(sa.text(f"DROP POLICY IF EXISTS {policy} ON {table_name}"))

        expression = _policy_expression(table_name)
        op.execute(
            sa.text(
                f"CREATE POLICY tenant_select_{table_name} ON {table_name} "
                f"FOR SELECT USING ({expression})"
            )
        )
        op.execute(
            sa.text(
                f"CREATE POLICY tenant_insert_{table_name} ON {table_name} "
                f"FOR INSERT WITH CHECK ({_insert_policy_expression(table_name, expression)})"
            )
        )
        op.execute(
            sa.text(
                f"CREATE POLICY tenant_update_{table_name} ON {table_name} "
                f"FOR UPDATE USING ({expression}) WITH CHECK ({expression})"
            )
        )
        op.execute(
            sa.text(
                f"CREATE POLICY tenant_delete_{table_name} ON {table_name} "
                f"FOR DELETE USING ({expression})"
            )
        )
        op.execute(
            sa.text(
                f'CREATE POLICY migration_maintenance_{table_name} ON {table_name} '
                f'FOR ALL TO "{roles["migration"]}" USING (true) WITH CHECK (true)'
            )
        )

    if "restaurant_memberships" in sa.inspect(bind).get_table_names():
        table_name = "restaurant_memberships"
        op.execute(sa.text(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY"))
        for policy in (
            "tenant_select_restaurant_memberships",
            "tenant_insert_restaurant_memberships",
            "tenant_update_restaurant_memberships",
            "tenant_delete_restaurant_memberships",
            "tenant_isolation_restaurant_memberships",
            "migration_maintenance_restaurant_memberships",
        ):
            op.execute(sa.text(f"DROP POLICY IF EXISTS {policy} ON {table_name}"))
        membership_expression = """
            app_private.rls_context_is_valid()
            AND (
                current_setting('app.is_super_admin', true) = 'true'
                OR current_setting('app.auth_lookup', true) = 'true'
                OR (
                    tenant_id = current_setting('app.current_tenant_id', true)
                    AND user_id::text = current_setting('app.current_user_id', true)
                    AND restaurant_id::text = current_setting('app.current_restaurant_id', true)
                )
            )
        """
        for operation, clause in (
            ("select", f"FOR SELECT USING ({membership_expression})"),
            ("insert", f"FOR INSERT WITH CHECK ({membership_expression})"),
            (
                "update",
                f"FOR UPDATE USING ({membership_expression}) WITH CHECK ({membership_expression})",
            ),
            ("delete", f"FOR DELETE USING ({membership_expression})"),
        ):
            op.execute(
                sa.text(
                    f"CREATE POLICY tenant_{operation}_restaurant_memberships "
                    f"ON restaurant_memberships {clause}"
                )
            )
        op.execute(
            sa.text(
                f'CREATE POLICY migration_maintenance_restaurant_memberships '
                f'ON restaurant_memberships FOR ALL TO "{roles["migration"]}" '
                f"USING (true) WITH CHECK (true)"
            )
        )


def _replace_nullable_delete_actions(bind):
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    for local_table, local_column, remote_table, constraint in COMPOSITE_FOREIGN_KEYS:
        if local_table not in tables or remote_table not in tables:
            continue
        columns = {
            column["name"]: column
            for column in inspector.get_columns(local_table)
        }
        remote_columns = {
            column["name"]
            for column in inspector.get_columns(remote_table)
        }
        if local_column not in columns or "tenant_id" not in columns:
            continue
        if "id" not in remote_columns or "tenant_id" not in remote_columns:
            continue
        delete_action = (
            f"ON DELETE SET NULL ({local_column})"
            if columns[local_column]["nullable"]
            else "ON DELETE CASCADE"
        )
        op.execute(
            sa.text(
                f"ALTER TABLE {local_table} DROP CONSTRAINT IF EXISTS {constraint}"
            )
        )
        op.execute(
            sa.text(
                f"""
                ALTER TABLE {local_table}
                ADD CONSTRAINT {constraint}
                FOREIGN KEY (tenant_id, {local_column})
                REFERENCES {remote_table}(tenant_id, id)
                {delete_action}
                """
            )
        )


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    roles = _role_names()
    signing_key = _require_prerequisites(bind, roles)
    _create_context_verifier(bind, roles, signing_key)
    _replace_nullable_delete_actions(bind)
    _create_policies(bind, roles)

    app = roles["app"]
    migration = roles["migration"]
    op.execute(
        f"""
        DO $$
        BEGIN
            REVOKE CREATE ON SCHEMA public FROM "{app}";
        EXCEPTION
            WHEN insufficient_privilege THEN
                IF has_schema_privilege('{app}', 'public', 'CREATE') THEN
                    RAISE EXCEPTION 'Insufficient privilege to revoke CREATE on schema public from %; a database owner must run: REVOKE CREATE ON SCHEMA public FROM "%";', '{app}', '{app}'
                        USING ERRCODE = '42501';
                ELSE
                    RAISE NOTICE 'CREATE on schema public already not held by % (managed PostgreSQL).', '{app}';
                END IF;
        END
        $$;
        """
    )
    op.execute(f'GRANT USAGE ON SCHEMA public TO "{app}"')
    op.execute(
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{app}"'
    )
    op.execute(f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "{app}"')
    op.execute(
        f'ALTER DEFAULT PRIVILEGES FOR ROLE "{migration}" IN SCHEMA public '
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "{app}"'
    )
    op.execute(
        f'ALTER DEFAULT PRIVILEGES FOR ROLE "{migration}" IN SCHEMA public '
        f'GRANT USAGE, SELECT ON SEQUENCES TO "{app}"'
    )


def downgrade():
    raise RuntimeError(
        "Revision 004 is forward-only: downgrading would restore policies that trust caller-settable GUCs."
    )
