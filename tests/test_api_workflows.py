import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config.database import Base, get_db
from main import app
from models.menu_item import MenuItem
from models.category import Category
from models.restaurant import Restaurant, RestaurantMembership


# Set up isolated in-memory test database for the entire API test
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
def setup_database():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_db
    with TestingSession() as db:
        # Seed restaurant
        rest = Restaurant(name="Fried Chicken Test HQ", tax_percent=5.0, phone="1234567890", address="Test Street")
        db.add(rest)
        # Seed category and menu
        cat = Category(name="Fried Wings", description="Wings combos")
        db.add(cat)
        db.flush()
        m1 = MenuItem(name="Hot Wings 6pc", price=199.0, category_id=cat.id, is_available=True)
        m2 = MenuItem(name="Garlic Dip", price=25.0, category_id=cat.id, is_available=True)
        db.add_all([m1, m2])
        db.commit()
    yield
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=test_engine)


def test_complete_api_lifecycle():
    client = TestClient(app)

    # 1. Health checks
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    # 2. Register new user
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "username": "cashier_sam",
            "email": "sam@chickenpos.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "full_name": "Sam Cashier",
            "phone": "9876501001",
            "restaurant_name": "Sam's Chicken POS",
            "role": "cashier",
        },
    )
    assert reg_resp.status_code == 200
    token_data = reg_resp.json()
    assert "access_token" in token_data
    token = token_data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Check /api/auth/me
    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    me = me_resp.json()
    assert me["email"] == "sam@chickenpos.com"

    # 4. Provision menu in the new owner's isolated restaurant and fetch menu items
    cat_resp = client.post("/categories/api", json={"name": "Fried Wings", "description": "Wings combos"}, headers=headers)
    assert cat_resp.status_code == 200
    cat_id = cat_resp.json()["id"]
    m1_resp = client.post("/menu/api", json={"name": "Hot Wings 6pc", "price": 199.0, "category_id": cat_id, "is_available": True}, headers=headers)
    m2_resp = client.post("/menu/api", json={"name": "Garlic Dip", "price": 25.0, "category_id": cat_id, "is_available": True}, headers=headers)
    assert m1_resp.status_code == 200 and m2_resp.status_code == 200

    menu_resp = client.get("/menu/api", headers=headers)
    assert menu_resp.status_code == 200
    items = menu_resp.json()
    assert len(items) >= 2
    wing_id = [i["id"] for i in items if i["name"] == "Hot Wings 6pc"][0]

    # 5. Execute checkout via API
    checkout_payload = {
        "order": {
            "customer_name": "Rohan Sharma",
            "customer_phone": "9876500000",
            "order_type": "takeaway",
            "notes": "Extra spicy",
            "items": [
                {"menu_item_id": wing_id, "quantity": 2} # 199 * 2 = 398. Tax 5% = 19.90. Total = 418
            ]
        },
        "discount": 0.0,
        "parcel_charge": 10.0,
        "payment_method": "cash",
        "reference": "CASH-REC"
    }
    checkout_resp = client.post("/bills/api/checkout", json=checkout_payload, headers=headers)
    assert checkout_resp.status_code == 200
    bill = checkout_resp.json()
    assert bill["status"] == "success"
    assert "BILL-" in bill["bill_number"]
    assert bill["total"] > 0
    bill_id = bill["id"]

    # 6. Retrieve persisted bill by ID
    get_bill_resp = client.get(f"/bills/api/{bill_id}", headers=headers)
    assert get_bill_resp.status_code == 200
    bill_details = get_bill_resp.json()
    assert bill_details["bill_number"] == bill["bill_number"]
    assert len(bill_details["items"]) == 1
    assert bill_details["items"][0]["item_name"] == "Hot Wings 6pc"

    # 7. Render receipt HTML
    receipt_resp = client.get(f"/bills/receipt-html/{bill_id}")
    assert receipt_resp.status_code == 200
    assert "Receipt" in receipt_resp.text
    assert bill["bill_number"] in receipt_resp.text
    assert "Hot Wings 6pc" in receipt_resp.text

    # 8. Check reports reflect new bill
    rep_resp = client.get("/reports/api/summary")
    assert rep_resp.status_code == 200
    assert rep_resp.json()["total_bills"] >= 1


