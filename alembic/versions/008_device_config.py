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
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("restaurant")}
    if "device_config" not in columns:
        op.add_column("restaurant", sa.Column("device_config", sa.JSON(), nullable=True))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("restaurant")}
    if "device_config" in columns:
        op.drop_column("restaurant", "device_config")
