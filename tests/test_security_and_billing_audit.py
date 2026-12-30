import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config.database import Base, get_db
from main import app
from models.category import Category
from models.menu_item import MenuItem
from models.restaurant import Restaurant, RestaurantMembership
from models.user import User
from utils.rate_limit import rate_limiter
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


@pytest.fixture(autouse=True)
def setup_db():
    rate_limiter.clear()
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_db
    with TestingSession() as db:
        rest = Restaurant(
            tenant_id="default",
            name="Test <script>alert(1)</script> Kitchen",
            tax_percent=5.0,
            phone="9876543210",
            address="123 Main St",
        )
        db.add(rest)
        db.flush()
        cat = Category(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            name="Chicken",
            description="Crispy",
        )
        db.add(cat)
        db.flush()
        m1 = MenuItem(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            name="Crispy Wings <img src=x onerror=alert(1)>",
            price=200.0,
            cost_price=80.0,
            category_id=cat.id,
            is_available=True,
        )
        m2 = MenuItem(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            name="Fries",
            price=100.0,
            cost_price=30.0,
            category_id=cat.id,
            is_available=True,
        )
        admin = User(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            username="admin_user",
            email="admin@test.com",
            hashed_password=get_password_hash("AdminPass123!"),
            role="admin",
            is_active=True,
            token_version=1,
        )
        staff = User(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            username="staff_user",
            email="staff@test.com",
            hashed_password=get_password_hash("StaffPass123!"),
            role="staff",
            is_active=True,
            token_version=1,
        )
        db.add_all([m1, m2, admin, staff])
        db.flush()
        db.add_all(
            [
                RestaurantMembership(
                    user_id=user.id,
                    restaurant_id=rest.id,
                    tenant_id=rest.tenant_id,
                    role=user.role,
                    is_active=True,
                )
                for user in (admin, staff)
            ]
        )
        db.commit()
    yield
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=test_engine)
    rate_limiter.clear()