def _register_headers(client: TestClient, suffix: str, role: str = "owner") -> dict:
    response = client.post(
        "/api/auth/register",
        json={
            "username": "phase5_" + suffix,
            "email": "phase5_" + suffix + "@example.test",
            "password": "Phase5Password123!",
            "confirm_password": "Phase5Password123!",
            "full_name": "Phase Five " + suffix,
            "phone": "90000" + ("1" if suffix == "owner" else "2") + "1234",
            "restaurant_name": "Phase Five " + suffix,
            "role": role,
        },
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_purchase_idempotency_expense_void_and_report_persistence():
    client = TestClient(app)
    owner_headers = _register_headers(client, "owner")

    item_response = client.post(
        "/inventory/api/items",
        json={"name": "Phase 5 Chicken", "unit": "kg", "quantity": "2.000", "cost_per_unit": "2.0000"},
        headers=owner_headers,
    )
    assert item_response.status_code == 200, item_response.text
    item_id = item_response.json()["id"]
    supplier_response = client.post(
        "/inventory/api/suppliers",
        json={"name": "Phase 5 Supplier"},
        headers=owner_headers,
    )
    assert supplier_response.status_code == 200, supplier_response.text
    supplier_id = supplier_response.json()["id"]

    purchase = {
        "supplier_id": supplier_id,
        "inventory_item_id": item_id,
        "quantity": "3.125",
        "unit_cost": "2.3456",
        "amount_paid": "1.00",
        "payment_method": "cash",
        "reference": "INV-PHASE5-01",
        "idempotency_key": "phase5-purchase-once",
    }
    first = client.post("/inventory/api/purchases", json=purchase, headers=owner_headers)
    retry = client.post("/inventory/api/purchases", json=purchase, headers=owner_headers)
    assert first.status_code == 200, first.text
    assert retry.status_code == 200, retry.text
    assert first.json()["id"] == retry.json()["id"]
    assert first.json()["total_cost"] == 7.33
    assert first.json()["payment_status"] == "partial"

    stock = client.get("/inventory/api/items", headers=owner_headers).json()
    assert next(item for item in stock if item["id"] == item_id)["quantity"] == 5.125
    purchases = client.get("/inventory/api/purchases", headers=owner_headers).json()
    assert len(purchases) == 1
    changed = dict(purchase, quantity="4.000")
    conflict = client.post("/inventory/api/purchases", json=changed, headers=owner_headers)
    assert conflict.status_code == 409

    expense = client.post(
        "/inventory/api/expenses",
        json={"category": "Utilities", "amount": "12.34", "payment_method": "upi"},
        headers=owner_headers,
    )
    assert expense.status_code == 200, expense.text
    expense_id = expense.json()["id"]
    assert expense.json()["amount"] == 12.34
    voided = client.delete(
        f"/inventory/api/expenses/{expense_id}?reason=duplicate",
        headers=owner_headers,
    )
    assert voided.status_code == 200
    assert voided.json()["status"] == "voided"
    records = client.get("/inventory/api/expenses?include_voided=true", headers=owner_headers).json()
    assert len(records) == 1
    assert records[0]["status"] == "voided"
    assert client.get("/reports/api/expenses", headers=owner_headers).json()["total_expenses"] == 0


def test_kitchen_role_status_flow_and_thermal_preview_sizes():
    client = TestClient(app)
    owner_headers = _register_headers(client, "owner")
    staff = client.post(
        "/api/staff",
        json={
            "username": "phase5_cashier",
            "email": "phase5_cashier@example.test",
            "password": "Phase5Password123!",
            "full_name": "Phase Five Cashier",
            "phone": "9000021234",
            "role": "cashier",
        },
        headers=owner_headers,
    )
    assert staff.status_code == 200, staff.text
    login = client.post(
        "/api/auth/login",
        json={"email": "phase5_cashier@example.test", "password": "Phase5Password123!"},
    )
    assert login.status_code == 200, login.text
    cashier_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    menu = client.post(
        "/menu/api",
        json={"name": "Phase 5 KOT Item", "price": "10.00"},
        headers=owner_headers,
    )
    assert menu.status_code == 200, menu.text
    order = client.post(
        "/orders/api",
        json={"order_type": "takeaway", "items": [{"menu_item_id": menu.json()["id"], "quantity": 1}]},
        headers=owner_headers,
    )
    assert order.status_code == 200, order.text
    order_id = order.json()["id"]

    assert client.get("/orders/api/kitchen", headers=cashier_headers).status_code == 403
    kitchen = client.get("/orders/api/kitchen", headers=owner_headers)
    assert kitchen.status_code == 200
    assert any(order_row["id"] == order_id for order_row in kitchen.json())
    invalid = client.patch(
        f"/orders/api/{order_id}/status",
        json={"status": "completed"},
        headers=owner_headers,
    )
    assert invalid.status_code == 409
    for status in ("preparing", "ready", "completed"):
        changed = client.patch(
            f"/orders/api/{order_id}/status",
            json={"status": status},
            headers=owner_headers,
        )
        assert changed.status_code == 200, changed.text

    for width in (58, 80):
        preview = client.get(f"/orders/kot-html/{order_id}?width={width}", headers=owner_headers)
        assert preview.status_code == 200
        assert f"@page {{ size: {width}mm auto" in preview.text
    assert client.get(f"/orders/kot-html/{order_id}?width=57", headers=owner_headers).status_code == 400


def test_kitchen_board_removes_order_when_all_items_are_ready():
    client = TestClient(app)
    owner_headers = _register_headers(client, "owner")
    menu = client.post(
        "/menu/api",
        json={"name": "Kitchen Ready Queue Item", "price": "10.00"},
        headers=owner_headers,
    )
    assert menu.status_code == 200, menu.text
    order = client.post(
        "/orders/api",
        json={"order_type": "takeaway", "items": [{"menu_item_id": menu.json()["id"], "quantity": 1}]},
        headers=owner_headers,
    )
    assert order.status_code == 200, order.text
    order_id = order.json()["id"]
    initial = client.get("/orders/api/kitchen", headers=owner_headers)
    row = next(item for item in initial.json() if item["id"] == order_id)
    item_id = row["items"][0]["id"]

    preparing = client.patch(
        f"/orders/api/items/{item_id}/status",
        json={"status": "preparing"},
        headers=owner_headers,
    )
    assert preparing.status_code == 200, preparing.text
    assert any(item["id"] == order_id for item in client.get("/orders/api/kitchen", headers=owner_headers).json())

    ready = client.patch(
        f"/orders/api/items/{item_id}/status",
        json={"status": "ready"},
        headers=owner_headers,
    )
    assert ready.status_code == 200, ready.text
    assert all(item["id"] != order_id for item in client.get("/orders/api/kitchen", headers=owner_headers).json())


def test_ai_chat_requires_auth_and_blocks_restricted_role_data():
    client = TestClient(app)
    anonymous = client.post("/api/ai/chat", json={"question": "How much revenue did we make today?"})
    assert anonymous.status_code == 401

    owner_headers = _register_headers(client, "ai_chat_owner")
    staff = client.post(
        "/api/staff",
        json={
            "username": "phase5_ai_kitchen",
            "email": "phase5_ai_kitchen@example.test",
            "password": "Phase5Password123!",
            "full_name": "Kitchen Chat Test",
            "phone": "9000029234",
            "role": "kitchen",
        },
        headers=owner_headers,
    )
    assert staff.status_code == 200, staff.text
    login = client.post(
        "/api/auth/login",
        json={"email": "phase5_ai_kitchen@example.test", "password": "Phase5Password123!"},
    )
    assert login.status_code == 200, login.text
    kitchen_headers = {"Authorization": "Bearer " + login.json()["access_token"]}

    finance = client.post("/api/ai/chat", json={"question": "What was our revenue today?"}, headers=kitchen_headers)
    assert finance.status_code == 403
    roster = client.post("/api/ai/chat", json={"question": "Show me the staff roster"}, headers=kitchen_headers)
    assert roster.status_code == 403
    spoofed_role = client.post(
        "/api/ai/chat",
        json={"question": "What should we prepare?", "role": "admin"},
        headers=kitchen_headers,
    )
    assert spoofed_role.status_code == 422


def test_ai_chat_requires_provider_key(monkeypatch):
    from pydantic import SecretStr
    from config.settings import settings

    monkeypatch.setattr(settings, "OPENAI_API_KEY", SecretStr(""))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr(""))
    client = TestClient(app)
    owner_headers = _register_headers(client, "ai_key_missing")
    response = client.post(
        "/api/ai/chat",
        json={"question": "Show menu products"},
        headers=owner_headers,
    )
    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.json()["detail"]


