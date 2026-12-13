import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config.database import Base, get_db
from main import app
from models.user import User
from utils.rate_limit import rate_limiter
from utils.security import create_access_token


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


@pytest.fixture(autouse=True)
def saas_db():
    rate_limiter.clear()
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_db
    yield
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=test_engine)
    rate_limiter.clear()


def test_complete_multi_restaurant_onboarding_and_strict_isolation(monkeypatch, tmp_path):
    import routes.device_routes as device_routes
    monkeypatch.setattr(device_routes, "BASE_DIR", tmp_path)
    monkeypatch.setattr(device_routes, "CONFIG_FILE", tmp_path / "device_config.json")

    client = TestClient(app)

    # 1. Two independent restaurant owners register
    reg_a = client.post(
        "/api/auth/register",
        json={
            "username": "owner_alpha",
            "email": "owner@alpha.com",
            "password": "AlphaPass123!",
            "confirm_password": "AlphaPass123!",
            "full_name": "Alpha Owner",
            "phone": "9876502001",
            "restaurant_name": "Alpha Crispy Chicken",
        },
    )
    assert reg_a.status_code == 200
    tok_a = reg_a.json()["access_token"]
    tid_a = reg_a.json()["user"]["tenant_id"]
    hdr_a = {"Authorization": f"Bearer {tok_a}"}
    assert reg_a.json()["user"]["role"] == "owner"

    reg_b = client.post(
        "/api/auth/register",
        json={
            "username": "owner_beta",
            "email": "owner@beta.com",
            "password": "BetaPass123!",
            "confirm_password": "BetaPass123!",
            "full_name": "Beta Owner",
            "phone": "9876502002",
            "restaurant_name": "Beta Fried Wings",
        },
    )
    assert reg_b.status_code == 200
    tok_b = reg_b.json()["access_token"]
    tid_b = reg_b.json()["user"]["tenant_id"]
    hdr_b = {"Authorization": f"Bearer {tok_b}"}
    assert tid_a != tid_b

    # 2. Account verification token flow works
    with TestingSession() as db:
        u_a = db.query(User).filter(User.email == "owner@alpha.com").first()
        u_a.is_verified = False
        db.commit()
        verify_tok = create_access_token(
            data={"sub": str(u_a.id), "scope": "verify_email"},
            token_type="verify_email",
        )
    v_res = client.post("/api/auth/verify-account", json={"token": verify_tok})
    assert v_res.status_code == 200
    assert v_res.json()["is_verified"] is True
    assert client.get("/api/auth/me", headers=hdr_a).json()["is_verified"] is True

    # 3. Both owners configure restaurant settings, tax, parcel default, UPI, and printers
    assert client.put(
        "/settings/api",
        json={"name": "Alpha Crispy Chicken", "tax_percent": 5.0, "parcel_charge_default": 15.0},
        headers=hdr_a,
    ).status_code == 200
    assert client.post("/settings/api/upi-id", json={"upi_id": "alpha@upi"}, headers=hdr_a).status_code == 200
    assert client.post("/devices/api/config", json={"paper_width": "80mm", "default_printer": "local_server"}, headers=hdr_a).status_code == 200

    assert client.put(
        "/settings/api",
        json={"name": "Beta Fried Wings", "tax_percent": 12.0, "parcel_charge_default": 20.0},
        headers=hdr_b,
    ).status_code == 200
    assert client.post("/settings/api/upi-id", json={"upi_id": "beta@upi"}, headers=hdr_b).status_code == 200
    assert client.post("/devices/api/config", json={"paper_width": "58mm", "default_printer": "bluetooth"}, headers=hdr_b).status_code == 200

    # Device & UPI configs stay completely isolated
    assert client.get("/settings/api/upi-info", headers=hdr_a).json()["upi_id"] == "alpha@upi"
    assert client.get("/settings/api/upi-info", headers=hdr_b).json()["upi_id"] == "beta@upi"
    assert client.get("/devices/api/config", headers=hdr_a).json()["paper_width"] == "80mm"
    assert client.get("/devices/api/config", headers=hdr_b).json()["paper_width"] == "58mm"

    # 4. Both restaurants can use identical category names, SKUs, table numbers, and inventory names!
    cat_a = client.post("/categories/api", json={"name": "Burgers"}, headers=hdr_a).json()
    cat_b = client.post("/categories/api", json={"name": "Burgers"}, headers=hdr_b).json()
    assert cat_a["id"] != cat_b["id"]

    item_a = client.post("/menu/api", json={"name": "Zinger", "sku": "BGR-01", "price": 150.0, "category_id": cat_a["id"]}, headers=hdr_a).json()
    item_b = client.post("/menu/api", json={"name": "Zinger", "sku": "BGR-01", "price": 200.0, "category_id": cat_b["id"]}, headers=hdr_b).json()
    assert item_a["id"] != item_b["id"]

    tbl_a = client.post("/tables/api", json={"table_number": "T-01", "capacity": 4}, headers=hdr_a).json()
    tbl_b = client.post("/tables/api", json={"table_number": "T-01", "capacity": 6}, headers=hdr_b).json()
    assert tbl_a["id"] != tbl_b["id"]

    inv_a = client.post("/inventory/api/items", json={"name": "Chicken", "unit": "kg", "quantity": 25.0, "menu_item_id": item_a["id"]}, headers=hdr_a).json()
    inv_b = client.post("/inventory/api/items", json={"name": "Chicken", "unit": "kg", "quantity": 40.0, "menu_item_id": item_b["id"]}, headers=hdr_b).json()
    assert inv_a["id"] != inv_b["id"]

    # 5. Each owner provisions their own cashier staff account
    staff_a = client.post(
        "/api/staff",
        json={"username": "cashier_a", "email": "cashier@alpha.com", "password": "StaffPass123!", "role": "cashier"},
        headers=hdr_a,
    )
    assert staff_a.status_code == 200
    assert staff_a.json()["tenant_id"] == tid_a

    cashier_a_login = client.post("/api/auth/login", json={"email": "cashier@alpha.com", "password": "StaffPass123!"})
    assert cashier_a_login.status_code == 200
    hdr_cashier_a = {"Authorization": f"Bearer {cashier_a_login.json()['access_token']}"}

    # 6. Restaurant A cashier checks out; Restaurant B owner checks out (both get BILL-0001 independently!)
    chk_a = client.post(
        "/bills/api/checkout",
        json={
            "order": {
                "order_type": "dine-in",
                "table_id": tbl_a["id"],
                "customer_name": "Customer Alpha",
                "customer_phone": "9000000001",
                "items": [{"menu_item_id": item_a["id"], "quantity": 2}],
            },
            "parcel_charge": 0.0,
            "payment_method": "cash",
        },
        headers=hdr_cashier_a,
    )
    assert chk_a.status_code == 200
    bill_a = chk_a.json()
    assert bill_a["bill_number"] == "BILL-0001"
    assert bill_a["total"] == 315.0  # 300 + 5% (15)

    chk_b = client.post(
        "/bills/api/checkout",
        json={
            "order": {
                "order_type": "takeaway",
                "customer_name": "Customer Beta",
                "customer_phone": "9000000001",  # Same phone as Alpha's customer, allowed across tenants
                "items": [{"menu_item_id": item_b["id"], "quantity": 1}],
            },
            "parcel_charge": 20.0,
            "payment_method": "upi",
        },
        headers=hdr_b,
    )
    assert chk_b.status_code == 200
    bill_b = chk_b.json()
    assert bill_b["bill_number"] == "BILL-0001"
    assert bill_b["total"] == 244.0  # 200 + 12% (24) + 20 parcel

    # 7. STRICT CROSS-TENANT ISOLATION CHECKS
    # Owner A cannot read/modify/delete Owner B's resources
    assert client.get(f"/menu/api/{item_b['id']}", headers=hdr_a).status_code == 404
    assert client.put(f"/menu/api/{item_b['id']}", json={"name": "Hijack", "price": 1.0}, headers=hdr_a).status_code == 404
    assert client.delete(f"/menu/api/{item_b['id']}", headers=hdr_a).status_code == 404
    assert client.get(f"/categories/api/{cat_b['id']}", headers=hdr_a).status_code == 404
    assert client.delete(f"/tables/api/{tbl_b['id']}", headers=hdr_a).status_code == 404
    assert client.delete(f"/inventory/api/items/{inv_b['id']}", headers=hdr_a).status_code == 404
    assert client.get(f"/orders/api/{bill_b['order_id']}", headers=hdr_a).status_code == 404
    assert client.get(f"/orders/api/{bill_b['order_id']}/kot", headers=hdr_a).status_code == 404
    assert client.get(f"/orders/kot-html/{bill_b['order_id']}", headers=hdr_a).status_code == 404
    assert client.get(f"/bills/api/{bill_b['bill_id']}", headers=hdr_a).status_code == 404
    assert client.get(f"/bills/receipt-html/{bill_b['bill_id']}", headers=hdr_a).status_code == 404
    assert client.get(f"/bills/receipt/{bill_b['bill_id']}", headers=hdr_a).status_code == 404
    assert client.delete(f"/bills/api/{bill_b['bill_id']}", headers=hdr_a).status_code == 404

    # Cross-tenant order creation using Tenant B's menu item or table must fail
    cross_order = client.post(
        "/bills/api/checkout",
        json={
            "order": {"order_type": "takeaway", "items": [{"menu_item_id": item_b["id"], "quantity": 1}]},
            "payment_method": "cash",
        },
        headers=hdr_a,
    )
    assert cross_order.status_code == 400

    # List endpoints, reports, dashboard, staff, and audit logs only show own tenant data
    assert len(client.get("/bills/api", headers=hdr_a).json()) == 1
    assert len(client.get("/bills/api", headers=hdr_b).json()) == 1
    assert client.get("/reports/api/summary", headers=hdr_a).json()["total_revenue"] == 315.0
    assert client.get("/reports/api/summary", headers=hdr_b).json()["total_revenue"] == 244.0
    assert len(client.get("/api/staff", headers=hdr_a).json()) == 2  # owner_alpha + cashier_a
    assert len(client.get("/api/staff", headers=hdr_b).json()) == 1  # owner_beta only

    # Owner A clearing all orders MUST NOT affect Owner B's orders/bills
    clr_a = client.delete("/orders/api/clear-all", headers=hdr_a)
    assert clr_a.status_code == 200
    assert len(client.get("/bills/api", headers=hdr_a).json()) == 0
    assert len(client.get("/bills/api", headers=hdr_b).json()) == 1


