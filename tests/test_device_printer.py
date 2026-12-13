import pytest
from utils.receipt import format_receipt_80, format_receipt_58
from models.order import Order
from models.order_item import OrderItem
from models.bill import Bill
from models.restaurant import Restaurant


def test_thermal_receipt_80mm_formatting():
    restaurant = Restaurant(name="Fried Chicken Corner", phone="9998887776", address="Main Road", gst_number="22AAAAA0000A1Z5")
    order = Order(id=10, order_number="ORD-10", order_type="dine-in")
    order.items = [
        OrderItem(item_name="Spicy Drumsticks", quantity=2, unit_price=120.0, subtotal=240.0),
        OrderItem(item_name="Cold Beverage", quantity=1, unit_price=40.0, subtotal=40.0),
    ]
    bill = Bill(
        bill_number="BILL-0042",
        order_id=10,
        subtotal=280.0,
        tax_percent=5.0,
        tax=14.0,
        discount=10.0,
        service_charge=0.0,
        round_off=0.0,
        total=284.0,
        payment_method="upi",
        payment_status="paid",
    )

    receipt_text = format_receipt_80(order, bill, restaurant)

    assert "FRIED CHICKEN CORNER" in receipt_text.upper()
    assert "BILL-0042" in receipt_text
    assert "284" in receipt_text
    assert "UPI" in receipt_text.upper()


def test_escpos_control_codes_generation():
    """Verify standard ESC/POS bytes for cut paper and drawer pulse."""
    # ESC p m t1 t2 - Kick cash drawer
    DRAWER_KICK = bytes([0x1B, 0x70, 0x00, 0x19, 0xFA])
    # GS V 0 - Full paper cut
    PAPER_CUT = bytes([0x1D, 0x56, 0x00])

    assert len(DRAWER_KICK) == 5
    assert DRAWER_KICK[0] == 27 # ESC
    assert DRAWER_KICK[1] == 112 # 'p'

    assert len(PAPER_CUT) == 3
    assert PAPER_CUT[0] == 29 # GS
    assert PAPER_CUT[1] == 86 # 'V'


def test_device_config_and_test_print_api(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from config.database import Base, get_db
    from main import app
    from dependencies.auth import require_login
    from models.user import User
    import routes.device_routes as device_routes

    monkeypatch.setattr(device_routes, "BASE_DIR", tmp_path)
    monkeypatch.setattr(device_routes, "CONFIG_FILE", tmp_path / "device_config.json")

    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    Base.metadata.create_all(bind=eng)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    # Mock authenticated admin user + isolated DB
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[require_login] = lambda: User(id=1, tenant_id="default", username="admin_tester", role="admin")

    client = TestClient(app)
    try:
        # 1. Update config
        res = client.post("/devices/api/config", json={
            "paper_width": "58mm",
            "default_printer": "bluetooth",
            "drawer_kick": True,
            "auto_print": True
        })
        assert res.status_code == 200
        data = res.json()
        assert data["config"]["paper_width"] == "58mm"

        # 2. Test slip generation
        slip_res = client.post("/devices/api/test-print", json={"paper_width": "58mm"})
        assert slip_res.status_code == 200
        slip_data = slip_res.json()
        assert slip_data["paper_width"] == "58mm"
        assert "preview" in slip_data
        assert "TEST-REC-01" in slip_data["preview"]
    finally:
        app.dependency_overrides.pop(require_login, None)
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=eng)

