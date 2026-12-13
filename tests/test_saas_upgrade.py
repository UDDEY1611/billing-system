from datetime import datetime
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config.database import Base, get_db
from main import app
from models.bill import Bill
from models.category import Category
from models.menu_item import MenuItem
from models.order import Order
from models.restaurant import Restaurant
from models.subscription import RestaurantSubscription
from models.user import User
from utils.rate_limit import SlidingWindowRateLimiter, rate_limiter
from utils.security import create_access_token, get_password_hash


TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


def _setup_test_db():
    rate_limiter.clear()
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_db


def _teardown_test_db():
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=test_engine)
    rate_limiter.clear()


def _seed_super_admin() -> str:
    with TestingSession() as db:
        sa = User(
            tenant_id="platform",
            restaurant_id=None,
            username="superadmin",
            email="super@uhbilling.com",
            full_name="Platform Super Admin",
            hashed_password=get_password_hash("SuperStrongPass123!"),
            role="super_admin",
            is_active=True,
            is_verified=True,
            token_version=1,
        )
        db.add(sa)
        db.commit()
        db.refresh(sa)
        return create_access_token(
            data={"sub": str(sa.id), "uid": sa.id, "tid": "platform", "role": "super_admin", "tv": 1},
            token_type="access",
        )


def test_super_admin_and_owner_staff_3_tier_rbac():
    _setup_test_db()
    try:
        client = TestClient(app)

        # Public registration cannot create super_admin
        reg = client.post(
            "/api/auth/register",
            json={
                "username": "owner_rbac",
                "email": "owner_rbac@test.com",
                "password": "Password123!",
                "confirm_password": "Password123!",
                "full_name": "RBAC Owner",
                "phone": "9876506001",
                "restaurant_name": "Spice Wing",
                "role": "super_admin",
            },
        )
        assert reg.status_code == 200
        owner_data = reg.json()
        assert owner_data["user"]["role"] == "owner"
        assert owner_data["user"]["is_super_admin"] is False
        owner_hdr = {"Authorization": f"Bearer {owner_data['access_token']}"}

        # Owner creates cashier
        staff_res = client.post(
            "/api/staff",
            json={
                "username": "cashier_rbac",
                "email": "cashier_rbac@test.com",
                "password": "StaffPass123!",
                "role": "cashier",
            },
            headers=owner_hdr,
        )
        assert staff_res.status_code == 200
        cashier_login = client.post(
            "/api/auth/login",
            json={"email": "cashier_rbac@test.com", "password": "StaffPass123!"},
        )
        cashier_hdr = {"Authorization": f"Bearer {cashier_login.json()['access_token']}"}

        # Neither owner nor cashier can access platform admin APIs
        for hdr in (owner_hdr, cashier_hdr):
            assert client.get("/api/admin/overview", headers=hdr).status_code == 403
            assert client.get("/api/admin/restaurants", headers=hdr).status_code == 403
            assert client.get("/api/admin/audit-logs", headers=hdr).status_code == 403
            assert client.patch("/api/admin/restaurants/1/status", json={"status": "suspended"}, headers=hdr).status_code == 403
            assert client.get("/admin", headers=hdr).status_code == 403

        # Super Admin accesses platform admin HTML & APIs cleanly
        sa_token = _seed_super_admin()
        sa_hdr = {"Authorization": f"Bearer {sa_token}"}

        assert client.get("/admin", headers=sa_hdr).status_code == 200
        ov = client.get("/api/admin/overview", headers=sa_hdr)
        assert ov.status_code == 200
        assert ov.json()["total_restaurants"] == 1
        assert ov.json()["total_owners"] == 1
        assert ov.json()["total_staff"] == 1

        rests = client.get("/api/admin/restaurants?limit=10&offset=0", headers=sa_hdr)
        assert rests.status_code == 200
        assert rests.json()["total"] == 1
        assert rests.json()["items"][0]["name"] == "Spice Wing"
    finally:
        _teardown_test_db()


