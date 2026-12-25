"""Database engine, session, and init/drop helpers."""

from contextlib import contextmanager
import hashlib
import hmac
import os
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from config.settings import settings

def normalize_database_url(url: str) -> str:
    """Ensure database URL is SQLAlchemy 2.0 compatible."""
    if not url:
        return url
    trimmed = url.strip()
    if trimmed.startswith("postgres://"):
        return "postgresql://" + trimmed[len("postgres://"):]
    return trimmed


def resolve_migration_database_url(
    environment_url: str | None,
    settings_url: str | None,
    config_url: str | None,
) -> str:
    """Prefer the runtime environment/settings URL over Alembic's static fallback."""
    for candidate in (environment_url, settings_url, config_url):
        if candidate and candidate.strip():
            return normalize_database_url(candidate)
    raise RuntimeError("No database URL is configured for Alembic migrations.")


normalized_db_url = normalize_database_url(settings.DATABASE_URL)
is_sqlite = normalized_db_url.startswith("sqlite")

if is_sqlite:
    engine = create_engine(
        normalized_db_url,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
        if ":memory:" not in normalized_db_url:
            cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()
else:
    # Vercel can run many short-lived serverless instances, so keep each pool
    # small enough to limit connections while allowing overlapping requests.
    serverless_runtime = bool(
        os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME")
    )
    engine = create_engine(
        normalized_db_url,
        pool_size=2 if serverless_runtime else 10,
        max_overflow=1 if serverless_runtime else 5,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_timeout=30,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency: yields a DB session and closes it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_user_columns():
    """Upgrade older SQLite DBs that were created before the auth fields existed."""
    if not is_sqlite:
        return

    with engine.begin() as conn:
        table_exists = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
        ).fetchone()
        if not table_exists:
            return

        existing = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
        }

        defaults = {
            "tenant_id": "VARCHAR(64) DEFAULT 'default' NOT NULL",
            "restaurant_id": "INTEGER",
            "phone": "VARCHAR(20)",
            "full_name": "VARCHAR(120)",
            "role": "VARCHAR(50) DEFAULT 'staff'",
            "is_active": "BOOLEAN DEFAULT 1",
            "is_verified": "BOOLEAN DEFAULT 1",
            "is_admin": "BOOLEAN DEFAULT 0",
            "token_version": "INTEGER DEFAULT 1 NOT NULL",
            "last_login": "DATETIME",
            "updated_at": "DATETIME",
        }

        for column_name, column_sql in defaults.items():
            if column_name not in existing:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {column_name} {column_sql}"))


def ensure_tenant_columns():
    """Add missing SaaS tenant columns to existing SQLite tables without resetting data."""
    if not is_sqlite:
        return

    tenant_tables = (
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
        "subscription_plans",
        "revoked_tokens",
    )
    with engine.begin() as conn:
        for table_name in tenant_tables:
            table_exists = conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table' AND name=:table_name"),
                {"table_name": table_name},
            ).fetchone()
            if not table_exists:
                continue
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            }
            if "tenant_id" not in existing:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN tenant_id VARCHAR(64)"))
                conn.execute(text(f"UPDATE {table_name} SET tenant_id = 'default' WHERE tenant_id IS NULL"))
            if "restaurant_id" not in existing:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN restaurant_id INTEGER"))


def ensure_restaurant_columns():
    """Upgrade older SQLite restaurant tables with SaaS lifecycle columns."""
    if not is_sqlite:
        return

    with engine.begin() as conn:
        table_exists = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='restaurant'")
        ).fetchone()
        if not table_exists:
            return

        existing = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(restaurant)")).fetchall()
        }
        defaults = {
            "tenant_id": "VARCHAR(64)",
            "owner_id": "INTEGER",
            "tagline": "VARCHAR(150)",
            "gst_number": "VARCHAR(30)",
            "fssai_number": "VARCHAR(30)",
            "status": "VARCHAR(20) DEFAULT 'active' NOT NULL",
            "setup_completed": "BOOLEAN DEFAULT 0 NOT NULL",
            "setup_step": "INTEGER DEFAULT 1 NOT NULL",
            "plan_code": "VARCHAR(40) DEFAULT 'free_trial' NOT NULL",
            "subscription_status": "VARCHAR(30) DEFAULT 'trial' NOT NULL",
            "trial_ends_at": "DATETIME",
            "created_at": "DATETIME",
            "updated_at": "DATETIME",
        }
        for column_name, column_sql in defaults.items():
            if column_name not in existing:
                conn.execute(text(f"ALTER TABLE restaurant ADD COLUMN {column_name} {column_sql}"))


