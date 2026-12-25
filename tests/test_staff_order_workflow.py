import uuid
from types import SimpleNamespace
from fastapi.testclient import TestClient
from main import app


def _login(client, username, password):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_staff_to_cashier_workflow_uses_one_order_and_one_bill():
    """Exercises persisted records in conftest's isolated in-memory SQLite database."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from config.database import Base, get_db
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    def override_db():
        db = Session()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    owner_result = client.post("/api/auth/register", json={
        "username": "flow_owner_" + suffix, "email": "flow_owner_" + suffix + "@example.test",
        "password": "OwnerPass123!", "confirm_password": "OwnerPass123!",
        "full_name": "Workflow Owner", "phone": str(9000000000 + int(suffix[:7], 16) % 99999999), "restaurant_name": "Workflow Restaurant",
    })
    assert owner_result.status_code == 200, owner_result.text
    owner = owner_result.json()["user"]
    owner_h = _login(client, owner["username"], "OwnerPass123!")

    staff_payload = {"username": "flow_staff_" + suffix, "email": "flow_staff_" + suffix + "@example.test",
        "password": "StaffPass123!", "full_name": "Floor Staff", "phone": str(9000000000 + int(suffix[1:8], 16) % 99999999), "role": "staff"}
    staff_response = client.post("/api/staff", json=staff_payload, headers=owner_h)
    assert staff_response.status_code == 200, staff_response.text
    staff = staff_response.json()
    staff_h = _login(client, staff["username"], staff_payload["password"])
    assert client.post("/orders/api/staff/shift/start", headers=staff_h).status_code == 200

    menu = client.post("/menu/api", json={"name": "Workflow Meal", "price": 100, "is_available": True}, headers=owner_h)
    assert menu.status_code == 200, menu.text
    extra = client.post("/menu/api", json={"name": "Extra Sauce", "price": 20, "is_available": True}, headers=owner_h)
    assert extra.status_code == 200, extra.text
    table = client.post("/tables/api", json={"table_number": "WF-1", "capacity": 4}, headers=owner_h)
    assert table.status_code == 200, table.text
    table_id = table.json()["id"]
    assigned = client.put(f"/orders/api/staff/tables/{table_id}/assignment",
        json={"staff_user_id": staff["id"]}, headers=owner_h)
    assert assigned.status_code == 200, assigned.text
    assert [r["id"] for r in client.get("/orders/api/staff/tables", headers=staff_h).json()] == [table_id]
    pos_page = client.get(f"/orders/pos?table_id={table_id}", headers=staff_h)
    assert pos_page.status_code == 200
    assert f'value="{table_id}" selected' in pos_page.text

    started = client.post("/orders/api", json={"order_type":"dine-in", "table_id":table_id,
        "items":[{"menu_item_id":menu.json()["id"],"quantity":2,"notes":"Less spicy"}]}, headers=staff_h)
    assert started.status_code == 200, started.text
    order_id = started.json()["id"]

    transferred_payload = {"username": "flow_staff_transfer_" + suffix, "email": "flow_staff_transfer_" + suffix + "@example.test",
        "password": "StaffPass123!", "full_name": "Transferred Staff", "phone": str(9000000000 + int(suffix[3:8], 16) % 99999999), "role": "staff"}
    transferred_res = client.post("/api/staff", json=transferred_payload, headers=owner_h)
    assert transferred_res.status_code == 200, transferred_res.text
    transferred_h = _login(client, transferred_res.json()["username"], transferred_payload["password"])
    assert client.put(f"/orders/api/staff/tables/{table_id}/assignment",
        json={"staff_user_id": transferred_res.json()["id"]}, headers=owner_h).status_code == 200
    assert any(row["id"] == order_id for row in client.get("/orders/api/running", headers=transferred_h).json())
    assert all(row["id"] != order_id for row in client.get("/orders/api/running", headers=staff_h).json())
    assert client.get(f"/orders/api/{order_id}/kot", headers=transferred_h).status_code == 200
    assert client.get(f"/orders/kot-html/{order_id}", headers=transferred_h).status_code == 200
    more = client.post(f"/orders/api/{order_id}/items", json={"items":[
        {"menu_item_id":extra.json()["id"],"quantity":1,"notes":"No onion"}]}, headers=transferred_h)
    assert more.status_code == 200, more.text
    assert more.json()["id"] == order_id
    assert more.json()["total_amount"] == 220
    assert any(row["id"] == order_id for row in client.get("/orders/api/staff/history", headers=transferred_h).json())
    denied = client.post(f"/orders/api/{order_id}/items", json={"items":[
        {"menu_item_id":extra.json()["id"],"quantity":1}]}, headers=staff_h)
    assert denied.status_code == 403
    assert client.put(f"/orders/api/staff/tables/{table_id}/assignment",
        json={"staff_user_id":staff["id"]}, headers=owner_h).status_code == 200

    order = client.get(f"/orders/api/{order_id}", headers=owner_h)
    # Existing manager detail endpoint verifies item quantities and immutable menu prices.
    assert order.status_code == 200
    notes_by_name = {line["item_name"]: line["notes"] for line in order.json()["items"]}
    assert notes_by_name["Workflow Meal"] == "Less spicy"
    assert notes_by_name["Extra Sauce"] == "No onion"
    item_ids = [line["id"] for line in order.json()["items"]]
    for item_id in item_ids:
        first = client.patch(f"/orders/api/items/{item_id}/status", json={"status":"preparing"}, headers=owner_h)
        assert first.status_code == 200, first.text
        ready = client.patch(f"/orders/api/items/{item_id}/status", json={"status":"ready"}, headers=owner_h)
        assert ready.status_code == 200, ready.text
        served = client.patch(f"/orders/api/items/{item_id}/status", json={"status":"served"}, headers=staff_h)
        assert served.status_code == 200, served.text
    handover = client.post(f"/orders/api/{order_id}/handover", headers=staff_h)
    assert handover.status_code == 200, handover.text
    cashier_payload = {"username": "flow_cashier_"+suffix, "email":"flow_cashier_"+suffix+"@example.test",
        "password":"CashierPass123!", "full_name":"Cashier", "phone":str(9000000000 + int(suffix[2:9], 16) % 99999999), "role":"cashier"}
    cashier_res = client.post("/api/staff", json=cashier_payload, headers=owner_h)
    assert cashier_res.status_code == 200, cashier_res.text
    cashier_h = _login(client, cashier_res.json()["username"], cashier_payload["password"])
    assert any(row["id"] == order_id for row in client.get("/orders/api/running", headers=cashier_h).json())
    returned = client.post(f"/orders/api/{order_id}/return", json={"reason":"Please confirm the no-onion note"}, headers=cashier_h)
    assert returned.status_code == 200, returned.text
    assert client.post(f"/orders/api/{order_id}/items", json={"items":[]}, headers=staff_h).status_code == 400
    corrected = client.patch(f"/orders/api/items/{item_ids[-1]}", json={"notes":"No onion, confirmed"}, headers=staff_h)
    assert corrected.status_code == 200, corrected.text
    prep = client.patch(f"/orders/api/items/{item_ids[-1]}/status", json={"status":"preparing"}, headers=owner_h)
    assert prep.status_code == 200
    ready = client.patch(f"/orders/api/items/{item_ids[-1]}/status", json={"status":"ready"}, headers=owner_h)
    assert ready.status_code == 200
    assert client.patch(f"/orders/api/items/{item_ids[-1]}/status", json={"status":"served"}, headers=staff_h).status_code == 200
    assert client.post(f"/orders/api/{order_id}/handover", headers=staff_h).status_code == 200
    assert client.post(f"/orders/api/{order_id}/items", json={"items":[]}, headers=staff_h).status_code == 409
    bill = client.post("/bills/api/checkout", headers=cashier_h, json={"existing_order_id":order_id,
        "order":{"order_type":"dine-in", "table_id":table_id, "items":[{"menu_item_id":menu.json()["id"],"quantity":2}]},
        "payment_method":"cash", "amount_paid":231})
    assert bill.status_code == 200, bill.text
    duplicate = client.post("/bills/api/checkout", headers=cashier_h, json={"existing_order_id":order_id,
        "order":{"order_type":"dine-in", "table_id":table_id, "items":[{"menu_item_id":menu.json()["id"],"quantity":2}]},
        "payment_method":"cash"})
    assert duplicate.status_code == 409
    assert client.post("/payments/api", headers=staff_h, json={"order_id":order_id,"method":"cash","amount":1}).status_code == 403
    assert client.get(f"/bills/receipt-html/{bill.json()['bill_id']}", headers=staff_h).status_code == 403
    assert client.post("/orders/api/staff/shift/end", headers=staff_h).json()["orders_completed"] == 1
    table2 = client.post("/tables/api", json={"table_number":"WF-2","capacity":2}, headers=owner_h).json()
    assert client.put(f"/orders/api/staff/tables/{table2['id']}/assignment", json={"staff_user_id":staff["id"]}, headers=owner_h).status_code == 200
    cancel_order = client.post("/orders/api", json={"order_type":"dine-in","table_id":table2["id"],
        "items":[{"menu_item_id":menu.json()["id"],"quantity":1}]}, headers=staff_h)
    assert cancel_order.status_code == 200
    cancellation = client.post(f"/orders/api/{cancel_order.json()['id']}/cancellation-request",
        json={"reason":"Customer left before preparation"}, headers=staff_h)
    assert cancellation.status_code == 200
    assert client.post(f"/orders/api/cancellation-requests/{cancellation.json()['id']}/review",
        json={"decision":"approve"}, headers=owner_h).status_code == 200
    history = client.get("/orders/api/staff/history", headers=staff_h)
    assert history.status_code == 200 and any(row["id"] == order_id for row in history.json())
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_staff_login_lands_on_staff_service_board():
    from dependencies.auth import role_home
    assert role_home(SimpleNamespace(role="staff")) == "/orders/running"
    assert role_home(SimpleNamespace(role="cashier")) == "/orders/pos"
