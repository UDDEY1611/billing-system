from pathlib import Path
import runpy

import pytest

from config.database import (
    _pg_context_payload,
    resolve_migration_database_url,
    set_pg_tenant_context,
)
from config.settings import settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_migration_database_url_prefers_environment_then_runtime_settings():
    assert resolve_migration_database_url(
        "postgres://env/db",
        "sqlite:///./runtime.db",
        "sqlite:///./saas_pos.db",
    ) == "postgresql+psycopg2://env/db"
    assert resolve_migration_database_url(
        None,
        "sqlite:///./runtime.db",
        "sqlite:///./saas_pos.db",
    ) == "sqlite:///./runtime.db"


def test_postgres_rls_includes_inventory_business_tables():
    migration = runpy.run_path(
        str(PROJECT_ROOT / "alembic" / "versions" / "001_multi_tenant_saas_and_rls.py")
    )
    expected_tables = {
        "recipe_ingredients",
        "suppliers",
        "purchase_records",
        "expenses",
    }

    assert expected_tables.issubset(set(migration["TENANT_TABLES"]))

    policy_sql = (PROJECT_ROOT / "migrations" / "postgres_rls_policies.sql").read_text(
        encoding="utf-8"
    )
    assert all(f"'{table}'" in policy_sql for table in expected_tables)


def test_migration_inserts_restaurants_before_users():
    migration = runpy.run_path(
        str(PROJECT_ROOT / "scripts" / "migrate_sqlite_to_supabase.py")
    )
    table_order = [table for table, _ in migration["MIGRATION_MODELS"]]

    assert table_order.index("restaurant") < table_order.index("users")


def test_postgres_context_signature_binds_tenant_and_transaction():
    context = {
        "tenant_id": "tenant-a",
        "restaurant_id": "41",
        "user_id": "7",
        "is_super_admin": False,
        "auth_lookup": False,
    }

    original = _pg_context_payload("100", context)
    other_transaction = _pg_context_payload("101", context)
    other_tenant = _pg_context_payload("100", {**context, "tenant_id": "tenant-b"})

    assert original != other_transaction
    assert original != other_tenant


def test_postgres_tenant_context_errors_are_not_suppressed(monkeypatch):
    class FailingConnection:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("RLS context unavailable")

    class PostgresBind:
        class dialect:
            name = "postgresql"

    class FailingSession:
        info = {}

        def get_bind(self):
            return PostgresBind()

        def in_transaction(self):
            return True

        def connection(self):
            return FailingConnection()

    monkeypatch.setattr(settings, "RLS_CONTEXT_SIGNING_KEY", "x" * 32)
    with pytest.raises(RuntimeError, match="RLS context unavailable"):
        set_pg_tenant_context(FailingSession(), tenant_id="test-tenant")
