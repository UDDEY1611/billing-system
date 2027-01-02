from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config.database import Base, get_db
from main import app
from models.bill import Bill
from models.category import Category
from models.customer import Customer
from models.inventory import Expense, InventoryItem
from models.menu_item import MenuItem
from models.order import Order
from models.order_item import OrderItem
from models.payment import Payment
from models.restaurant import Restaurant, RestaurantMembership
from models.user import User
from utils.rate_limit import rate_limiter
from utils.security import create_access_token, hash_password


engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def test_env():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = override_db
    rate_limiter.clear()

    db = TestingSession()
    rest_a = Restaurant(id=1, tenant_id="tenant-a", name="Crisp Chicken A", status="active", setup_completed=True)
    rest_b = Restaurant(id=2, tenant_id="tenant-b", name="Crisp Chicken B", status="active", setup_completed=True)
    db.add_all([rest_a, rest_b])
    db.flush()

    roles_a = ["admin", "owner", "manager", "cashier", "staff", "kitchen"]
    users = {}
    for idx, role in enumerate(roles_a, start=1):
        u = User(
            id=idx,
            tenant_id="tenant-a",
            restaurant_id=1,
            username=f"user_{role}",
            hashed_password=hash_password("TestPass123!"),
            full_name=f"{role.title()} User",
            email=f"{role}@tenanta.test",
            role=role,
            is_active=True,
            is_verified=True,
        )
        db.add(u)
        db.flush()
        db.add(
            RestaurantMembership(
                user_id=u.id,
                restaurant_id=1,
                tenant_id="tenant-a",
                role=role,
                is_active=True,
            )
        )
        users[role] = u

    # Tenant B admin for isolation test
    user_b = User(
        id=99,
        tenant_id="tenant-b",
        restaurant_id=2,
        username="admin_b",
        hashed_password=hash_password("TestPass123!"),
        full_name="Tenant B Admin",
        email="admin@tenantb.test",
        role="admin",
        is_active=True,
        is_verified=True,
    )
    db.add(user_b)
    db.flush()
    db.add(
        RestaurantMembership(
            user_id=user_b.id,
            restaurant_id=2,
            tenant_id="tenant-b",
            role="admin",
            is_active=True,
        )
    )
    users["admin_b"] = user_b

    # Seed Tenant A business data
    cat = Category(id=1, tenant_id="tenant-a", restaurant_id=1, name="Fried Chicken")
    db.add(cat)
    db.flush()

    item1 = MenuItem(
        id=1,
        tenant_id="tenant-a",
        restaurant_id=1,
        name="Crispy Wings",
        price=Decimal("250.00"),
        cost_price=Decimal("100.00"),
        category_id=1,
        is_available=True,
        is_veg=False,
    )
    item2 = MenuItem(
        id=2,
        tenant_id="tenant-a",
        restaurant_id=1,
        name="Spicy Tenders",
        price=Decimal("180.00"),
        cost_price=Decimal("70.00"),
        category_id=1,
        is_available=True,
        is_veg=False,
    )
    db.add_all([item1, item2])

    cust1 = Customer(
        id=1,
        tenant_id="tenant-a",
        restaurant_id=1,
        name="Alice Sharma",
        phone="9876543210",
        loyalty_points=40,
        total_spent=Decimal("500.00"),
    )
    cust2 = Customer(
        id=2,
        tenant_id="tenant-b",
        restaurant_id=2,
        name="Secret Tenant B Customer",
        phone="9999999999",
    )
    db.add_all([cust1, cust2])

    now = datetime.utcnow()
    yesterday = now - timedelta(days=1)

    ord_today = Order(
        id=1,
        tenant_id="tenant-a",
        restaurant_id=1,
        order_number="ORD-101",
        customer_id=1,
        total_amount=Decimal("500.00"),
        status="completed",
        is_paid=True,
        created_at=now,
    )
    ord_yest = Order(
        id=2,
        tenant_id="tenant-a",
        restaurant_id=1,
        order_number="ORD-100",
        customer_id=1,
        total_amount=Decimal("360.00"),
        status="completed",
        is_paid=True,
        created_at=yesterday,
    )
    ord_unpaid = Order(
        id=3,
        tenant_id="tenant-a",
        restaurant_id=1,
        order_number="ORD-102",
        total_amount=Decimal("200.00"),
        status="pending",
        is_paid=False,
        created_at=now,
    )
    ord_b = Order(
        id=4,
        tenant_id="tenant-b",
        restaurant_id=2,
        order_number="ORD-B1",
        total_amount=Decimal("9999.00"),
        status="completed",
        is_paid=True,
        created_at=now,
    )
    db.add_all([ord_today, ord_yest, ord_unpaid, ord_b])
    db.flush()

    db.add_all([
        OrderItem(tenant_id="tenant-a", order_id=1, menu_item_id=1, item_name="Crispy Wings", quantity=2, unit_price=Decimal("250.00"), subtotal=Decimal("500.00")),
        OrderItem(tenant_id="tenant-a", order_id=2, menu_item_id=2, item_name="Spicy Tenders", quantity=2, unit_price=Decimal("180.00"), subtotal=Decimal("360.00")),
    ])

    bill_today = Bill(
        id=1,
        tenant_id="tenant-a",
        restaurant_id=1,
        bill_number="BILL-A-101",
        order_id=1,
        subtotal=Decimal("475.00"),
        tax=Decimal("25.00"),
        discount=Decimal("0.00"),
        total=Decimal("500.00"),
        payment_method="upi",
        payment_status="paid",
        customer_name="Alice Sharma",
        status="active",
        created_at=now,
    )
    bill_yest = Bill(
        id=2,
        tenant_id="tenant-a",
        restaurant_id=1,
        bill_number="BILL-A-100",
        order_id=2,
        subtotal=Decimal("340.00"),
        tax=Decimal("20.00"),
        discount=Decimal("0.00"),
        total=Decimal("360.00"),
        payment_method="cash",
        payment_status="paid",
        customer_name="Alice Sharma",
        status="active",
        created_at=yesterday,
    )
    bill_unpaid = Bill(
        id=3,
        tenant_id="tenant-a",
        restaurant_id=1,
        bill_number="BILL-A-102",
        order_id=3,
        subtotal=Decimal("200.00"),
        tax=Decimal("0.00"),
        discount=Decimal("0.00"),
        total=Decimal("200.00"),
        payment_method="cash",
        payment_status="unpaid",
        customer_name="Walk-in",
        status="active",
        created_at=now,
    )
    bill_b = Bill(
        id=4,
        tenant_id="tenant-b",
        restaurant_id=2,
        bill_number="BILL-B-999",
        order_id=4,
        subtotal=Decimal("9999.00"),
        tax=Decimal("0.00"),
        discount=Decimal("0.00"),
        total=Decimal("9999.00"),
        payment_method="cash",
        payment_status="paid",
        status="active",
        created_at=now,
    )
    db.add_all([bill_today, bill_yest, bill_unpaid, bill_b])

    db.add_all([
        Payment(tenant_id="tenant-a", restaurant_id=1, order_id=1, method="upi", amount=Decimal("500.00"), status="success", created_at=now),
        Payment(tenant_id="tenant-a", restaurant_id=1, order_id=2, method="cash", amount=Decimal("360.00"), status="success", created_at=yesterday),
    ])

    db.add_all([
        InventoryItem(tenant_id="tenant-a", restaurant_id=1, name="Chicken Wings Raw", unit="kg", quantity=Decimal("2.000"), reorder_level=Decimal("5.000")),
        InventoryItem(tenant_id="tenant-b", restaurant_id=2, name="Secret Tenant B Stock", unit="kg", quantity=Decimal("0.000"), reorder_level=Decimal("10.000")),
        Expense(tenant_id="tenant-a", restaurant_id=1, category="Utilities", amount=Decimal("100.00"), status="posted", expense_date=now),
    ])

    db.commit()
    client = TestClient(app)
    try:
        yield client, users, db
    finally:
        db.close()
        app.dependency_overrides.clear()


