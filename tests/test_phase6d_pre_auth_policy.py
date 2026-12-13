import importlib.util
from pathlib import Path


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "005_narrow_auth_lookup.py"
)
spec = importlib.util.spec_from_file_location("migration_005", MIGRATION_PATH)
migration_005 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration_005)


def test_auth_lookup_is_select_only_for_bootstrap_tables():
    for table_name in migration_005.AUTH_TABLES:
        expressions = migration_005.policy_expressions(table_name)
        assert "app.auth_lookup" in expressions["select"]
        assert all(
            "app.auth_lookup" not in expressions[operation]
            for operation in ("insert", "update", "delete")
        )


def test_registration_function_has_fixed_identity_and_search_path():
    sql = migration_005.REGISTRATION_FUNCTION_SQL
    header = sql.split("RETURNS TABLE", maxsplit=1)[0]

    assert "SECURITY DEFINER" in sql
    assert "SET search_path = pg_catalog, pg_temp" in sql
    assert "app_private.register_restaurant_owner" in header
    assert "p_tenant_id" not in header
    assert "p_role" not in header
    assert "p_is_super_admin" not in header
    assert "p_is_verified" not in header
    assert "'owner'" in sql
    assert "pg_catalog.gen_random_uuid()" in sql