def _login_headers(client: TestClient, email: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_registration_cannot_escalate_to_admin():
    client = TestClient(app)
    r = client.post(
        "/api/auth/register",
        json={
            "username": "attacker",
            "email": "attacker@evil.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "full_name": "Attacker Owner",
            "phone": "9876507001",
            "restaurant_name": "Attacker Restaurant",
            "role": "admin",
        },
    )
    assert r.status_code == 200
    user = r.json()["user"]
    # Public registration provisions an isolated restaurant owner, never platform admin or access to other tenants
    assert user["role"] == "owner"
    assert user["tenant_id"] != "default"
    attacker_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/menu/api", headers=attacker_headers).json() == []
    assert client.get("/bills/api", headers=attacker_headers).json() == []


def test_forgot_password_does_not_leak_token_or_user_existence():
    client = TestClient(app)
    r1 = client.post("/api/auth/forgot-password", json={"email": "admin@test.com"})
    r2 = client.post("/api/auth/forgot-password", json={"email": "nobody@test.com"})
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json() == r2.json()
    assert "reset_url" not in r1.json()
    assert "token" not in r1.json()


def test_password_reset_token_cannot_authenticate_api_and_is_single_use():
    client = TestClient(app)
    with TestingSession() as db:
        staff = db.query(User).filter(User.email == "staff@test.com").first()
        reset_tok = create_access_token(
            data={"sub": str(staff.id), "scope": "pwd_reset", "tv": staff.token_version},
            token_type="pwd_reset",
        )

    # Reset token must NOT authenticate protected endpoints
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {reset_tok}"})
    assert me.status_code == 401

    # Use reset token once
    r1 = client.post(
        "/api/auth/reset-password",
        json={"token": reset_tok, "password": "NewPassword123!", "confirm_password": "NewPassword123!"},
    )
    assert r1.status_code == 200

    # Reusing same reset token must fail
    r2 = client.post(
        "/api/auth/reset-password",
        json={"token": reset_tok, "password": "OtherPassword123!", "confirm_password": "OtherPassword123!"},
    )
    assert r2.status_code == 400


def test_logout_revokes_token():
    client = TestClient(app)
    headers = _login_headers(client, "staff@test.com", "StaffPass123!")
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    out = client.post("/api/auth/logout", headers=headers)
    assert out.status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_unauthenticated_access_blocked_across_sensitive_apis():
    client = TestClient(app)
    protected_gets = [
        "/orders/api",
        "/orders/api/recent",
        "/orders/api/1",
        "/orders/api/1/kot",
        "/bills/api",
        "/bills/receipt-html/1",
        "/payments/api",
        "/payments/api/by-method",
        "/customers/api",
        "/customers/api/1",
        "/inventory/api/items",
        "/inventory/api/movements",
        "/reports/api/summary",
        "/reports/api/daily-sales",
        "/reports/api/top-items",
        "/reports/api/payment-breakdown",
        "/reports/api/category-sales",
        "/settings/api",
        "/settings/api/upi-info",
        "/menu/api",
        "/categories/api",
        "/tables/api",
        "/api/dashboard/stats",
        "/api/dashboard/sales/today",
    ]
    for path in protected_gets:
        resp = client.get(path, headers={"Accept": "application/json"}, follow_redirects=False)
        assert resp.status_code == 401, f"Expected 401 on {path}, got {resp.status_code}"


def test_staff_cannot_perform_admin_or_destructive_actions():
    client = TestClient(app)
    staff_headers = _login_headers(client, "staff@test.com", "StaffPass123!")

    assert client.delete("/orders/api/clear-all", headers=staff_headers).status_code == 403
    assert client.delete("/orders/api/1", headers=staff_headers).status_code == 403
    assert client.post("/menu/api", json={"name": "Hack", "price": 1.0}, headers=staff_headers).status_code == 403
    assert client.put("/settings/api", json={"name": "Hacked", "tax_percent": 0.0}, headers=staff_headers).status_code == 403
    assert client.post("/devices/api/config", json={"paper_width": "80mm"}, headers=staff_headers).status_code == 403
    assert client.get("/api/auth/audit-logs", headers=staff_headers).status_code == 403


def test_security_headers_and_cors():
    client = TestClient(app)
    r = client.get("/healthz", headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 200
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert "Content-Security-Policy" in r.headers
    assert r.headers.get("access-control-allow-origin") != "*"
    assert r.headers.get("access-control-allow-origin") != "https://evil.example.com"


def test_upload_rejects_fake_png_and_oversized_file():
    client = TestClient(app)
    admin_headers = _login_headers(client, "admin@test.com", "AdminPass123!")

    # HTML disguised as .png
    fake = io.BytesIO(b"<html><script>alert(1)</script></html>")
    r1 = client.post(
        "/menu/api/upload-image",
        files={"file": ("evil.png", fake, "image/png")},
        headers=admin_headers,
    )
    assert r1.status_code == 400

    # Valid minimal PNG header passes
    valid_png = io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01")
    r2 = client.post(
        "/menu/api/upload-image",
        files={"file": ("ok.png", valid_png, "image/png")},
        headers=admin_headers,
    )
    assert r2.status_code == 200
    img_url = r2.json()["image_url"]
    assert img_url.startswith("/menu/api/images/")
    served = client.get(img_url, headers=admin_headers)
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"
    assert served.content.startswith(b"\x89PNG\r\n\x1a\n")

    # Oversized > 2MB rejected
    big_png = io.BytesIO(b"\x89PNG\r\n\x1a\n" + (b"A" * (2 * 1024 * 1024 + 100)))
    r3 = client.post(
        "/menu/api/upload-image",
        files={"file": ("big.png", big_png, "image/png")},
        headers=admin_headers,
    )
    assert r3.status_code == 413


def test_billing_price_tampering_negative_totals_and_idempotency():
    client = TestClient(app)
    admin_headers = _login_headers(client, "admin@test.com", "AdminPass123!")
    staff_headers = _login_headers(client, "staff@test.com", "StaffPass123!")

    # Create a valid active dining table for staff dine-in KOT order (96c212b rule)
    tbl_resp = client.post(
        "/tables/api",
        json={"table_number": "T-AUDIT-1", "capacity": 4},
        headers=admin_headers,
    )
    assert tbl_resp.status_code in (200, 201)
    table_id = tbl_resp.json()["id"]

    items = client.get("/menu/api", headers=staff_headers).json()
    fries = [i for i in items if i["name"] == "Fries"][0]
    xss_item = [i for i in items if "Crispy Wings" in i["name"]][0]

    # Staff cannot see cost_price
    assert fries["cost_price"] is None

    # Order API must ignore client unit_price and reject quantity <= 0
    bad_qty = client.post(
        "/orders/api",
        json={"table_id": table_id, "items": [{"menu_item_id": fries["id"], "quantity": -2}]},
        headers=staff_headers,
    )
    assert bad_qty.status_code == 422

    tampered = client.post(
        "/orders/api",
        json={"table_id": table_id, "items": [{"menu_item_id": fries["id"], "quantity": 2, "unit_price": 0.01}]},
        headers=staff_headers,
    )
    assert tampered.status_code == 200
    assert tampered.json()["total_amount"] == 200.0  # 2 * 100.0, NOT 0.02

    # Checkout rejects discount > total (cashier/manager/owner/admin)
    bad_disc = client.post(
        "/bills/api/checkout",
        json={
            "order": {"order_type": "takeaway", "items": [{"menu_item_id": fries["id"], "quantity": 1}]},
            "discount": 5000.0,
            "parcel_charge": 0.0,
            "payment_method": "cash",
        },
        headers=admin_headers,
    )
    assert bad_disc.status_code == 400

    # Checkout with idempotency key prevents duplicate bills
    payload = {
        "order": {
            "order_type": "takeaway",
            "customer_name": "<script>alert('xss')</script>",
            "items": [{"menu_item_id": xss_item["id"], "quantity": 1}],
        },
        "discount": 0.0,
        "parcel_charge": 10.0,
        "payment_method": "upi",
        "idempotency_key": "idem-key-12345",
    }
    c1 = client.post("/bills/api/checkout", json=payload, headers=admin_headers)
    c2 = client.post("/bills/api/checkout", json=payload, headers=admin_headers)
    assert c1.status_code == 200
    assert c2.status_code == 200
    assert c1.json()["bill_number"] == c2.json()["bill_number"]
    assert c1.json()["total"] == 220.0  # 200 + 10 tax (5%) + 10 parcel = 220

    # Receipt HTML & KOT HTML escape XSS payloads
    bill_id = c1.json()["bill_id"]
    order_id = c1.json()["order_id"]
    rec_html = client.get(f"/bills/receipt-html/{bill_id}", headers=admin_headers)
    assert rec_html.status_code == 200
    assert "<script>alert(1)</script>" not in rec_html.text
    assert "<img src=x onerror=alert(1)>" not in rec_html.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rec_html.text

    kot_html = client.get(f"/orders/kot-html/{order_id}", headers=admin_headers)
    assert kot_html.status_code == 200
    assert "<img src=x onerror=alert(1)>" not in kot_html.text

    # Dashboard sales endpoint works for today & all
    sales_today = client.get("/api/dashboard/sales/today", headers=admin_headers)
    assert sales_today.status_code == 200
    assert len(sales_today.json()) == 1
    assert sales_today.json()[0]["bill_number"] == c1.json()["bill_number"]

    # Reports summary matches saved bill
    summary = client.get("/reports/api/summary", headers=staff_headers).json()
    assert summary["total_bills"] == 1
    assert summary["total_orders"] == 1
    assert summary["total_items"] == 1
    assert summary["total_revenue"] == 220.0
    assert summary["avg_order"] == 220.0


def test_login_rate_limiting():
    client = TestClient(app)
    for _ in range(10):
        r = client.post("/api/auth/login", json={"email": "staff@test.com", "password": "wrong"})
        assert r.status_code == 401
    blocked = client.post("/api/auth/login", json={"email": "staff@test.com", "password": "wrong"})
    assert blocked.status_code == 429
