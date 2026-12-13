import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from config.database import Base
from models.menu_item import MenuItem
from models.inventory import InventoryItem, StockMovement
from models.restaurant import Restaurant
from models.order import Order
from models.bill import Bill
from models.payment import Payment
from services import order_service, billing_service, payment_service, inventory_service


@pytest.fixture
def checkout_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        # Seed restaurant
        rest = Restaurant(name="Fried Chicken Hub", tax_percent=5.0, address="123 Food Street")
        session.add(rest)

        # Seed menu items
        m1 = MenuItem(name="Crispy Strips (4pcs)", price=150.0, is_available=True)
        m2 = MenuItem(name="Chicken Burger", price=120.0, is_available=True)
        session.add_all([m1, m2])
        session.flush()

        # Seed inventory linked to m1
        inv1 = InventoryItem(name="Chicken Strips Frozen", quantity=50.0, unit="pcs", menu_item_id=m1.id)
        session.add(inv1)
        session.commit()

        yield session
    engine.dispose()


def test_atomic_checkout_creates_all_entities_and_deducts_inventory(checkout_db):
    db = checkout_db
    m1 = db.query(MenuItem).filter_by(name="Crispy Strips (4pcs)").first()
    m2 = db.query(MenuItem).filter_by(name="Chicken Burger").first()
    inv1 = db.query(InventoryItem).filter_by(name="Chicken Strips Frozen").first()

    initial_stock = inv1.quantity

    # 1. Create order
    order = order_service.create_order(
        db,
        items=[
            {"menu_item_id": m1.id, "quantity": 2}, # 300
            {"menu_item_id": m2.id, "quantity": 1}, # 120
        ],
        customer_name="John Doe",
        customer_phone="9876543210",
        order_type="takeaway",
        commit=False,
    )

    # 2. Create bill (Subtotal = 420, Tax 5% = 21, Total = 441)
    bill = billing_service.create_bill(
        db,
        order_id=order.id,
        discount=11.0, # Total after discount = 430
        payment_method="cash",
        commit=False,
    )

    # 3. Create payment
    payment = payment_service.create_payment(
        db,
        order_id=order.id,
        method="cash",
        amount=bill.total,
        commit=False,
    )

    # 4. Deduct inventory
    inventory_service.consume_for_order(db, order.id)

    db.commit()

    # Verify Order
    assert order.id is not None
    assert order.status == "pending"
    assert order.is_paid is True
    assert order.subtotal == 420.0
    assert len(order.items) == 2

    # Verify Bill
    assert bill.id is not None
    assert bill.bill_number.startswith("BILL-")
    assert bill.subtotal == 420.0
    assert bill.tax == 21.0
    assert bill.discount == 11.0
    assert bill.total == 430.0
    assert bill.payment_method == "cash"
    assert bill.payment_status == "paid"

    # Verify Payment
    assert payment.id is not None
    assert payment.amount == 430.0
    assert payment.status == "success"

    # Verify Inventory Deduction & StockMovement audit record
    db.refresh(inv1)
    assert inv1.quantity == initial_stock - 2
    movement = db.query(StockMovement).filter_by(inventory_item_id=inv1.id).first()
    assert movement is not None
    assert movement.movement_type == "out"
    assert movement.quantity == 2.0


def test_sequential_bill_number_generation(checkout_db):
    db = checkout_db
    m1 = db.query(MenuItem).first()

    # Order 1
    o1 = order_service.create_order(db, items=[{"menu_item_id": m1.id, "quantity": 1}], commit=True)
    b1 = billing_service.create_bill(db, order_id=o1.id, commit=True)

    # Order 2
    o2 = order_service.create_order(db, items=[{"menu_item_id": m1.id, "quantity": 1}], commit=True)
    b2 = billing_service.create_bill(db, order_id=o2.id, commit=True)

    assert b1.bill_number != b2.bill_number
    assert int(b2.bill_number.split("-")[-1]) == int(b1.bill_number.split("-")[-1]) + 1