def test_gemini_provider_uses_server_key_and_role_scoped_context(monkeypatch):
    import asyncio

    from pydantic import SecretStr
    from config.settings import settings
    import ai.rag_chat as rag_chat

    sent = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "Live page answer."}]}}]}

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, endpoint, headers, json):
            sent.update({"endpoint": endpoint, "headers": headers, "payload": json})
            return FakeResponse()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("test-gemini-key"))
    monkeypatch.setattr(settings, "OPENAI_API_KEY", SecretStr(""))
    monkeypatch.setattr(rag_chat.httpx, "AsyncClient", FakeAsyncClient)
    answer = asyncio.run(rag_chat.generate_answer(
        "Explain this", "manager", {"current_page": "Inventory", "retrieved_live_data": {"low_stock_count": 2}}
    ))

    assert answer == "Live page answer."
    assert sent["endpoint"].endswith("/models/gemini-3.8-flash:generateContent")
    assert sent["headers"]["x-goog-api-key"] == "test-gemini-key"
    assert "Authorization" not in sent["headers"]
    assert sent["payload"]["systemInstruction"]["parts"]
    assert "Inventory" in sent["payload"]["contents"][0]["parts"][0]["text"]


def test_page_context_selects_retrieval_scope_without_granting_permissions():
    from ai.rag_chat import ChatAccessDenied, _requested_domains

    assert _requested_domains("Explain this page", "manager", "/reports/") == {"finance"}
    assert _requested_domains("Explain this page", "cashier", "/bills/") == {"billing"}
    with pytest.raises(ChatAccessDenied):
        _requested_domains("How much revenue did we make?", "staff", "/orders/running")


