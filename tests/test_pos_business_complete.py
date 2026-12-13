from decimal import Decimal
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from config.database import Base
from models.inventory import (
    InventoryItem,
    RecipeIngredient,
    StockMovement,
    Supplier,
    PurchaseRecord,
    Expense,
)
from models.menu_item import MenuItem
from models.restaurant import Restaurant
from models.order import Order
from models.payment import Payment
from services import order_service, billing_service, payment_service, inventory_service
from services.report_service import daily_sales, expense_summary, profit_estimate
from utils.calculations import calculate_tax


def make_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return engine, Session(engine)


def test_complete_tenant_pos_kot_recipe_payment_workflow():
    engine, db = make_db()
    try:
        restaurant = Restaurant(
            tenant_id="tenant-pos",
            name="POS Kitchen",
            tax_percent=5.0,
        )
        menu = MenuItem(
            tenant_id="tenant-pos",
            name="Fried Chicken",
            price=200.0,
            cost_price=90.0,
        )
        db.add_all([restaurant, menu])
        db.flush()

        chicken = InventoryItem(
            tenant_id="tenant-pos",
            name="Chicken",
            quantity=10.0,
            unit="kg",
            reorder_level=2.0,
            cost_per_unit=100.0,
            menu_item_id=menu.id,
        )
        db.add(chicken)
        db.flush()
        db.add(RecipeIngredient(
            tenant_id="tenant-pos",
            menu_item_id=menu.id,
            inventory_item_id=chicken.id,
            quantity=0.5,
        ))
        db.commit()

        order = order_service.create_order(
            db,
            items=[{"menu_item_id": menu.id, "quantity": 2}],
            order_type="dine-in",
            tenant_id="tenant-pos",
            commit=False,
        )
        bill = billing_service.create_bill(
            db,
            order_id=order.id,
            payment_method="upi",
            tenant_id="tenant-pos",
            commit=False,
        )
        payment_service.create_payment(
            db,
            order_id=order.id,
            method="upi",
            amount=bill.total,
            tenant_id="tenant-pos",
            commit=False,
        )
        inventory_service.consume_for_order(db, order.id, tenant_id="tenant-pos")
        db.commit()

        db.refresh(order)
        db.refresh(chicken)
        assert order.order_number.startswith("ORD-")
        assert order.kot_number.startswith("KOT-")
        assert order.status == "pending"
        assert bill.bill_number.startswith("BILL-")
        assert bill.payment_method == "upi"
        assert chicken.quantity == 9.0
        assert db.query(StockMovement).filter(
            StockMovement.tenant_id == "tenant-pos",
            StockMovement.inventory_item_id == chicken.id,
        ).count() == 1

        expense = Expense(
            tenant_id="tenant-pos",
            category="Utilities",
            description="Monthly power",
            amount=500.0,
        )
        db.add(expense)
        db.commit()
        expense_result = expense_summary(db, tenant_id="tenant-pos")
        assert expense_result["total_expenses"] == Decimal("500.00")
        profit = profit_estimate(db, tenant_id="tenant-pos")
        assert profit["method"].startswith("revenue_minus")
    finally:
        db.close()
        engine.dispose()


def test_purchase_supplier_and_tenant_isolation():
    engine, db = make_db()
    try:
        supplier_a = Supplier(tenant_id="tenant-a", name="Supplier A")
        supplier_b = Supplier(tenant_id="tenant-b", name="Supplier B")
        item_a = InventoryItem(tenant_id="tenant-a", name="Oil", quantity=5.0, unit="l")
        item_b = InventoryItem(tenant_id="tenant-b", name="Oil", quantity=8.0, unit="l")
        db.add_all([supplier_a, supplier_b, item_a, item_b])
        db.commit()

        purchase = PurchaseRecord(
            tenant_id="tenant-a",
            supplier_id=supplier_a.id,
            inventory_item_id=item_a.id,
            quantity=10.0,
            unit_cost=120.0,
            total_cost=1200.0,
        )
        db.add(purchase)
        db.commit()

        assert db.query(PurchaseRecord).filter(PurchaseRecord.tenant_id == "tenant-a").count() == 1
        assert db.query(PurchaseRecord).filter(PurchaseRecord.tenant_id == "tenant-b").count() == 0
        assert db.query(Supplier).filter(Supplier.tenant_id == "tenant-a").count() == 1
        assert db.query(Supplier).filter(Supplier.tenant_id == "tenant-b").count() == 1
    finally:
        db.close()
        engine.dispose()


def test_half_cent_tax_uses_currency_half_up_rounding():
    engine, db = make_db()
    try:
        db.add(
            Restaurant(
                tenant_id="tenant-rounding",
                name="Rounding Kitchen",
                tax_percent=5.0,
            )
        )
        menu = MenuItem(
            tenant_id="tenant-rounding",
            name="Half-cent Tax Item",
            price=55.5,
        )
        db.add(menu)
        db.flush()

        order = order_service.create_order(
            db,
            items=[{"menu_item_id": menu.id, "quantity": 1}],
            order_type="takeaway",
            tenant_id="tenant-rounding",
            commit=False,
        )
        bill = billing_service.create_bill(
            db,
            order_id=order.id,
            tenant_id="tenant-rounding",
            commit=False,
        )

        assert calculate_tax(55.5, 5.0) == Decimal("2.78")
        assert bill.tax == Decimal("2.78")
        assert bill.total == Decimal("58.28")
        assert bill.round_off == Decimal("0.00")
    finally:
        db.close()
        engine.dispose()


