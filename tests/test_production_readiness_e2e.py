from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config.database import Base, get_db
from main import app
from models.category import Category
from models.inventory import InventoryItem, RecipeIngredient, StockMovement
from models.menu_item import MenuItem
from models.restaurant import Restaurant, RestaurantMembership
from models.table import DiningTable
from models.user import User
from utils.rate_limit import rate_limiter
from utils.security import get_password_hash


@pytest.fixture
def file_pos_env(tmp_path):
    """Create an isolated file-based SQLite WAL DB for realistic multi-session & recovery tests."""
    db_file = tmp_path / "pos_e2e.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.close()

    SessionLocalTest = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    with SessionLocalTest() as db:
        restaurant = Restaurant(
            tenant_id="default",
            name="UH Fried Chicken",
            tax_percent=5.0,
            phone="9876543210",
            address="MG Road",
        )
        db.add(restaurant)
        db.flush()
        cat = Category(
            tenant_id=restaurant.tenant_id,
            restaurant_id=restaurant.id,
            name="Fried Chicken",
            description="Crispy",
        )
        db.add(cat)
        db.flush()

        wings = MenuItem(
            tenant_id=restaurant.tenant_id,
            restaurant_id=restaurant.id,
            name="Hot Wings 6pc",
            price=200.0,
            cost_price=80.0,
            category_id=cat.id,
            is_available=True,
        )
        burger = MenuItem(
            tenant_id=restaurant.tenant_id,
            restaurant_id=restaurant.id,
            name="Zinger Burger",
            price=120.0,
            cost_price=45.0,
            category_id=cat.id,
            is_available=True,
        )
        db.add_all([wings, burger])
        db.flush()

        db.add(
            InventoryItem(
                tenant_id=restaurant.tenant_id,
                restaurant_id=restaurant.id,
                name="Chicken Wings Pack",
                unit="pcs",
                quantity=50.0,
                reorder_level=10.0,
                menu_item_id=wings.id,
            )
        )
        db.add(
            DiningTable(
                tenant_id=restaurant.tenant_id,
                restaurant_id=restaurant.id,
                table_number="T-01",
                capacity=4,
                location="Main Hall",
                status="free",
            )
        )

        users = []
        for uname, email, role in [
            ("owner1", "owner@pos.test", "owner"),
            ("admin1", "admin@pos.test", "admin"),
            ("cashier1", "cashier1@pos.test", "cashier"),
            ("cashier2", "cashier2@pos.test", "cashier"),
            ("staff1", "staff@pos.test", "staff"),
        ]:
            users.append(
                User(
                    tenant_id=restaurant.tenant_id,
                    restaurant_id=restaurant.id,
                    username=uname,
                    email=email,
                    hashed_password=get_password_hash("Pass1234!"),
                    role=role,
                    is_active=True,
                    token_version=1,
                )
            )
        db.add_all(users)
        db.flush()
        db.add_all(
            [
                RestaurantMembership(
                    user_id=user.id,
                    restaurant_id=restaurant.id,
                    tenant_id=restaurant.tenant_id,
                    role=user.role,
                    is_active=True,
                )
                for user in users
            ]
        )
        restaurant.owner_id = next(user.id for user in users if user.role == "owner")
        db.commit()

    def _override_db():
        s = SessionLocalTest()
        try:
            yield s
        finally:
            s.close()

    rate_limiter.clear()
    app.dependency_overrides[get_db] = _override_db
    yield db_file, SessionLocalTest
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()
    rate_limiter.clear()