def test_platform_admin_suspend_activate_and_subscription():
    _setup_test_db()
    try:
        client = TestClient(app)
        reg_a = client.post(
            "/api/auth/register",
            json={"username": "rest_a", "email": "a@rest.com", "password": "Password123!", "confirm_password": "Password123!", "full_name": "Restaurant A Owner", "phone": "9876506002", "restaurant_name": "Rest A"},
        ).json()
        reg_b = client.post(
            "/api/auth/register",
            json={"username": "rest_b", "email": "b@rest.com", "password": "Password123!", "confirm_password": "Password123!", "full_name": "Restaurant B Owner", "phone": "9876506003", "restaurant_name": "Rest B"},
        ).json()

        hdr_a = {"Authorization": f"Bearer {reg_a['access_token']}"}
        hdr_b = {"Authorization": f"Bearer {reg_b['access_token']}"}
        rest_a_id = reg_a["user"]["restaurant_id"]
        assert rest_a_id is not None

        # Verify default trial subscription created
        with TestingSession() as db:
            sub = db.query(RestaurantSubscription).filter(RestaurantSubscription.restaurant_id == rest_a_id).first()
            assert sub is not None
            assert sub.plan_code == "free_trial"
            assert sub.status == "trial"

        sa_hdr = {"Authorization": f"Bearer {_seed_super_admin()}"}

        # Super Admin upgrades subscription of Rest A to starter
        sub_upd = client.patch(
            f"/api/admin/restaurants/{rest_a_id}/subscription",
            json={"plan_code": "starter", "subscription_status": "active", "extend_days": 30},
            headers=sa_hdr,
        )
        assert sub_upd.status_code == 200
        assert sub_upd.json()["plan_code"] == "starter"

        # Super Admin suspends Rest A
        susp = client.patch(
            f"/api/admin/restaurants/{rest_a_id}/status",
            json={"status": "suspended", "reason": "Non-payment"},
            headers=sa_hdr,
        )
        assert susp.status_code == 200

        # Rest A existing token & new login are rejected, while Rest B remains operational
        assert client.get("/menu/api", headers=hdr_a).status_code in (401, 403)
        login_a = client.post("/api/auth/login", json={"email": "a@rest.com", "password": "Password123!"})
        assert login_a.status_code == 403
        assert client.get("/menu/api", headers=hdr_b).status_code == 200

        # Reactivate Rest A
        act = client.patch(
            f"/api/admin/restaurants/{rest_a_id}/status",
            json={"status": "active", "reason": "Resolved"},
            headers=sa_hdr,
        )
        assert act.status_code == 200
        assert client.post("/api/auth/login", json={"email": "a@rest.com", "password": "Password123!"}).status_code == 200
    finally:
        _teardown_test_db()