def _auth_headers(user: User) -> dict:
    token = create_access_token(
        {
            "sub": str(user.id),
            "uid": user.id,
            "tid": user.tenant_id,
            "restaurant_id": user.restaurant_id,
            "role": user.role,
            "tv": user.token_version,
        }
    )
    return {"Authorization": f"Bearer {token}"}


def test_rbac_blocks_non_admin_roles_on_all_chatbot_endpoints(test_env):
    client, users, _ = test_env

    # Unauthenticated must be rejected (401)
    assert client.post("/api/admin-assistant/chat", json={"message": "Today's sales"}).status_code == 401
    assert client.get("/api/admin-assistant/history").status_code == 401
    assert client.delete("/api/admin-assistant/history").status_code == 401
    assert client.get("/api/admin-assistant/suggestions").status_code == 401

    # Non-admin roles must be strictly blocked (403)
    for blocked_role in ("staff", "manager", "cashier", "kitchen"):
        headers = _auth_headers(users[blocked_role])
        assert client.post("/api/admin-assistant/chat", json={"message": "Today's sales"}, headers=headers).status_code == 403
        assert client.get("/api/admin-assistant/history", headers=headers).status_code == 403
        assert client.delete("/api/admin-assistant/history", headers=headers).status_code == 403
        assert client.get("/api/admin-assistant/suggestions", headers=headers).status_code == 403

    # Admin and Owner must be allowed (200)
    for allowed_role in ("admin", "owner"):
        headers = _auth_headers(users[allowed_role])
        assert client.get("/api/admin-assistant/suggestions", headers=headers).status_code == 200
        resp = client.post("/api/admin-assistant/chat", json={"message": "What are today's total sales?"}, headers=headers)
        assert resp.status_code == 200