def _login(client: TestClient, email: str, password: str = "Pass1234!") -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_complete_cashier_workflow_and_inventory_accuracy(file_pos_env):
    _db_file, SessionLocalTest = file_pos_env
    client = TestClient(app)

    # 1. Cashier login
    headers = _login(client, "cashier1@pos.test")

    # 2. Select menu items
    menu = client.get("/menu/api", headers=headers).json()
    wings = next(i for i in menu if i["name"] == "Hot Wings 6pc")
    burger = next(i for i in menu if i["name"] == "Zinger Burger")
    assert wings["cost_price"] is None  # Hidden from cashier

    # 3. Checkout: creates order + bill + payment + deducts inventory
    # Subtotal = (200 * 2) + (120 * 1) = 520; Tax 5% = 26; Parcel = 10; Discount = 6 => Total = 550
    checkout = client.post(
        "/bills/api/checkout",
        json={
            "order": {
                "order_type": "takeaway",
                "customer_name": "Arjun Kumar",
                "customer_phone": "9988776655",
                "items": [
                    {"menu_item_id": wings["id"], "quantity": 2},
                    {"menu_item_id": burger["id"], "quantity": 1},
                ],
            },
            "discount": 6.0,
            "parcel_charge": 10.0,
            "payment_method": "upi",
            "reference": "UPI-9911",
            "idempotency_key": "cashier-e2e-001",
        },
        headers=headers,
    )
    assert checkout.status_code == 200, checkout.text
    bill = checkout.json()
    assert bill["subtotal"] == 520.0
    assert bill["tax"] == 26.0
    assert bill["discount"] == 6.0
    assert bill["total"] == 550.0
    assert bill["payment_status"] == "paid"

    # 4. Print receipt (HTML + 80mm plain text) and KOT (JSON + HTML)
    r_html = client.get(f"/bills/receipt-html/{bill['bill_id']}", headers=headers)
    assert r_html.status_code == 200
    assert bill["bill_number"] in r_html.text
    assert "Arjun Kumar" in r_html.text

    r_txt = client.get(f"/bills/receipt/{bill['bill_id']}", headers=headers)
    assert r_txt.status_code == 200
    assert bill["bill_number"] in r_txt.text

    kot_json = client.get(f"/orders/api/{bill['order_id']}/kot", headers=headers)
    assert kot_json.status_code == 200
    assert len(kot_json.json()["items"]) == 2

    kot_html = client.get(f"/orders/kot-html/{bill['order_id']}", headers=headers)
    assert kot_html.status_code == 200
    assert "KITCHEN ORDER TICKET" in kot_html.text

    # 5. Verify inventory deduction (50 - 2 = 48) and movement log
    with SessionLocalTest() as db:
        inv = db.query(InventoryItem).filter_by(name="Chicken Wings Pack").one()
        assert inv.quantity == 48.0
        mov = db.query(StockMovement).filter_by(inventory_item_id=inv.id).one()
        assert mov.movement_type == "out"
        assert mov.quantity == 2.0

    # 6. Verify frontend/backend integration endpoints match expected shapes
    assert client.get("/api/dashboard/stats", headers=headers).json()["total_bills"] == 1
    sales_today = client.get("/api/dashboard/sales/today", headers=headers).json()
    assert len(sales_today) == 1
    assert sales_today[0]["customer_name"] == "Arjun Kumar"
    recent = client.get("/orders/api/recent", headers=headers).json()
    assert recent[0]["customer_name"] == "Arjun Kumar"
    summary = client.get("/reports/api/summary", headers=headers).json()
    assert summary["total_revenue"] == 550.0
    assert summary["total_items"] == 3
    assert summary["avg_order"] == 550.0


def test_simultaneous_cashier_sessions_concurrency(file_pos_env):
    _db_file, SessionLocalTest = file_pos_env
    client = TestClient(app)
    h1 = _login(client, "cashier1@pos.test")
    h2 = _login(client, "cashier2@pos.test")
    wings_id = next(i["id"] for i in client.get("/menu/api", headers=h1).json() if i["name"] == "Hot Wings 6pc")

    def _do_checkout(idx: int):
        c = TestClient(app)
        hdrs = h1 if idx % 2 == 0 else h2
        resp = c.post(
            "/bills/api/checkout",
            json={
                "order": {"order_type": "takeaway", "items": [{"menu_item_id": wings_id, "quantity": 1}]},
                "discount": 0.0,
                "parcel_charge": 0.0,
                "payment_method": "cash",
                "idempotency_key": f"concurrent-{idx}",
            },
            headers=hdrs,
        )
        return resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_do_checkout, range(6)))

    assert all(code == 200 for code, _ in results), results
    bill_numbers = {body["bill_number"] for _, body in results}
    assert len(bill_numbers) == 6

    with SessionLocalTest() as db:
        inv = db.query(InventoryItem).filter_by(name="Chicken Wings Pack").one()
        assert inv.quantity == 44.0  # 50 - 6


def test_admin_owner_staff_permissions(file_pos_env, monkeypatch, tmp_path):
    import routes.device_routes as device_routes
    monkeypatch.setattr(device_routes, "CONFIG_FILE", tmp_path / "device_config.json")
    client = TestClient(app)
    owner_h = _login(client, "owner@pos.test")
    admin_h = _login(client, "admin@pos.test")
    staff_h = _login(client, "staff@pos.test")

    # Staff cannot create menu items, update settings, view audit logs, or delete orders
    assert client.post("/menu/api", json={"name": "X", "price": 50.0}, headers=staff_h).status_code == 403
    assert client.put("/settings/api", json={"name": "Hack", "tax_percent": 5.0}, headers=staff_h).status_code == 403
    assert client.get("/api/auth/audit-logs", headers=staff_h).status_code == 403

    # Admin & Owner CAN manage menu, settings, devices, and read audit logs
    created = client.post("/menu/api", json={"name": "Owner Special", "price": 199.0}, headers=owner_h)
    assert created.status_code == 200
    assert client.put("/settings/api", json={"name": "UH Grill", "tax_percent": 5.0}, headers=admin_h).status_code == 200
    assert client.post("/devices/api/config", json={"paper_width": "80mm", "default_printer": "local_server"}, headers=admin_h).status_code == 200
    logs = client.get("/api/auth/audit-logs", headers=owner_h)
    assert logs.status_code == 200
    actions = {row["action"] for row in logs.json()}
    assert "MENU_ITEM_CREATED" in actions
    assert "SETTINGS_UPDATED" in actions


