"""Add tenant-scoped manager change approvals.

Revision ID: 009_manager_change_approvals
Revises: 008_device_config
"""

import os
import re

from alembic import op
import sqlalchemy as sa

revision = "009_manager_change_approvals"
down_revision = "008_device_config"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "approval_requests" not in inspector.get_table_names():
        op.create_table(
            "approval_requests",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("tenant_id", sa.String(64), nullable=False),
            sa.Column("submitted_by_id", sa.Integer(), nullable=False),
            sa.Column("submitted_by_name", sa.String(120), nullable=False),
            sa.Column("method", sa.String(10), nullable=False),
            sa.Column("path", sa.String(300), nullable=False),
            sa.Column("content_type", sa.String(120), nullable=False, server_default="application/json"),
            sa.Column("body", sa.Text(), nullable=False, server_default=""),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("reviewed_by_id", sa.Integer(), nullable=True),
            sa.Column("reviewer_note", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
            sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        )
    existing_indexes = {idx["name"] for idx in sa.inspect(op.get_bind()).get_indexes("approval_requests")}
    for name, columns in (("ix_approval_requests_tenant_id", ["tenant_id"]), ("ix_approval_requests_submitted_by_id", ["submitted_by_id"]), ("ix_approval_requests_status", ["status"])):
        if name not in existing_indexes:
            op.create_index(name, "approval_requests", columns)

    if op.get_bind().dialect.name != "postgresql":
        return
    app_role = os.getenv("POSTGRES_APP_USER", "uh_pos_app")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", app_role):
        raise RuntimeError("POSTGRES_APP_USER is not a valid PostgreSQL role name.")
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON public.approval_requests TO "{app_role}"')
    op.execute(f'GRANT USAGE, SELECT ON SEQUENCE public.approval_requests_id_seq TO "{app_role}"')
    op.execute("ALTER TABLE public.approval_requests ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.approval_requests FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS approval_requests_tenant_scope ON public.approval_requests")
    op.execute(
        f'''CREATE POLICY approval_requests_tenant_scope ON public.approval_requests
        FOR ALL TO "{app_role}"
        USING (app_private.rls_context_is_valid()
          AND current_setting('app.auth_lookup', true) = 'false'
          AND tenant_id = current_setting('app.current_tenant_id', true))
        WITH CHECK (app_private.rls_context_is_valid()
          AND current_setting('app.auth_lookup', true) = 'false'
          AND tenant_id = current_setting('app.current_tenant_id', true))'''
    )


def downgrade():
    op.drop_table("approval_requests")