@pytest.mark.parametrize(
    ("price", "expected_tax", "expected_total"),
    [
        (Decimal("12.50"), Decimal("0.63"), Decimal("13.13")),
        (Decimal("100.25"), Decimal("5.01"), Decimal("105.26")),
    ],
)
def test_bill_total_preserves_cents_after_tax(price, expected_tax, expected_total):
    engine, db = make_db()
    try:
        db.add(Restaurant(tenant_id="tenant-cents", name="Cents Kitchen", tax_percent=5))
        menu = MenuItem(tenant_id="tenant-cents", name="Meal", price=price)
        db.add(menu)
        db.flush()

        order = order_service.create_order(
            db,
            items=[{"menu_item_id": menu.id, "quantity": 1}],
            tenant_id="tenant-cents",
            commit=False,
        )
        bill = billing_service.create_bill(
            db,
            order_id=order.id,
            tenant_id="tenant-cents",
            commit=False,
        )

        assert bill.subtotal == price
        assert bill.tax == expected_tax
        assert bill.total == expected_total
        assert bill.round_off == Decimal("0.00")
    finally:
        db.close()
        engine.dispose()


def test_bill_discount_preserves_cents():
    engine, db = make_db()
    try:
        db.add(Restaurant(tenant_id="tenant-discount", name="Discount Kitchen", tax_percent=0))
        menu = MenuItem(tenant_id="tenant-discount", name="Meal", price=Decimal("100.25"))
        db.add(menu)
        db.flush()

        order = order_service.create_order(
            db,
            items=[{"menu_item_id": menu.id, "quantity": 1}],
            tenant_id="tenant-discount",
            commit=False,
        )
        bill = billing_service.create_bill(
            db,
            order_id=order.id,
            discount=Decimal("1.01"),
            tenant_id="tenant-discount",
            commit=False,
        )

        assert bill.discount == Decimal("1.01")
        assert bill.total == Decimal("99.24")
    finally:
        db.close()
        engine.dispose()


def test_partial_payment_refund_and_bill_cancellation_keep_ledger_records():
    engine, db = make_db()
    try:
        restaurant = Restaurant(tenant_id="tenant-ledger", name="Ledger", tax_percent=0)
        menu = MenuItem(tenant_id="tenant-ledger", name="Tea", price=10.5, cost_price=2)
        db.add_all([restaurant, menu])
        db.flush()
        order = order_service.create_order(
            db,
            items=[{"menu_item_id": menu.id, "quantity": 1}],
            tenant_id="tenant-ledger",
            commit=False,
        )
        bill = billing_service.create_bill(
            db,
            order.id,
            tenant_id="tenant-ledger",
            amount_paid=Decimal("5.00"),
            commit=False,
        )
        payment = payment_service.create_payment(
            db,
            order.id,
            "cash",
            Decimal("5.00"),
            tenant_id="tenant-ledger",
            commit=False,
        )
        db.commit()
        assert bill.payment_status == "partial"
        assert payment_service.balance_due(db, order.id, tenant_id="tenant-ledger") == Decimal("5.50")

        payment_service.refund_payment(
            db,
            payment.id,
            Decimal("2.25"),
            tenant_id="tenant-ledger",
        )
        assert payment_service.total_paid_for_order(db, order.id, tenant_id="tenant-ledger") == Decimal("2.75")
        assert bill.payment_status == "partial"

        payment_service.refund_payment(
            db,
            payment.id,
            Decimal("2.75"),
            tenant_id="tenant-ledger",
        )
        assert payment_service.total_paid_for_order(db, order.id, tenant_id="tenant-ledger") == Decimal("0.00")
        assert bill.payment_status == "unpaid"

        cancelled = billing_service.cancel_bill(
            db,
            bill.id,
            tenant_id="tenant-ledger",
            reason="Order cancelled",
        )
        assert cancelled.status == "cancelled"
        assert db.query(Payment).filter(Payment.order_id == order.id).count() == 3
        assert daily_sales(db, tenant_id="tenant-ledger")["total_orders"] == 0
    finally:
        db.close()
        engine.dispose()


def test_kitchen_status_transitions_are_sequential():
    engine, db = make_db()
    try:
        menu = MenuItem(tenant_id="tenant-kitchen", name="Burger", price=10)
        db.add(menu)
        db.flush()
        order = order_service.create_order(
            db,
            items=[{"menu_item_id": menu.id, "quantity": 1}],
            tenant_id="tenant-kitchen",
        )
        assert order.status == "pending"
        with pytest.raises(ValueError, match="cannot move"):
            order_service.update_status(db, order.id, "completed", tenant_id="tenant-kitchen")
        order_service.update_status(db, order.id, "preparing", tenant_id="tenant-kitchen")
        order_service.update_status(db, order.id, "ready", tenant_id="tenant-kitchen")
        order_service.update_status(db, order.id, "completed", tenant_id="tenant-kitchen")
        with pytest.raises(ValueError, match="cannot move"):
            order_service.update_status(db, order.id, "cancelled", tenant_id="tenant-kitchen")
    finally:
        db.close()
        engine.dispose()
