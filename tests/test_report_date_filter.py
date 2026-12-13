from datetime import date, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config.database import Base, get_db
from dependencies.auth import require_login
from main import app
from models.user import User
from models.bill import Bill
from models.menu_item import MenuItem
from models.order import Order
from models.order_item import OrderItem
from models.payment import Payment


from sqlalchemy.pool import StaticPool

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


import pytest


@pytest.fixture
def report_client():
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_login] = lambda: User(id=1, username="tester", role="admin", is_active=True)
    db = TestingSessionLocal()
    try:
        menu = MenuItem(name="Burger", price=100.0, is_available=True, is_veg=True)
        db.add(menu)
        db.flush()

        order1 = Order(order_number="ORD-001", status="completed", total_amount=105.0, is_paid=True,
                       created_at=datetime(2024, 1, 2, 10, 30), updated_at=datetime(2024, 1, 2, 10, 30))
        order2 = Order(order_number="ORD-002", status="completed", total_amount=220.0, is_paid=True,
                       created_at=datetime(2024, 1, 12, 11, 0), updated_at=datetime(2024, 1, 12, 11, 0))
        db.add_all([order1, order2])
        db.flush()

        bill1 = Bill(bill_number="B-001", order_id=order1.id, subtotal=100.0, tax=5.0, discount=0.0,
                    total=105.0, payment_status="paid", created_at=datetime(2024, 1, 2, 10, 35))
        bill2 = Bill(bill_number="B-002", order_id=order2.id, subtotal=200.0, tax=20.0, discount=0.0,
                    total=220.0, payment_status="paid", created_at=datetime(2024, 1, 12, 11, 5))
        db.add_all([bill1, bill2])

        db.add(OrderItem(order_id=order1.id, menu_item_id=menu.id, item_name="Burger", quantity=2,
                         unit_price=100.0, subtotal=100.0, status="served"))
        db.add(OrderItem(order_id=order2.id, menu_item_id=menu.id, item_name="Burger", quantity=2,
                         unit_price=200.0, subtotal=200.0, status="served"))

        db.add(Payment(order_id=order1.id, method="cash", amount=105.0, status="success",
                       created_at=datetime(2024, 1, 2, 10, 36)))
        db.add(Payment(order_id=order2.id, method="cash", amount=220.0, status="success",
                       created_at=datetime(2024, 1, 12, 11, 6)))

        db.commit()
    finally:
        db.close()

    yield TestClient(app)

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(require_login, None)
    Base.metadata.drop_all(bind=engine)


def test_daily_sales_respects_date_range(report_client):
    response = report_client.get("/reports/api/daily-sales?start_date=2024-01-01&end_date=2024-01-05")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_revenue"] == 105.0
    assert payload["total_orders"] == 1
    assert len(payload["rows"]) == 1
    assert payload["rows"][0]["date"] == "2024-01-02"
