import importlib.util
from pathlib import Path


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "006_manager_staff_memberships.py"
)
spec = importlib.util.spec_from_file_location("migration_006", MIGRATION_PATH)
migration_006 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration_006)


def test_staff_membership_function_is_fixed_path_and_has_no_tenant_selector():
    sql = migration_006.STAFF_MEMBERSHIP_FUNCTION_SQL
    header = sql.split("RETURNS integer", maxsplit=1)[0]

    assert "SECURITY DEFINER" in sql
    assert "SET search_path = pg_catalog, pg_temp" in sql
    assert "p_user_id integer" in header
    assert "p_role text" in header
    assert "restaurant_id" not in header
    assert "tenant_id" not in header


def test_staff_membership_function_checks_manager_target_and_status():
    sql = migration_006.STAFF_MEMBERSHIP_FUNCTION_SQL

    assert "app_private.rls_context_is_valid()" in sql
    assert "current_setting('app.auth_lookup', true)" in sql
    assert "current_setting('app.is_super_admin', true)" in sql
    assert "lower(actor.role) IN ('owner', 'admin')" in sql
    assert "lower(manager_membership.role) IN ('owner', 'admin')" in sql
    assert "actor.is_active = true" in sql
    assert "manager_membership.is_active = true" in sql
    assert "lower(restaurant.status) = 'active'" in sql
    assert "target.is_active = true" in sql
    assert "target.is_verified = true" in sql
    assert "p_user_id = v_actor_user_id" in sql
    assert "p_role NOT IN ('manager', 'cashier', 'staff', 'kitchen')" in sql


def test_staff_function_migration_removes_direct_app_membership_writes():
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert 'for operation in ("insert", "update", "delete"):' in source
    assert 'f"DROP POLICY IF EXISTS tenant_{operation}_restaurant_memberships "' in source
    assert "REVOKE ALL ON FUNCTION app_private.create_staff_membership" in source
    assert """f'TO "{roles["app"]}"'""" in source
    assert "CREATE POLICY staff_membership_insert_memberships" in source
