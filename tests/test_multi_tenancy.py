import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from config.database import Base
from models.order import Order
from models.menu_item import MenuItem
from models.bill import Bill


@pytest.fixture
def tenant_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        # Create items for Tenant A (store-1)
        item_a = MenuItem(name="Tenant A Zinger", price=140.0)
        order_a = Order(order_number="ORD-A1", status="completed", tenant_id="tenant-alpha")
        session.add_all([item_a, order_a])

        # Create items for Tenant B (store-2)
        item_b = MenuItem(name="Tenant B Meal", price=250.0)
        order_b = Order(order_number="ORD-B1", status="completed", tenant_id="tenant-beta")
        session.add_all([item_b, order_b])

        session.commit()
        yield session
    engine.dispose()


def test_tenant_isolation_filters_orders(tenant_db):
    db = tenant_db

    # Tenant Alpha query
    orders_alpha = db.query(Order).filter(Order.tenant_id == "tenant-alpha").all()
    assert len(orders_alpha) == 1
    assert orders_alpha[0].order_number == "ORD-A1"

    # Tenant Beta query
    orders_beta = db.query(Order).filter(Order.tenant_id == "tenant-beta").all()
    assert len(orders_beta) == 1
    assert orders_beta[0].order_number == "ORD-B1"

    # Cross-tenant attempt must return empty
    cross_check = db.query(Order).filter(Order.tenant_id == "tenant-alpha", Order.order_number == "ORD-B1").first()
    assert cross_check is None
