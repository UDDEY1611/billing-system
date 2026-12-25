"""Persist menu images and keep deleted menu products out of active lists.

Revision ID: 011_menu_images_deleted
Revises: 010_staff_order_workflow
"""
import os
import re
from alembic import op
import sqlalchemy as sa

revision = "011_menu_images_deleted"
down_revision = "010_staff_order_workflow"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    menu_columns = {c["name"] for c in inspector.get_columns("menu_items")}
    if "is_deleted" not in menu_columns:
        op.add_column("menu_items", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))
    menu_indexes = {i["name"] for i in sa.inspect(bind).get_indexes("menu_items")}
    if "ix_menu_items_is_deleted" not in menu_indexes:
        op.create_index("ix_menu_items_is_deleted", "menu_items", ["is_deleted"])

    if "menu_images" not in sa.inspect(bind).get_table_names():
        op.create_table(
            "menu_images",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("tenant_id", sa.String(64), nullable=False),
            sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True),
            sa.Column("content_type", sa.String(40), nullable=False),
            sa.Column("content", sa.LargeBinary(), nullable=False),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        )
        op.create_index("ix_menu_images_tenant_id", "menu_images", ["tenant_id"])
        op.create_index("ix_menu_images_restaurant_id", "menu_images", ["restaurant_id"])

    # Before the flag existed, deleting an item with order history archived it by
    # setting is_available=false. Preserve its order snapshots and hide that row.
    op.execute(sa.text("""
        UPDATE menu_items SET is_deleted = true
        WHERE is_available = false AND is_deleted = false
          AND EXISTS (SELECT 1 FROM order_items oi
                      WHERE oi.menu_item_id = menu_items.id
                        AND oi.tenant_id = menu_items.tenant_id)
    """))

    if bind.dialect.name == "postgresql":
        role = os.getenv("POSTGRES_APP_USER", "uh_pos_app")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", role):
            raise RuntimeError("POSTGRES_APP_USER is not a valid role name")
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON public.menu_images TO "{role}"')
        op.execute(f'GRANT USAGE, SELECT ON SEQUENCE public.menu_images_id_seq TO "{role}"')
        op.execute("ALTER TABLE public.menu_images ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.menu_images FORCE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS menu_images_tenant_scope ON public.menu_images")
        op.execute(f'''CREATE POLICY menu_images_tenant_scope ON public.menu_images FOR ALL TO "{role}"
            USING (app_private.rls_context_is_valid()
              AND current_setting('app.auth_lookup', true) = 'false'
              AND tenant_id = current_setting('app.current_tenant_id', true))
            WITH CHECK (app_private.rls_context_is_valid()
              AND current_setting('app.auth_lookup', true) = 'false'
              AND tenant_id = current_setting('app.current_tenant_id', true))''')


def downgrade():
    raise RuntimeError("Revision 011 is forward-only to preserve menu image records and deletion history.")
