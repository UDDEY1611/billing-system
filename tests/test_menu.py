from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from config.database import Base
from models.bill import Bill
from models.inventory import InventoryItem
from models.menu_item import MenuItem
from models.order import Order
from models.order_item import OrderItem
from models.payment import Payment
from schemas.menu import MenuItemCreate
from routes.menu_routes import api_update
from services.dashboard_service import get_sales_details
from services.menu_service import create_item, delete_item, get_item, list_items


@pytest.fixture
def db():
	engine = create_engine("sqlite://")
	Base.metadata.create_all(bind=engine)
	with Session(engine) as session:
		yield session
	engine.dispose()


def test_delete_menu_item_with_order_history_archives_it(db):
	item = MenuItem(name="History item", price=10.0)
	order = Order(order_number="ORD-TEST-1", order_type="takeaway", status="completed")
	db.add_all([item, order])
	db.flush()
	db.add(OrderItem(order_id=order.id, menu_item_id=item.id, item_name=item.name,
					 quantity=1, unit_price=item.price, subtotal=item.price))
	db.commit()

	deleted_item, archived = delete_item(db, item.id)

	assert archived is True
	assert deleted_item.is_available is False
	assert deleted_item.is_deleted is True
	assert db.get(MenuItem, item.id) is not None
	assert get_item(db, item.id) is None
	create_item(db, {"name": "New item", "price": 12.0})
	assert [row.name for row in list_items(db)] == ["New item"]


def test_delete_unused_menu_item_and_unlink_inventory(db):
	item = MenuItem(name="Unused item", price=10.0)
	db.add(item)
	db.flush()
	inventory = InventoryItem(name="Unused stock", menu_item_id=item.id)
	db.add(inventory)
	db.commit()

	deleted_item, archived = delete_item(db, item.id)

	assert archived is False
	assert deleted_item.id == item.id
	assert db.get(MenuItem, item.id) is None
	assert db.get(InventoryItem, inventory.id).menu_item_id is None


def test_dashboard_sales_details_include_paid_bill_items(db):
	item = MenuItem(name="Sales item", price=12.0)
	order = Order(order_number="ORD-TEST-2", order_type="takeaway", status="completed")
	db.add_all([item, order])
	db.flush()
	order_item = OrderItem(order_id=order.id, menu_item_id=item.id, item_name=item.name,
						   quantity=2, unit_price=item.price, subtotal=24.0)
	bill = Bill(bill_number="B-TEST-2", order_id=order.id, subtotal=24.0, tax=0.0,
				total=24.0, payment_status="paid", created_at=datetime.now())
	payment = Payment(order_id=order.id, method="cash", amount=24.0, status="success")
	db.add_all([order_item, bill, payment])
	db.commit()

	sales = get_sales_details(db, "today")

	assert len(sales) == 1
	assert sales[0]["bill_number"] == "B-TEST-2"
	assert sales[0]["items"] == [{"name": "Sales item", "quantity": 2}]


def test_menu_item_update_persists_form_fields(db):
	item = MenuItem(name="Before", price=10.0)
	db.add(item)
	db.commit()

	updated = api_update(
		item.id,
		MenuItemCreate(name="After", price=15.5, sku="AFTER-1", description="Updated"),
		db,
	)

	assert updated.name == "After"
	assert updated.price == 15.5
	assert updated.sku == "AFTER-1"
	assert updated.description == "Updated"