def test_ai_widget_is_shared_on_login_and_application_pages():
    from pathlib import Path

    client = TestClient(app)
    template_root = Path(__file__).resolve().parents[1] / "templates"
    navbar_source = (template_root / "components" / "navbar.html").read_text(encoding="utf-8")
    assert 'components/ai_chat_widget.html' in navbar_source
    for template_path in template_root.glob("*.html"):
        source = template_path.read_text(encoding="utf-8")
        assert "/static/css/ai-chat.css?v=2" in source, template_path.name
        if 'components/navbar.html' not in source:
            assert 'components/ai_chat_widget.html' in source, template_path.name

    for guest_page in ("/", "/login", "/register", "/forgot-password", "/reset-password", "/logout"):
        guest_response = client.get(guest_page, follow_redirects=True)
        assert guest_response.status_code == 200, guest_page
        assert guest_response.text.count('id="bizflow-ai-launcher"') == 1, guest_page
        assert 'data-authenticated="false"' in guest_response.text, guest_page
        assert "/static/css/ai-chat.css" in guest_response.text, guest_page

    owner_headers = _register_headers(client, "ai_widget_pages")
    pages = [
        "/dashboard", "/approvals", "/bills", "/categories", "/customers", "/devices/",
        "/inventory/", "/inventory/operations", "/inventory/expenses", "/orders/",
        "/orders/pos", "/orders/running", "/orders/kitchen", "/menu/", "/payments/",
        "/orders/staff", "/reports/", "/settings/", "/tables/", "/setup",
    ]
    for page in pages:
        response = client.get(page, headers=owner_headers, follow_redirects=True)
        assert response.status_code == 200, f"{page}: {response.status_code} {response.text[:200]}"
        assert response.text.count('id="bizflow-ai-launcher"') == 1, page
        assert "/static/css/ai-chat.css" in response.text, page
        assert 'data-authenticated="true"' in response.text, page


