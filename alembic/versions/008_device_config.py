"""Persist per-restaurant device configuration.

Revision ID: 008_device_config
Revises: 007_rls_ext_usage
"""

from alembic import op
import sqlalchemy as sa

revision = "008_device_config"
down_revision = "007_rls_ext_usage"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("restaurant", sa.Column("device_config", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("restaurant", "device_config")
