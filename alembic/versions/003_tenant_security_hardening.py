"""Tenant memberships, PostgreSQL RLS hardening, and composite foreign keys.

Revision ID: 003_tenant_security_hardening
Revises: 002_decimal_money_operations
"""

import os

from alembic import op
import sqlalchemy as sa


revision = "003_tenant_security_hardening"
down_revision = "002_decimal_money_operations"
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


def _table_exists(bind, table_name):
    return table_name in set(sa.inspect(bind).get_table_names())


def _create_membership_table(bind):
    if _table_exists(bind, "restaurant_memberships"):
        return
    op.create_table(
        "restaurant_memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("role", sa.String(50), nullable=False, server_default="staff"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "restaurant_id", name="uq_membership_user_restaurant"),
    )
    op.create_index("ix_restaurant_memberships_user_id", "restaurant_memberships", ["user_id"])
    op.create_index("ix_restaurant_memberships_restaurant_id", "restaurant_memberships", ["restaurant_id"])
    op.create_index("ix_restaurant_memberships_tenant_id", "restaurant_memberships", ["tenant_id"])


def _backfill_memberships(bind):
    if not (_table_exists(bind, "users") and _table_exists(bind, "restaurant")):
        return
    bind.execute(sa.text(
        """
        INSERT INTO restaurant_memberships
            (user_id, restaurant_id, tenant_id, role, is_active, created_at)
        SELECT u.id, u.restaurant_id, u.tenant_id, u.role, u.is_active, COALESCE(u.created_at, CURRENT_TIMESTAMP)
        FROM users u
        JOIN restaurant r ON r.id = u.restaurant_id AND r.tenant_id = u.tenant_id
        WHERE u.restaurant_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM restaurant_memberships m
              WHERE m.user_id = u.id AND m.restaurant_id = u.restaurant_id
          )
        """
    ))


def _add_composite_unique_pair(bind, table_name):
    if bind.dialect.name != "postgresql":
        return
    if not _table_exists(bind, table_name):
        return
    inspector = sa.inspect(bind)
    unique_names = {item["name"] for item in inspector.get_unique_constraints(table_name)}
    if f"uq_{table_name}_tenant_id" not in unique_names:
        op.create_unique_constraint(f"uq_{table_name}_tenant_id", table_name, ["tenant_id", "id"])