def ensure_order_bill_columns():
    """Upgrade older SQLite DBs to keep order-level bill metadata."""
    if not is_sqlite:
        return

    with engine.begin() as conn:
        table_exists = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='orders'")
        ).fetchone()
        if table_exists:
            existing = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(orders)")).fetchall()
            }

            defaults = {
                "bill_id": "INTEGER",
                "billed_at": "DATETIME",
                "bill_details": "TEXT",
                "kot_number": "VARCHAR(30)",
                "tenant_id": "VARCHAR(50) DEFAULT 'default'",
            }

            for column_name, column_sql in defaults.items():
                if column_name not in existing:
                    conn.execute(text(f"ALTER TABLE orders ADD COLUMN {column_name} {column_sql}"))

        bills_exists = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='bills'")
        ).fetchone()
        if bills_exists:
            bill_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(bills)")).fetchall()
            }
            bill_column_defaults = {
                "status": "VARCHAR(20) DEFAULT 'active' NOT NULL",
                "cancelled_at": "DATETIME",
                "cancel_reason": "TEXT",
                "cancelled_by": "INTEGER",
                "idempotency_key": "VARCHAR(80)",
            }
            for column_name, column_definition in bill_column_defaults.items():
                if column_name not in bill_cols:
                    conn.execute(
                        text(f"ALTER TABLE bills ADD COLUMN {column_name} {column_definition}")
                    )
            conn.execute(
                text("CREATE UNIQUE INDEX IF NOT EXISTS ix_bills_idempotency_key ON bills (idempotency_key)")
            )


def ensure_business_operation_columns():
    """Upgrade older SQLite DBs with operation metadata used by reports and billing."""
    if not is_sqlite:
        return

    columns_by_table = {
        "suppliers": {
            "is_active": "BOOLEAN NOT NULL DEFAULT 1",
        },
        "purchase_records": {
            "amount_paid": "NUMERIC(14, 2) NOT NULL DEFAULT 0",
            "payment_status": "VARCHAR(20) NOT NULL DEFAULT 'unpaid'",
            "payment_method": "VARCHAR(20)",
            "idempotency_key": "VARCHAR(80)",
            "purchase_date": "DATETIME",
        },
        "expenses": {
            "payment_method": "VARCHAR(20) NOT NULL DEFAULT 'cash'",
            "status": "VARCHAR(20) NOT NULL DEFAULT 'posted'",
            "voided_at": "DATETIME",
            "void_reason": "TEXT",
            "voided_by": "INTEGER",
            "updated_at": "DATETIME",
        },
    }

    with engine.begin() as conn:
        for table_name, columns in columns_by_table.items():
            table_exists = conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table' AND name=:table_name"),
                {"table_name": table_name},
            ).fetchone()
            if not table_exists:
                continue

            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            }
            for column_name, column_definition in columns.items():
                if column_name not in existing:
                    conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}")
                    )
                    existing.add(column_name)

            if table_name in ("purchase_records", "expenses") and "created_at" in existing:
                date_column = "purchase_date" if table_name == "purchase_records" else "updated_at"
                if date_column in existing:
                    conn.execute(
                        text(f"UPDATE {table_name} SET {date_column} = created_at WHERE {date_column} IS NULL")
                    )


@event.listens_for(Session, "before_flush")
def _sync_restaurant_id_before_flush(session, flush_context, instances):
    """Ensure every tenant-scoped record carries both tenant_id and restaurant_id."""
    from models.restaurant import Restaurant

    cache = {}
    for obj in list(session.new) + list(session.dirty):
        if isinstance(obj, Restaurant) or not hasattr(obj, "restaurant_id") or not hasattr(obj, "tenant_id"):
            continue
        if getattr(obj, "restaurant_id", None) is not None:
            continue
        tid = getattr(obj, "tenant_id", None)
        if not tid:
            continue
        if tid not in cache:
            # Check pending Restaurant in session.new first before DB lookup
            rest_obj = next(
                (r for r in session.new if isinstance(r, Restaurant) and r.tenant_id == tid and r.id is not None),
                None,
            )
            if rest_obj is None:
                rest_obj = session.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
            cache[tid] = rest_obj.id if rest_obj else None
        if cache[tid] is not None:
            obj.restaurant_id = cache[tid]


def set_pg_tenant_context(db: Session, tenant_id: str | None = None, restaurant_id: int | None = None, is_super_admin: bool = False, user_id: int | None = None) -> None:
    """Set a transaction-bound signed tenant context for PostgreSQL Row-Level Security."""
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    _store_pg_context(
        db,
        {
            "tenant_id": tenant_id or "",
            "restaurant_id": str(restaurant_id) if restaurant_id is not None else "",
            "user_id": str(user_id) if user_id is not None else "",
            "is_super_admin": bool(is_super_admin),
            "auth_lookup": False,
        },
    )