def test_recipe_creation_rejects_foreign_tenant_ids(file_pos_env):
    _db_file, SessionLocalTest = file_pos_env
    with SessionLocalTest() as db:
        foreign_menu = MenuItem(
            tenant_id="foreign-restaurant",
            name="Foreign Menu Item",
            price=25.0,
        )
        foreign_inventory = InventoryItem(
            tenant_id="foreign-restaurant",
            name="Foreign Ingredient",
            quantity=5.0,
            unit="kg",
        )
        db.add_all([foreign_menu, foreign_inventory])
        db.commit()
        menu_id = foreign_menu.id
        inventory_id = foreign_inventory.id

    client = TestClient(app)
    owner_headers = _login(client, "owner@pos.test")
    response = client.post(
        "/inventory/api/recipes",
        json={
            "menu_item_id": menu_id,
            "inventory_item_id": inventory_id,
            "quantity": 0.5,
        },
        headers=owner_headers,
    )

    assert response.status_code == 404
    with SessionLocalTest() as db:
        assert db.query(RecipeIngredient).filter(
            RecipeIngredient.tenant_id == "default"
        ).count() == 0


def test_backup_and_database_recovery(file_pos_env, tmp_path):
    db_file, _SessionLocalTest = file_pos_env
    client = TestClient(app)
    headers = _login(client, "cashier1@pos.test")
    wings_id = next(i["id"] for i in client.get("/menu/api", headers=headers).json() if i["name"] == "Hot Wings 6pc")

    r = client.post(
        "/bills/api/checkout",
        json={
            "order": {"order_type": "dine-in", "items": [{"menu_item_id": wings_id, "quantity": 3}]},
            "payment_method": "cash",
        },
        headers=headers,
    )
    assert r.status_code == 200
    bill_num = r.json()["bill_number"]

    # Backup using sqlite3 backup API
    backup_file = tmp_path / "backup_copy.db"
    src = sqlite3.connect(str(db_file))
    dst = sqlite3.connect(str(backup_file))
    with dst:
        src.backup(dst)
    src.close()
    assert dst.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    dst.close()

    # Simulate DB corruption/loss and restore
    recovered_file = tmp_path / "recovered.db"
    recovered_file.write_bytes(backup_file.read_bytes())
    rec = sqlite3.connect(str(recovered_file))
    assert rec.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    row = rec.execute("SELECT bill_number, total FROM bills WHERE bill_number = ?", (bill_num,)).fetchone()
    rec.close()
    assert row is not None
    assert row[0] == bill_num


def test_thermal_print_server_escpos_and_logging(file_pos_env):
    import print_server

    written_payloads = []

    class DummySerial:
        def __init__(self, *args, **kwargs):
            pass

        def write(self, data):
            written_payloads.append(data)

        def flush(self):
            pass

        def close(self):
            pass

    ps_client = TestClient(print_server.app)
    root = ps_client.get("/")
    assert root.status_code == 200
    assert "bill" in root.json()["printers"]

    with patch("print_server.serial.Serial", DummySerial):
        test_res = ps_client.post("/test/bill")
        assert test_res.status_code == 200
        assert test_res.json()["success"] is True

        kot_res = ps_client.post(
            "/print-kot",
            json={
                "order_number": "ORD-1001",
                "order_type": "dine-in",
                "table": "T-01",
                "time_str": "04:45 PM",
                "printer": "kot1",
                "items": [{"item_name": "Hot Wings 6pc", "quantity": 2}],
            },
        )
        assert kot_res.status_code == 200
        assert kot_res.json()["success"] is True

    assert len(written_payloads) == 2
    assert written_payloads[0].startswith(b"\x1b@")  # ESC @ init
    assert b"\x1dV\x00" in written_payloads[0]  # GS V 0 cut
    assert b"ORD-1001" in written_payloads[1]

    # Verify application log file exists and captures logs
    log_file = Path(__file__).resolve().parent.parent / "logs" / "app.log"
    assert log_file.exists()
    assert log_file.stat().st_size > 0