def test_restaurant_registration_redirect_and_10_step_setup_wizard(monkeypatch, tmp_path):
    import routes.device_routes as device_routes
    monkeypatch.setattr(device_routes, "BASE_DIR", tmp_path)
    monkeypatch.setattr(device_routes, "CONFIG_FILE", tmp_path / "device_config.json")

    _setup_test_db()
    try:
        client = TestClient(app, follow_redirects=False)

        # Duplicate HTML registration returns clean 400
        resp = client.post(
            "/register",
            data={
                "full_name": "Wizard Owner",
                "restaurant_name": "Crisp & Co",
                "restaurant_address": "MG Road, Bengaluru",
                "username": "wizard_owner",
                "email": "wizard@crisp.com",
                "phone": "9876543210",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
        )
        assert resp.status_code == 303
        assert resp.headers["location"] == "/setup"

        # Duplicate check fails gracefully with 400
        dup = client.post(
            "/register",
            data={
                "full_name": "Dup Owner",
                "restaurant_name": "Dup",
                "username": "wizard_owner",
                "email": "wizard@crisp.com",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
        )
        assert dup.status_code == 400

        # Logged-in owner opens 10-step setup wizard
        assert client.get("/setup").status_code == 200
        st0 = client.get("/setup/api/status").json()
        assert st0["setup_completed"] is False
        assert st0["restaurant"]["name"] == "Crisp & Co"
        assert st0["counts"]["categories"] == 0
        assert st0["counts"]["menu_items"] == 0

        # Execute steps 1..10
        assert client.put("/settings/api", json={"name": "Crisp & Co", "tagline": "Fresh Fried"}).status_code == 200
        assert client.post("/setup/api/step", json={"step": 2}).status_code == 200
        assert client.put("/settings/api", json={"address": "MG Road 42", "gst_number": "29ABCDE1234F1Z5"}).status_code == 200
        cat = client.post("/categories/api", json={"name": "Fried Chicken"}).json()
        item = client.post("/menu/api", json={"name": "Hot Wings", "price": 180.0, "category_id": cat["id"]}).json()
        assert client.put("/settings/api", json={"tax_percent": 5.0, "parcel_charge_default": 10.0}).status_code == 200
        assert client.post("/tables/api", json={"table_number": "T1", "capacity": 4}).status_code == 200
        assert client.post("/inventory/api/items", json={"name": "Wings Stock", "unit": "pcs", "quantity": 50.0, "menu_item_id": item["id"]}).status_code == 200
        assert client.post("/devices/api/config", json={"paper_width": "80mm", "default_printer": "browser"}).status_code == 200
        assert client.post("/api/staff", json={"username": "wiz_cashier", "email": "c@crisp.com", "password": "Password123!", "role": "cashier"}).status_code == 200
        done = client.post("/setup/api/complete")
        assert done.status_code == 200
        assert done.json()["setup_completed"] is True

        # Verify restaurant_id ForeignKey populated on created records
        with TestingSession() as db:
            rest = db.query(Restaurant).filter(Restaurant.name == "Crisp & Co").first()
            assert rest is not None and rest.setup_completed is True
            c_row = db.query(Category).filter(Category.id == cat["id"]).first()
            m_row = db.query(MenuItem).filter(MenuItem.id == item["id"]).first()
            assert c_row.restaurant_id == rest.id
            assert m_row.restaurant_id == rest.id
    finally:
        _teardown_test_db()


def test_redis_rate_limiter_mock_and_fallback():
    class _FakePipe:
        def __init__(self, store):
            self.store = store
            self.key = None
        def incr(self, k, amt=1):
            self.key = k
            self.store[k] = self.store.get(k, 0) + amt
            return self
        def ttl(self, k):
            return self
        def execute(self):
            return (self.store[self.key], -1)

    class _FakeRedis:
        def __init__(self):
            self.store = {}
        def pipeline(self):
            return _FakePipe(self.store)
        def expire(self, k, sec):
            pass
        def scan_iter(self, pattern):
            return list(self.store.keys())
        def delete(self, k):
            self.store.pop(k, None)

    rl = SlidingWindowRateLimiter(redis_client=_FakeRedis())
    assert rl.backend_name == "redis"
    rl.check("k1", max_requests=2, window_seconds=60)
    rl.check("k1", max_requests=2, window_seconds=60)
    try:
        rl.check("k1", max_requests=2, window_seconds=60)
        assert False, "Expected 429 HTTPException"
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 429

    # Failing Redis transparently falls back to memory without crashing
    class _BrokenRedis:
        def pipeline(self):
            raise ConnectionError("Redis offline")

    rl_fallback = SlidingWindowRateLimiter(redis_client=_BrokenRedis())
    rl_fallback.check("k2", max_requests=1, window_seconds=60)
    try:
        rl_fallback.check("k2", max_requests=1, window_seconds=60)
        assert False, "Expected 429 from fallback memory limiter"
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 429


def test_redis_rate_limiter_retries_after_initial_connection_failure(monkeypatch):
    import sys
    from types import SimpleNamespace

    import utils.rate_limit as rate_limit_module
    from config.settings import settings

    current_time = [0.0]
    monkeypatch.setattr(rate_limit_module.time, "monotonic", lambda: current_time[0])
    monkeypatch.setattr(settings, "REDIS_URL", "redis://phase6-test")

    class _RecoveredRedis:
        def ping(self):
            return True

    class _RedisFactory:
        attempts = 0

        @classmethod
        def from_url(cls, *_args, **_kwargs):
            cls.attempts += 1
            if cls.attempts == 1:
                raise ConnectionError("Redis starting")
            return _RecoveredRedis()

    monkeypatch.setitem(sys.modules, "redis", SimpleNamespace(Redis=_RedisFactory))

    limiter = SlidingWindowRateLimiter()
    assert limiter.backend_name == "memory"
    assert limiter.backend_name == "memory"
    assert _RedisFactory.attempts == 1

    current_time[0] += 31
    assert limiter.backend_name == "redis"
    assert _RedisFactory.attempts == 2


def test_alembic_fresh_migration_creates_all_saas_tables(monkeypatch, tmp_path):
    import sqlite3
    from alembic import command
    from alembic.config import Config
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    db_file = tmp_path / "alembic_fresh_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")

    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(cfg, "head")

    con = sqlite3.connect(str(db_file))
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    con.close()

    expected = {
        "alembic_version",
        "restaurant",
        "users",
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
        "revoked_tokens",
        "subscription_plans",
        "restaurant_subscriptions",
    }
    assert expected.issubset(tables)

