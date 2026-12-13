from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from ai.inventory import low_stock_and_reorder
from ai.sales_assistant import sales_assistant
from config.database import Base
from models.bill import Bill
from models.inventory import InventoryItem


def test_ai_services_do_not_cross_tenant_boundaries():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()

    db.add_all([
        Bill(
            tenant_id="tenant-a",
            bill_number="A-1",
            order_id=1,
            subtotal=100.0,
            total=100.0,
        ),
        Bill(
            tenant_id="tenant-b",
            bill_number="B-1",
            order_id=2,
            subtotal=900.0,
            total=900.0,
        ),
        InventoryItem(
            tenant_id="tenant-a",
            name="Chicken",
            quantity=2,
            reorder_level=5,
        ),
        InventoryItem(
            tenant_id="tenant-b",
            name="Private Inventory",
            quantity=0,
            reorder_level=1,
        ),
    ])
    db.commit()

    assistant = sales_assistant(db, "tenant-a")
    stock = low_stock_and_reorder(db, "tenant-a")

    assert assistant["tenant_id"] == "tenant-a"
    assert assistant["summary"]["total_revenue"] >= 100.0
    assert assistant["summary"]["total_revenue"] == 100.0
    assert stock["tenant_id"] == "tenant-a"
    assert [item["name"] for item in stock["items"]] == ["Chicken"]

    db.close()
    engine.dispose()
