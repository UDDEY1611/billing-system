"""Staff table assignments, shifts, and auditable order handover workflow.

Revision ID: 010_staff_order_workflow
Revises: 009_manager_change_approvals
"""
import os
import re
from alembic import op
import sqlalchemy as sa

revision = "010_staff_order_workflow"
down_revision = "009_manager_change_approvals"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    cols = {c["name"] for c in inspector.get_columns("orders")}
    for name, typ, nullable, default in (
        ("handover_status", sa.String(20), False, "'cashier_queue'"),
        ("handed_over_at", sa.DateTime(), True, None),
        ("handed_over_by", sa.Integer(), True, None),
        ("returned_at", sa.DateTime(), True, None),
        ("return_reason", sa.String(500), True, None),
    ):
        if name not in cols:
            op.add_column("orders", sa.Column(name, typ, nullable=nullable, server_default=sa.text(default) if default else None))
    cols = {c["name"] for c in sa.inspect(bind).get_columns("order_items")}
    for name, typ, nullable, default in (
        ("added_by", sa.Integer(), True, None),
        ("added_at", sa.DateTime(), False, "CURRENT_TIMESTAMP"),
        ("updated_by", sa.Integer(), True, None),
        ("served_by", sa.Integer(), True, None),
        ("served_at", sa.DateTime(), True, None),
    ):
        if name not in cols:
            op.add_column("order_items", sa.Column(name, typ, nullable=nullable, server_default=sa.text(default) if default else None))
    op.execute("UPDATE orders SET handover_status = 'billed' WHERE bill_id IS NOT NULL OR is_paid = true")

    definitions = [
        ("table_assignments", [sa.Column("id", sa.Integer(), primary_key=True), sa.Column("tenant_id", sa.String(64), nullable=False), sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True), sa.Column("table_id", sa.Integer(), sa.ForeignKey("dining_tables.id", ondelete="CASCADE"), nullable=False), sa.Column("staff_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False), sa.Column("assigned_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False), sa.Column("assigned_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")), sa.Column("released_at", sa.DateTime()), sa.Column("released_by_id", sa.Integer(), sa.ForeignKey("users.id"))]),
        ("order_activities", [sa.Column("id", sa.Integer(), primary_key=True), sa.Column("tenant_id", sa.String(64), nullable=False), sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True), sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False), sa.Column("item_id", sa.Integer(), sa.ForeignKey("order_items.id", ondelete="SET NULL")), sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id")), sa.Column("action", sa.String(40), nullable=False), sa.Column("details", sa.Text()), sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP"))]),
        ("staff_shifts", [sa.Column("id", sa.Integer(), primary_key=True), sa.Column("tenant_id", sa.String(64), nullable=False), sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True), sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False), sa.Column("started_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")), sa.Column("ended_at", sa.DateTime())]),
        ("order_cancellation_requests", [sa.Column("id", sa.Integer(), primary_key=True), sa.Column("tenant_id", sa.String(64), nullable=False), sa.Column("restaurant_id", sa.Integer(), sa.ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True), sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False), sa.Column("requested_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False), sa.Column("reason", sa.String(500), nullable=False), sa.Column("status", sa.String(20), nullable=False, server_default="pending"), sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("users.id")), sa.Column("reviewed_at", sa.DateTime())]),
    ]
    for table, columns in definitions:
        if table not in existing:
            op.create_table(table, *columns)
            op.create_index("ix_" + table + "_tenant_id", table, ["tenant_id"])
    indexes = {table: {idx["name"] for idx in sa.inspect(bind).get_indexes(table)} for table, _ in definitions}
    wanted = (("table_assignments", "uq_active_table_assignment", ["tenant_id", "table_id"], True, "released_at IS NULL"),
        ("order_activities", "ix_order_activities_order_id", ["order_id"], False, None),
        ("order_cancellation_requests", "ix_order_cancellation_requests_order_id", ["order_id"], False, None),
        ("order_cancellation_requests", "ix_order_cancellation_requests_status", ["status"], False, None),
        ("staff_shifts", "uq_open_staff_shift", ["tenant_id", "user_id"], True, "ended_at IS NULL"))
    for table, name, columns, unique, predicate in wanted:
        if name not in indexes[table]:
            op.create_index(name, table, columns, unique=unique,
                postgresql_where=sa.text(predicate) if predicate else None,
                sqlite_where=sa.text(predicate) if predicate else None)

    if bind.dialect.name == "postgresql":
        role = os.getenv("POSTGRES_APP_USER", "uh_pos_app")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", role):
            raise RuntimeError("POSTGRES_APP_USER is not a valid role name")
        for table, seq in (("table_assignments", "table_assignments_id_seq"), ("order_activities", "order_activities_id_seq"), ("staff_shifts", "staff_shifts_id_seq"), ("order_cancellation_requests", "order_cancellation_requests_id_seq")):
            op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON public.{table} TO "{role}"')
            op.execute(f'GRANT USAGE, SELECT ON SEQUENCE public.{seq} TO "{role}"')
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
            op.execute(f'''CREATE POLICY {table}_tenant_scope ON public.{table} FOR ALL TO "{role}"
                USING (app_private.rls_context_is_valid() AND current_setting('app.auth_lookup', true) = 'false' AND tenant_id = current_setting('app.current_tenant_id', true))
                WITH CHECK (app_private.rls_context_is_valid() AND current_setting('app.auth_lookup', true) = 'false' AND tenant_id = current_setting('app.current_tenant_id', true))''')


def downgrade():
    for table in ("order_cancellation_requests", "staff_shifts", "order_activities", "table_assignments"):
        op.drop_table(table)
    for table, names in (("orders", ("return_reason", "returned_at", "handed_over_by", "handed_over_at", "handover_status")), ("order_items", ("served_at", "served_by", "updated_by", "added_at", "added_by"))):
        for name in names:
            op.drop_column(table, name)