def clear_pg_tenant_context(db: Session) -> None:
    """Clear the session's PostgreSQL context and remove it from later transactions."""
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    db.info.pop("pg_tenant_context", None)
    db.execute(
        text(
            """
            SELECT
                set_config('app.context_xid', '', true),
                set_config('app.context_signature', '', true),
                set_config('app.current_tenant_id', '', true),
                set_config('app.current_restaurant_id', '', true),
                set_config('app.current_user_id', '', true),
                set_config('app.is_super_admin', 'false', true),
                set_config('app.auth_lookup', 'false', true)
            """
        )
    )


def set_pg_auth_lookup(db: Session) -> None:
    """Set a signed, transaction-bound context for authentication bootstrap queries."""
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    _store_pg_context(
        db,
        {
            "tenant_id": "",
            "restaurant_id": "",
            "user_id": "",
            "is_super_admin": False,
            "auth_lookup": True,
        },
    )


_PG_CONTEXT_SEPARATOR = "\x1f"


def _pg_context_payload(transaction_id: str, context: dict[str, object]) -> str:
    fields = (
        transaction_id,
        str(context["tenant_id"]),
        str(context["restaurant_id"]),
        str(context["user_id"]),
        "true" if context["is_super_admin"] else "false",
        "true" if context["auth_lookup"] else "false",
    )
    if any(_PG_CONTEXT_SEPARATOR in value for value in fields):
        raise ValueError("PostgreSQL tenant context contains an invalid separator.")
    return _PG_CONTEXT_SEPARATOR.join(fields)


def _apply_pg_context(connection, context: dict[str, object]) -> None:
    signing_key = settings.RLS_CONTEXT_SIGNING_KEY.strip()
    if len(signing_key.encode("utf-8")) < 32:
        raise RuntimeError("RLS_CONTEXT_SIGNING_KEY is required for PostgreSQL tenant context.")

    transaction_id = str(connection.execute(text("SELECT txid_current()")).scalar_one())
    payload = _pg_context_payload(transaction_id, context)
    signature = hmac.new(
        signing_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    connection.execute(
        text(
            """
            SELECT
                set_config('app.context_xid', :xid, true),
                set_config('app.context_signature', :signature, true),
                set_config('app.current_tenant_id', :tenant_id, true),
                set_config('app.current_restaurant_id', :restaurant_id, true),
                set_config('app.current_user_id', :user_id, true),
                set_config('app.is_super_admin', :is_super_admin, true),
                set_config('app.auth_lookup', :auth_lookup, true)
            """
        ),
        {
            "xid": transaction_id,
            "signature": signature,
            "tenant_id": context["tenant_id"],
            "restaurant_id": context["restaurant_id"],
            "user_id": context["user_id"],
            "is_super_admin": "true" if context["is_super_admin"] else "false",
            "auth_lookup": "true" if context["auth_lookup"] else "false",
        },
    )


def _store_pg_context(db: Session, context: dict[str, object]) -> None:
    had_transaction = db.in_transaction()
    db.info["pg_tenant_context"] = context
    connection = db.connection()
    if had_transaction:
        _apply_pg_context(connection, context)


@event.listens_for(Session, "after_begin")
def _restore_pg_context_after_begin(session, transaction, connection):
    context = session.info.get("pg_tenant_context")
    if context is not None and connection.dialect.name == "postgresql":
        _apply_pg_context(connection, context)


@contextmanager
def tenant_transaction(db: Session, tenant_id: str, restaurant_id: int, user_id: int, is_super_admin: bool = False):
    """Establish tenant context inside one transaction and always clear it."""
    set_pg_tenant_context(
        db,
        tenant_id=tenant_id,
        restaurant_id=restaurant_id,
        user_id=user_id,
        is_super_admin=is_super_admin,
    )
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        clear_pg_tenant_context(db)


def init_db(force: bool = False):
    """Create all tables (dev safety net for SQLite; controlled migrations for PostgreSQL)."""
    if not is_sqlite and not force:
        return
    from models import (  # noqa: F401
        user, category, menu_item, customer, restaurant, subscription,
        table, order, order_item, payment, bill, tax, inventory, audit_log, approval, staff_workflow, menu_image,
    )
    Base.metadata.create_all(bind=engine)
    if is_sqlite:
        ensure_user_columns()
        ensure_tenant_columns()
        ensure_restaurant_columns()
        ensure_order_bill_columns()
        ensure_business_operation_columns()


def drop_db():
    """Drop all tables. Dev only."""
    from models import (  # noqa: F401
        user, category, menu_item, customer, restaurant, subscription,
        table, order, order_item, payment, bill, tax, inventory, audit_log, approval, staff_workflow, menu_image,
    )
    Base.metadata.drop_all(bind=engine)