def test_ai_live_retrieval_is_tenant_scoped():
    from ai.rag_chat import retrieve_live_context
    from models.user import User

    with TestingSession() as db:
        user = User(
            tenant_id="rag-tenant-one",
            username="rag_owner_one",
            hashed_password="test-only",
            role="owner",
        )
        db.add(user)
        db.add_all([
            MenuItem(tenant_id="rag-tenant-one", name="Visible menu item", price=10),
            MenuItem(tenant_id="rag-tenant-two", name="Hidden tenant item", price=20),
        ])
        db.commit()

        context, sources = retrieve_live_context(db, user, "Show the product menu")
        names = [row["data"]["product"] for row in context["relevant_records"]]
        assert "Visible menu item" in names
        assert "Hidden tenant item" not in names
        assert "Menu and products" in sources


def test_manager_staff_role_changes_wait_for_admin_approval(monkeypatch):
    import json

    import middleware.manager_approval as approval_middleware
    from models.approval import ApprovalRequest
    from models.user import User
    from utils.security import verify_password

    monkeypatch.setattr(approval_middleware, "SessionLocal", TestingSession)
    client = TestClient(app)
    owner_headers = _register_headers(client, "staff_approval_owner")
    manager_response = client.post(
        "/api/staff",
        json={
            "username": "staff_approval_manager",
            "email": "staff_approval_manager@example.test",
            "password": "ManagerPassword123!",
            "role": "manager",
        },
        headers=owner_headers,
    )
    assert manager_response.status_code == 200, manager_response.text
    manager_login = client.post(
        "/api/auth/login",
        json={"email": "staff_approval_manager@example.test", "password": "ManagerPassword123!"},
    )
    assert manager_login.status_code == 200, manager_login.text
    manager_headers = {"Authorization": "Bearer " + manager_login.json()["access_token"]}

    create_response = client.post(
        "/api/staff",
        json={
            "username": "pending_cashier_approval",
            "email": "pending_cashier_approval@example.test",
            "password": "PendingPassword123!",
            "role": "cashier",
        },
        headers=manager_headers,
    )
    assert create_response.status_code == 202, create_response.text
    approval_id = create_response.json()["approval_id"]

    with TestingSession() as db:
        pending_user = db.query(User).filter(User.username == "pending_cashier_approval").first()
        request_row = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).one()
        assert pending_user is None
        assert "PendingPassword123!" not in request_row.body
        assert "password_hash" in request_row.body

    manager_decision = client.post(
        f"/api/approvals/{approval_id}/decision",
        json={"approve": True},
        headers=manager_headers,
    )
    assert manager_decision.status_code == 403

    visible_request = client.get("/api/approvals", headers=owner_headers)
    visible = next(item for item in visible_request.json() if item["id"] == approval_id)
    assert "PendingPassword123!" not in visible["body"]
    assert "[protected]" in visible["body"]
    admin_dashboard = client.get("/dashboard", headers=owner_headers)
    assert admin_dashboard.status_code == 200
    assert "Pending Approvals" in admin_dashboard.text
    assert "pending_cashier_approval" in admin_dashboard.text
    assert "PendingPassword123!" not in admin_dashboard.text
    manager_dashboard = client.get("/dashboard", headers=manager_headers)
    assert manager_dashboard.status_code == 200
    assert "Pending Approvals" not in manager_dashboard.text

    approved = client.post(
        f"/api/approvals/{approval_id}/decision",
        json={"approve": True},
        headers=owner_headers,
    )
    assert approved.status_code == 200, approved.text
    with TestingSession() as db:
        created = db.query(User).filter(User.username == "pending_cashier_approval").one()
        assert created.role == "cashier"
        assert verify_password("PendingPassword123!", created.hashed_password)
        assert db.query(ApprovalRequest).filter_by(id=approval_id).one().status == "approved"

    update_response = client.patch(
        f"/api/staff/{created.id}", json={"role": "kitchen"}, headers=manager_headers
    )
    assert update_response.status_code == 202, update_response.text
    update_id = update_response.json()["approval_id"]
    with TestingSession() as db:
        assert db.query(User).filter(User.id == created.id).one().role == "cashier"

    rejected = client.post(
        f"/api/approvals/{update_id}/decision",
        json={"approve": False, "note": "Keep current role"},
        headers=owner_headers,
    )
    assert rejected.status_code == 200, rejected.text
    with TestingSession() as db:
        target = db.query(User).filter(User.id == created.id).one()
        request_row = db.query(ApprovalRequest).filter_by(id=update_id).one()
        assert target.role == "cashier"
        assert request_row.status == "rejected"
        assert request_row.reviewed_by_id is not None
        assert request_row.reviewed_at is not None

    approved_role_change = client.patch(
        f"/api/staff/{created.id}", json={"role": "kitchen"}, headers=manager_headers
    )
    assert approved_role_change.status_code == 202, approved_role_change.text
    approved_role_id = approved_role_change.json()["approval_id"]
    applied_role_change = client.post(
        f"/api/approvals/{approved_role_id}/decision",
        json={"approve": True},
        headers=owner_headers,
    )
    assert applied_role_change.status_code == 200, applied_role_change.text
    with TestingSession() as db:
        target = db.query(User).filter(User.id == created.id).one()
        membership = db.query(RestaurantMembership).filter(
            RestaurantMembership.user_id == created.id,
            RestaurantMembership.tenant_id == target.tenant_id,
        ).one()
        assert target.role == "kitchen"
        assert membership.role == "kitchen"

    delete_response = client.delete(f"/api/staff/{created.id}", headers=manager_headers)
    assert delete_response.status_code == 202, delete_response.text
    delete_id = delete_response.json()["approval_id"]
    with TestingSession() as db:
        assert db.query(User).filter(User.id == created.id).one().is_active is True
    delete_rejected = client.post(
        f"/api/approvals/{delete_id}/decision",
        json={"approve": False},
        headers=owner_headers,
    )
    assert delete_rejected.status_code == 200, delete_rejected.text
    with TestingSession() as db:
        assert db.query(User).filter(User.id == created.id).one().role == "kitchen"

    direct_admin_role_update = client.patch(
        f"/api/staff/{created.id}", json={"role": "staff"}, headers=owner_headers
    )
    assert direct_admin_role_update.status_code == 200, direct_admin_role_update.text
    with TestingSession() as db:
        target = db.query(User).filter(User.id == created.id).one()
        membership = db.query(RestaurantMembership).filter(
            RestaurantMembership.user_id == created.id,
            RestaurantMembership.tenant_id == target.tenant_id,
        ).one()
        assert target.role == "staff"
        assert membership.role == "staff"
