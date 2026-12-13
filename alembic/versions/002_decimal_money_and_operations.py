"""Use fixed-scale decimals and persist operation metadata.

Revision ID: 002_decimal_money_operations
Revises: 001_multi_tenant_saas_rls
"""

from alembic import op
import sqlalchemy as sa

revision = "002_decimal_money_operations"
down_revision = "001_multi_tenant_saas_rls"
branch_labels = None
depends_on = None

NUMERIC_COLUMNS = {
    "menu_items": {
        "price": sa.Numeric(14, 2),
        "cost_price": sa.Numeric(14, 2),
    },
    "orders": {
        "subtotal": sa.Numeric(14, 2),
        "tax_amount": sa.Numeric(14, 2),
        "discount": sa.Numeric(14, 2),
        "service_charge": sa.Numeric(14, 2),
        "total_amount": sa.Numeric(14, 2),
    },
    "order_items": {
        "unit_price": sa.Numeric(14, 2),
        "discount": sa.Numeric(14, 2),
        "tax_percent": sa.Numeric(7, 4),
        "subtotal": sa.Numeric(14, 2),
    },
    "bills": {
        "subtotal": sa.Numeric(14, 2),
        "tax_percent": sa.Numeric(7, 4),
        "tax": sa.Numeric(14, 2),
        "discount": sa.Numeric(14, 2),
        "service_charge": sa.Numeric(14, 2),
        "round_off": sa.Numeric(14, 2),
        "total": sa.Numeric(14, 2),
    },
    "payments": {"amount": sa.Numeric(14, 2)},
    "customers": {"total_spent": sa.Numeric(14, 2)},
    "restaurant": {
        "tax_percent": sa.Numeric(7, 4),
        "service_charge_percent": sa.Numeric(7, 4),
        "parcel_charge_default": sa.Numeric(14, 2),
    },
    "taxes": {"percent": sa.Numeric(7, 4)},
    "subscription_plans": {"price_monthly": sa.Numeric(14, 2)},
    "inventory_items": {
        "quantity": sa.Numeric(14, 3),
        "reorder_level": sa.Numeric(14, 3),
        "cost_per_unit": sa.Numeric(14, 4),
    },
    "stock_movements": {"quantity": sa.Numeric(14, 3)},
    "recipe_ingredients": {"quantity": sa.Numeric(14, 3)},
    "purchase_records": {
        "quantity": sa.Numeric(14, 3),
        "unit_cost": sa.Numeric(14, 4),
        "total_cost": sa.Numeric(14, 2),
    },
    "expenses": {"amount": sa.Numeric(14, 2)},
}


ADDITIONAL_COLUMNS = {
    "suppliers": (
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    ),
    "purchase_records": (
        sa.Column("amount_paid", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("payment_status", sa.String(20), nullable=False, server_default="unpaid"),
        sa.Column("payment_method", sa.String(20), nullable=True),
        sa.Column("idempotency_key", sa.String(80), nullable=True),
        sa.Column("purchase_date", sa.DateTime(), nullable=True),
    ),
    "expenses": (
        sa.Column("payment_method", sa.String(20), nullable=False, server_default="cash"),
        sa.Column("status", sa.String(20), nullable=False, server_default="posted"),
        sa.Column("voided_at", sa.DateTime(), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("voided_by", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    ),
    "bills": (
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("cancelled_at", sa.DateTime(), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("cancelled_by", sa.Integer(), nullable=True),
    ),
}


def _column_map(bind, table_name):
    return {column["name"]: column for column in sa.inspect(bind).get_columns(table_name)}


def _add_missing_columns(bind):
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    for table_name, columns in ADDITIONAL_COLUMNS.items():
        if table_name not in tables:
            continue
        existing = _column_map(bind, table_name)
        for column in columns:
            if column.name not in existing:
                op.add_column(table_name, column)


def _convert_numeric_columns(bind):
    inspector = sa.inspect(bind)
    for table_name, columns in NUMERIC_COLUMNS.items():
        if table_name not in inspector.get_table_names():
            continue
        existing = _column_map(bind, table_name)
        conversions = [
            (column_name, target_type, existing[column_name])
            for column_name, target_type in columns.items()
            if column_name in existing and not isinstance(existing[column_name]["type"], sa.Numeric)
        ]
        if not conversions:
            continue
        with op.batch_alter_table(table_name) as batch:
            for column_name, target_type, column in conversions:
                kwargs = {}
                if bind.dialect.name == "postgresql":
                    kwargs["postgresql_using"] = f'"{column_name}"::numeric'
                batch.alter_column(
                    column_name,
                    existing_type=column["type"],
                    existing_nullable=column["nullable"],
                    type_=target_type,
                    **kwargs,
                )


def _create_purchase_idempotency_index(bind):
    inspector = sa.inspect(bind)
    if "purchase_records" not in inspector.get_table_names():
        return
    indexes = {index["name"] for index in inspector.get_indexes("purchase_records")}
    if "uq_purchase_tenant_idempotency" not in indexes:
        op.create_index(
            "uq_purchase_tenant_idempotency",
            "purchase_records",
            ["tenant_id", "idempotency_key"],
            unique=True,
        )


def _add_actor_foreign_keys(bind):
    for table_name, column_name, constraint_name in (
        ("expenses", "voided_by", "fk_expenses_voided_by_users"),
        ("bills", "cancelled_by", "fk_bills_cancelled_by_users"),
    ):
        inspector = sa.inspect(bind)
        if table_name not in inspector.get_table_names():
            continue
        foreign_keys = inspector.get_foreign_keys(table_name)
        if any(fk.get("constrained_columns") == [column_name] for fk in foreign_keys):
            continue
        with op.batch_alter_table(table_name) as batch:
            batch.create_foreign_key(
                constraint_name,
                "users",
                [column_name],
                ["id"],
                ondelete="SET NULL",
            )


def _backfill_operation_metadata(bind):
    tables = set(sa.inspect(bind).get_table_names())
    if "purchase_records" in tables:
        columns = _column_map(bind, "purchase_records")
        if "purchase_date" in columns:
            bind.execute(
                sa.text(
                    "UPDATE purchase_records SET purchase_date = created_at "
                    "WHERE purchase_date IS NULL"
                )
            )
    if "expenses" in tables:
        columns = _column_map(bind, "expenses")
        if "updated_at" in columns:
            bind.execute(
                sa.text("UPDATE expenses SET updated_at = created_at WHERE updated_at IS NULL")
            )


def upgrade():
    bind = op.get_bind()
    _add_missing_columns(bind)
    _backfill_operation_metadata(bind)
    _convert_numeric_columns(bind)
    _add_actor_foreign_keys(bind)
    _create_purchase_idempotency_index(bind)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = {index["name"] for index in inspector.get_indexes("purchase_records")}
    if "uq_purchase_tenant_idempotency" in indexes:
        op.drop_index("uq_purchase_tenant_idempotency", table_name="purchase_records")
    for table_name, columns in NUMERIC_COLUMNS.items():
        if table_name not in inspector.get_table_names():
            continue
        existing = _column_map(bind, table_name)
        conversions = [
            (column_name, existing[column_name])
            for column_name in columns
            if column_name in existing and isinstance(existing[column_name]["type"], sa.Numeric)
        ]
        if not conversions:
            continue
        with op.batch_alter_table(table_name) as batch:
            for column_name, column in conversions:
                batch.alter_column(
                    column_name,
                    existing_type=column["type"],
                    existing_nullable=column["nullable"],
                    type_=sa.Float(),
                )
