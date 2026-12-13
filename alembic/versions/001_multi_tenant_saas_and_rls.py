"""Initial fresh Multi-Restaurant SaaS schema and PostgreSQL RLS policies.

Revision ID: 001_multi_tenant_saas_rls
Revises:
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa

from config.database import Base
import models  # noqa: F401

revision = "001_multi_tenant_saas_rls"
down_revision = None
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "users",
    "categories",
    "menu_items",
    "customers",
    "dining_tables",
    "taxes",
    "inventory_items",
    "stock_movements",
    "orders",
    "order_items",
    "bills",
    "payments",
    "audit_logs",
    "restaurant_subscriptions",
    "recipe_ingredients",
    "suppliers",
    "purchase_records",
    "expenses",
)


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)

    if bind.dialect.name == "postgresql":
        # Restaurant profile table policy (tenant_id matches or super_admin)
        op.execute("ALTER TABLE restaurant ENABLE ROW LEVEL SECURITY;")
        op.execute("DROP POLICY IF EXISTS tenant_isolation_restaurant ON restaurant;")
        op.execute(
            """
            CREATE POLICY tenant_isolation_restaurant ON restaurant
            USING (
                current_setting('app.is_super_admin', true) = 'true'
                OR tenant_id = current_setting('app.current_tenant_id', true)
            )
            WITH CHECK (
                current_setting('app.is_super_admin', true) = 'true'
                OR tenant_id = current_setting('app.current_tenant_id', true)
            );
            """
        )

        for tbl in TENANT_TABLES:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{tbl} ON {tbl};")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_{tbl} ON {tbl}
                USING (
                    current_setting('app.is_super_admin', true) = 'true'
                    OR tenant_id = current_setting('app.current_tenant_id', true)
                )
                WITH CHECK (
                    current_setting('app.is_super_admin', true) = 'true'
                    OR tenant_id = current_setting('app.current_tenant_id', true)
                );
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for tbl in TENANT_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{tbl} ON {tbl};")
            op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")
        op.execute("DROP POLICY IF EXISTS tenant_isolation_restaurant ON restaurant;")
        op.execute("ALTER TABLE restaurant DISABLE ROW LEVEL SECURITY;")
    Base.metadata.drop_all(bind=bind, checkfirst=True)