def test_websocket_tenant_room_isolation():
    unauth_client = TestClient(app)
    client_a = TestClient(app)
    client_b = TestClient(app)
    reg_a = client_a.post(
        "/api/auth/register",
        json={"username": "ws_a", "email": "wsa@test.com", "password": "Password123!", "confirm_password": "Password123!", "full_name": "WS Alpha", "phone": "9876503001", "restaurant_name": "WS Alpha"},
    )
    reg_b = client_b.post(
        "/api/auth/register",
        json={"username": "ws_b", "email": "wsb@test.com", "password": "Password123!", "confirm_password": "Password123!", "full_name": "WS Beta", "phone": "9876503002", "restaurant_name": "WS Beta"},
    )
    tok_a = reg_a.json()["access_token"]
    tok_b = reg_b.json()["access_token"]

    # Unauthenticated WS rejected (fresh client without auth cookies)
    with pytest.raises(Exception):
        with unauth_client.websocket_connect("/ws"):
            pass

    # Restaurant A's WebSocket messages stay within Restaurant A
    client_a2 = TestClient(app)
    with (
        client_a.websocket_connect(f"/ws?token={tok_a}") as ws_a,
        client_a2.websocket_connect(f"/ws?token={tok_a}") as ws_a2,
        client_b.websocket_connect(f"/ws?token={tok_b}") as ws_b,
    ):
        ws_a.send_text("hello-alpha")
        assert "hello-alpha" in ws_a.receive_text()
        assert "hello-alpha" in ws_a2.receive_text()
        ws_b.send_text("hello-beta")
        msg_b = ws_b.receive_text()
        assert "hello-beta" in msg_b
        assert "hello-alpha" not in msg_b


def test_all_html_pages_render_for_clean_tenant():
    client = TestClient(app)
    for pub_route in ("/", "/landing", "/login", "/register", "/forgot-password", "/reset-password"):
        r = client.get(pub_route)
        assert r.status_code == 200, f"{pub_route} returned {r.status_code}"

    reg = client.post(
        "/api/auth/register",
        json={
            "username": "ui_owner",
            "email": "ui_owner@test.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "full_name": "UI Owner",
            "phone": "9876504001",
            "restaurant_name": "Clean Kitchen",
        },
    )
    assert reg.status_code == 200

    protected_pages = (
        "/dashboard",
        "/orders/pos",
        "/orders",
        "/menu",
        "/categories",
        "/tables",
        "/inventory",
        "/bills",
        "/payments",
        "/customers",
        "/reports",
        "/settings",
        "/devices/",
    )
    for page in protected_pages:
        resp = client.get(page)
        assert resp.status_code == 200, f"{page} failed with {resp.status_code}"
        assert "text/html" in resp.headers.get("content-type", "")