def test_chatbot_widget_visible_on_public_and_all_authenticated_pages(test_env):
    client, users, _ = test_env

    # Public / visitor pages must include the floating chatbot widget
    for path in ("/landing", "/login", "/register"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "admin-chatbot-root" in resp.text
        assert "admin-chatbot.js" in resp.text

    # All authenticated roles (admin, owner, staff, manager, cashier, kitchen) must see the floating icon
    for role in ("admin", "owner", "staff", "manager", "cashier", "kitchen"):
        resp = client.get("/dashboard", headers=_auth_headers(users[role]))
        assert resp.status_code == 200
        assert "admin-chatbot-root" in resp.text
        assert "admin-chatbot.js" in resp.text


def test_role_based_chatbot_context_and_restrictions_for_visitor_and_all_roles(test_env):
    client, users, _ = test_env

    # 1. Website Visitor (not logged in)
    ctx_v = client.get("/api/chatbot/context")
    assert ctx_v.status_code == 200
    assert ctx_v.json()["access_level"] == "visitor"
    assert ctx_v.json()["is_admin"] is False

    # Visitor gets general website info
    v_ok = client.post("/api/chatbot/chat", json={"message": "What is UH Billing System?"})
    assert v_ok.status_code == 200
    assert "UH Billing System" in v_ok.json()["content"]

    # Visitor must NEVER get private billing numbers
    v_priv = client.post("/api/chatbot/chat", json={"message": "What are today's total sales?"})
    assert v_priv.status_code == 200
    assert "500.00" not in v_priv.json()["content"]
    assert "Admin" in v_priv.json()["content"]

    # 2. Non-admin roles: staff, manager, cashier, kitchen
    for role in ("staff", "manager", "cashier", "kitchen"):
        headers = _auth_headers(users[role])
        ctx = client.get("/api/chatbot/context", headers=headers)
        assert ctx.status_code == 200
        assert ctx.json()["access_level"] == "staff"
        assert ctx.json()["is_admin"] is False

        # Allowed: general POS/KDS help
        ok_resp = client.post("/api/chatbot/chat", json={"message": "How do I create a new bill in POS?"}, headers=headers)
        assert ok_resp.status_code == 200
        assert ok_resp.json()["access_level"] == "staff"

        # Blocked: confidential sales / revenue / invoice data
        priv_resp = client.post("/api/chatbot/chat", json={"message": "What are today's total sales?"}, headers=headers)
        assert priv_resp.status_code == 200
        assert "500.00" not in priv_resp.json()["content"]
        assert "Admin" in priv_resp.json()["content"]

    # 3. Admin & Owner: full AI assistant
    for role in ("admin", "owner"):
        headers = _auth_headers(users[role])
        ctx = client.get("/api/chatbot/context", headers=headers)
        assert ctx.status_code == 200
        assert ctx.json()["access_level"] == "admin"
        assert ctx.json()["is_admin"] is True

        adm_resp = client.post("/api/chatbot/chat", json={"message": "What are today's total sales?"}, headers=headers)
        assert adm_resp.status_code == 200
        assert adm_resp.json()["access_level"] == "admin"
        assert "500.00" in adm_resp.json()["content"]


def test_logout_and_user_switch_resets_chatbot_permissions(test_env):
    client, users, _ = test_env

    # Admin logs in via cookie
    admin_token = _auth_headers(users["admin"])["Authorization"].split(" ", 1)[1]
    client.cookies.set("access_token", admin_token)
    assert client.get("/api/chatbot/context").json()["is_admin"] is True

    # Logout clears cookie/session -> context immediately reverts to visitor
    logout_resp = client.get("/logout", follow_redirects=False)
    assert logout_resp.status_code in (200, 302, 307)
    client.cookies.clear()
    assert client.get("/api/chatbot/context").json()["access_level"] == "visitor"
    assert client.get("/api/admin-assistant/history").status_code == 401

    # Another user (cashier) logs in -> permissions reload as non-admin
    cashier_token = _auth_headers(users["cashier"])["Authorization"].split(" ", 1)[1]
    client.cookies.set("access_token", cashier_token)
    ctx_cashier = client.get("/api/chatbot/context").json()
    assert ctx_cashier["is_admin"] is False
    assert ctx_cashier["role"] == "cashier"
    assert client.get("/api/admin-assistant/history").status_code == 403
    client.cookies.clear()


def test_all_admin_chatbot_queries_and_privacy(test_env):
    client, users, _ = test_env
    headers = _auth_headers(users["admin"])

    queries_and_checks = [
        ("What are today's total sales?", lambda d: "500.00" in d["content"] and d["period"]),
        ("What are this week's sales?", lambda d: d["intent"] == "sales_week" and d["period"]),
        ("What are this month's sales?", lambda d: d["intent"] == "sales_month" and d["period"]),
        ("Compare today's sales with yesterday's sales.", lambda d: "500.00" in d["content"] and "360.00" in d["content"] and d["chart"] is not None),
        ("What is the total revenue?", lambda d: "860.00" in d["content"] and "9,999" not in d["content"]),
        ("What is the net revenue?", lambda d: d["intent"] == "net_revenue" and "100.00" in d["content"]),
        ("Show monthly revenue reports.", lambda d: d["intent"] == "monthly_revenue" and d["chart"] is not None and d["table"] is not None),
        ("Which product sells the most?", lambda d: "Crispy Wings" in d["content"]),
        ("Which products have low stock?", lambda d: "Chicken Wings Raw" in str(d["table"]) and "Secret Tenant B Stock" not in str(d)),
        ("Show available products.", lambda d: "Crispy Wings" in str(d["table"]) and "Spicy Tenders" in str(d["table"])),
        ("How many total customers do we have?", lambda d: "1" in d["content"]),
        ("Show recent customer registrations.", lambda d: "Alice Sharma" in str(d["table"]) and "9876543210" not in str(d) and "******3210" in str(d["table"])),
        ("Show pending payments.", lambda d: "BILL-A-102" in d["content"] or "BILL-A-102" in str(d["table"])),
        ("Show completed payments.", lambda d: "860.00" in d["content"]),
        ("Show payment summaries.", lambda d: d["chart"] is not None and "UPI" in str(d["table"])),
        ("Search invoice BILL-A-101", lambda d: "BILL-A-101" in str(d["table"]) and "BILL-B-999" not in str(d["table"])),
        ("Show recent invoices.", lambda d: "BILL-A-101" in str(d["table"])),
        ("Find unpaid invoices.", lambda d: "BILL-A-102" in str(d["table"])),
        ("Compare monthly sales.", lambda d: d["intent"] == "compare_monthly_sales" and d["chart"] is not None),
        ("Provide useful business insights.", lambda d: d["intent"] == "business_insights" and d["table"] is not None),
    ]

    for prompt, check in queries_and_checks:
        resp = client.post("/api/admin-assistant/chat", json={"message": prompt}, headers=headers)
        assert resp.status_code == 200, f"Failed for prompt: {prompt}"
        data = resp.json()
        assert check(data), f"Check failed for prompt '{prompt}': {data}"


def test_chat_history_persistence_and_clear(test_env):
    client, users, _ = test_env
    headers = _auth_headers(users["admin"])

    client.post("/api/admin-assistant/chat", json={"message": "What are today's total sales?"}, headers=headers)
    hist = client.get("/api/admin-assistant/history", headers=headers)
    assert hist.status_code == 200
    msgs = hist.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"

    cleared = client.delete("/api/admin-assistant/history", headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["deleted"] == 2

    hist_after = client.get("/api/admin-assistant/history", headers=headers)
    assert hist_after.status_code == 200
    assert hist_after.json()["messages"] == []
