"""Database engine, session, and init/drop helpers."""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from config.settings import settings

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False}
    if settings.DATABASE_URL.startswith("sqlite")
    else {},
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
    if not settings.DATABASE_URL.startswith("sqlite"):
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
            "phone": "VARCHAR(20)",
            "full_name": "VARCHAR(120)",
            "role": "VARCHAR(50) DEFAULT 'staff'",
            "is_active": "BOOLEAN DEFAULT 1",
            "is_admin": "BOOLEAN DEFAULT 0",
            "last_login": "DATETIME",
            "updated_at": "DATETIME",
        }

        for column_name, column_sql in defaults.items():
            if column_name not in existing:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {column_name} {column_sql}"))


def ensure_order_bill_columns():
    """Upgrade older SQLite DBs to keep order-level bill metadata."""
    if not settings.DATABASE_URL.startswith("sqlite"):
        return

    with engine.begin() as conn:
        table_exists = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='orders'")
        ).fetchone()
        if not table_exists:
            return

        existing = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(orders)")).fetchall()
        }

        defaults = {
            "bill_id": "INTEGER",
            "billed_at": "DATETIME",
            "bill_details": "TEXT",
        }

        for column_name, column_sql in defaults.items():
            if column_name not in existing:
                conn.execute(text(f"ALTER TABLE orders ADD COLUMN {column_name} {column_sql}"))


def init_db():
    """Create all tables (dev safety net; use Alembic in production)."""
    from models import (  # noqa: F401
        user, category, menu_item, customer, restaurant,
        table, order, order_item, payment, bill, tax, inventory,
    )
    Base.metadata.create_all(bind=engine)
    ensure_user_columns()
    ensure_order_bill_columns()


def drop_db():
    """Drop all tables. Dev only."""
    from models import (  # noqa: F401
        user, category, menu_item, customer, restaurant,
        table, order, order_item, payment, bill, tax, inventory,
    )
    Base.metadata.drop_all(bind=engine)