def _postgres_composite_foreign_keys(bind):
    constraints = (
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
    for table, local_col, remote_table, constraint_name in constraints:
        if not _table_exists(bind, table) or not _table_exists(bind, remote_table):
            continue
        _add_composite_unique_pair(bind, remote_table)
        if bind.dialect.name != "postgresql":
            continue
        inspector = sa.inspect(bind)
        if any(fk.get("name") == constraint_name for fk in inspector.get_foreign_keys(table)):
            continue
        local_col_nullable = next(
            (
                column["nullable"]
                for column in inspector.get_columns(table)
                if column["name"] == local_col
            ),
            True,
        )
        op.execute(
            sa.text(
                f"""
                ALTER TABLE {table}
                ADD CONSTRAINT {constraint_name}
                FOREIGN KEY (tenant_id, {local_col})
                REFERENCES {remote_table}(tenant_id, id)
                {'ON DELETE SET NULL' if local_col_nullable else 'ON DELETE CASCADE'}
                """
            )
        )


def _rls_policies(bind):
    if bind.dialect.name != "postgresql":
        return
    for table in TENANT_TABLES:
        if not _table_exists(bind, table):
            continue
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_select_{table} ON {table}"))
        op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_insert_{table} ON {table}"))
        op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_update_{table} ON {table}"))
        op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_delete_{table} ON {table}"))

        public_lookup_expression = (
            "current_setting('app.auth_lookup', true) = 'true'"
            if table in ("users", "restaurant")
            else "false"
        )
        tenant_expression = (
            f"""
            current_setting('app.is_super_admin', true) = 'true'
            OR {public_lookup_expression}
            OR (
                {table if table != 'restaurant' else 'restaurant'}.tenant_id =
                    current_setting('app.current_tenant_id', true)
                AND EXISTS (
                    SELECT 1 FROM restaurant_memberships m
                    WHERE m.user_id::text = current_setting('app.current_user_id', true)
                      AND m.restaurant_id::text = current_setting('app.current_restaurant_id', true)
                      AND m.tenant_id = {table if table != 'restaurant' else 'restaurant'}.tenant_id
                      AND m.is_active = true
                )
            )
            """
        )
        op.execute(sa.text(
            f"CREATE POLICY tenant_select_{table} ON {table} FOR SELECT USING ({tenant_expression})"
        ))
        op.execute(sa.text(
            f"CREATE POLICY tenant_insert_{table} ON {table} FOR INSERT WITH CHECK ({tenant_expression})"
        ))
        op.execute(sa.text(
            f"CREATE POLICY tenant_update_{table} ON {table} FOR UPDATE USING ({tenant_expression}) WITH CHECK ({tenant_expression})"
        ))
        op.execute(sa.text(
            f"CREATE POLICY tenant_delete_{table} ON {table} FOR DELETE USING ({tenant_expression})"
        ))

    if _table_exists(bind, "restaurant_memberships"):
        table = "restaurant_memberships"
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        for operation in ("select", "insert", "update", "delete"):
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_{operation}_{table} ON {table}"))
        membership_expression = (
            "current_setting('app.is_super_admin', true) = 'true'"
            " OR current_setting('app.auth_lookup', true) = 'true'"
            " OR (tenant_id = current_setting('app.current_tenant_id', true)"
            " AND user_id::text = current_setting('app.current_user_id', true)"
            " AND restaurant_id::text = current_setting('app.current_restaurant_id', true))"
        )
        op.execute(sa.text(
            f"CREATE POLICY tenant_select_{table} ON {table} FOR SELECT USING ({membership_expression})"
        ))
        op.execute(sa.text(
            f"CREATE POLICY tenant_insert_{table} ON {table} FOR INSERT WITH CHECK ({membership_expression})"
        ))
        op.execute(sa.text(
            f"CREATE POLICY tenant_update_{table} ON {table} FOR UPDATE USING ({membership_expression}) WITH CHECK ({membership_expression})"
        ))
        op.execute(sa.text(
            f"CREATE POLICY tenant_delete_{table} ON {table} FOR DELETE USING ({membership_expression})"
        ))


def _grant_application_privileges(bind):
    if bind.dialect.name != "postgresql":
        return
    app_role = os.getenv("POSTGRES_APP_USER", "uh_pos_app")
    migration_role = os.getenv("POSTGRES_MIGRATION_USER", "uh_pos_migration")
    op.execute(sa.text(
        f"""
        DO $$
        BEGIN
            REVOKE CREATE ON SCHEMA public FROM "{app_role}";
        EXCEPTION
            WHEN insufficient_privilege THEN
                IF has_schema_privilege('{app_role}', 'public', 'CREATE') THEN
                    RAISE EXCEPTION 'Insufficient privilege to revoke CREATE on schema public from %; a database owner must run: REVOKE CREATE ON SCHEMA public FROM "%";', '{app_role}', '{app_role}'
                        USING ERRCODE = '42501';
                ELSE
                    RAISE NOTICE 'CREATE on schema public already not held by % (managed PostgreSQL).', '{app_role}';
                END IF;
        END
        $$;
        """
    ))
    op.execute(sa.text(f'GRANT USAGE ON SCHEMA public TO "{app_role}"'))
    op.execute(sa.text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{app_role}"'))
    op.execute(sa.text(f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "{app_role}"'))
    op.execute(sa.text(
        f'ALTER DEFAULT PRIVILEGES FOR ROLE "{migration_role}" IN SCHEMA public '
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "{app_role}"'
    ))
    op.execute(sa.text(
        f'ALTER DEFAULT PRIVILEGES FOR ROLE "{migration_role}" IN SCHEMA public '
        f'GRANT USAGE, SELECT ON SEQUENCES TO "{app_role}"'
    ))


def upgrade():
    bind = op.get_bind()
    _create_membership_table(bind)
    _backfill_memberships(bind)
    for table in (
        "restaurant", "users", "categories", "menu_items", "customers",
        "dining_tables", "taxes", "inventory_items", "stock_movements",
        "recipe_ingredients", "suppliers", "purchase_records", "expenses",
        "orders", "order_items", "bills", "payments", "audit_logs",
        "restaurant_subscriptions",
    ):
        _add_composite_unique_pair(bind, table)
    _postgres_composite_foreign_keys(bind)
    _rls_policies(bind)
    _grant_application_privileges(bind)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        if _table_exists(bind, "restaurant_memberships"):
            for operation in ("select", "insert", "update", "delete"):
                op.execute(sa.text(
                    f"DROP POLICY IF EXISTS tenant_{operation}_restaurant_memberships ON restaurant_memberships"
                ))
            op.execute(sa.text("ALTER TABLE restaurant_memberships NO FORCE ROW LEVEL SECURITY"))
            op.execute(sa.text("ALTER TABLE restaurant_memberships DISABLE ROW LEVEL SECURITY"))
        for table in TENANT_TABLES:
            if not _table_exists(bind, table):
                continue
            for operation in ("select", "insert", "update", "delete"):
                op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_{operation}_{table} ON {table}"))
            op.execute(sa.text(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY"))
            op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    if _table_exists(bind, "restaurant_memberships"):
        op.drop_table("restaurant_memberships")
