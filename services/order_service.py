from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from sqlalchemy.orm import Session
from models.order import Order
from models.order_item import OrderItem
from models.menu_item import MenuItem
from models.customer import Customer
from models.table import DiningTable
from utils.calculations import calculate_subtotal, round_money

VALID_ORDER_TYPES = {"dine-in", "takeaway", "delivery"}
VALID_ORDER_STATUSES = {"pending", "preparing", "ready", "completed", "cancelled"}
ORDER_STATUS_TRANSITIONS = {
    "pending": {"preparing", "cancelled"},
    "preparing": {"ready", "cancelled"},
    "ready": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def generate_order_number(db: Session, tenant_id: str = "default") -> str:
    count = db.query(Order.id).filter(Order.tenant_id == tenant_id).count()
    next_num = count + 1
    date_str = _utcnow_naive().strftime("%Y%m%d")
    while db.query(Order.id).filter(
        Order.tenant_id == tenant_id,
        Order.order_number == f"ORD-{date_str}-{next_num:04d}",
    ).first():
        next_num += 1
    return f"ORD-{date_str}-{next_num:04d}"


def generate_kot_number(db: Session, tenant_id: str = "default") -> str:
    date_str = _utcnow_naive().strftime("%Y%m%d")
    count = db.query(Order.id).filter(Order.tenant_id == tenant_id, Order.kot_number.isnot(None)).count()
    next_num = count + 1
    while db.query(Order.id).filter(
        Order.tenant_id == tenant_id,
        Order.kot_number == f"KOT-{date_str}-{next_num:04d}",
    ).first():
        next_num += 1
    return f"KOT-{date_str}-{next_num:04d}"


def create_order(
    db: Session,
    customer_id: Optional[int] = None,
    items: Optional[List[dict]] = None,
    table_id: Optional[int] = None,
    order_type: str = "dine-in",
    created_by: Optional[int] = None,
    notes: Optional[str] = None,
    customer_name: Optional[str] = None,
    customer_phone: Optional[str] = None,
    tenant_id: str = "default",
    commit: bool = True,
) -> Order:
    items = items or []
    clean_order_type = (order_type or "dine-in").strip().lower()
    if clean_order_type not in VALID_ORDER_TYPES:
        raise ValueError(f"Invalid order_type '{clean_order_type}'")

    # Verify customer belongs to this tenant if customer_id provided
    if customer_id is not None:
        cust = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == tenant_id).first()
        if not cust:
            raise ValueError("Customer not found for this restaurant")

    # Verify table belongs to this tenant if table_id provided
    if table_id is not None:
        tbl = db.query(DiningTable).filter(DiningTable.id == table_id, DiningTable.tenant_id == tenant_id).first()
        if not tbl:
            raise ValueError("Dining table not found for this restaurant")

    # Auto-link or create customer within this tenant if phone is provided
    if customer_phone and not customer_id:
        phone_clean = customer_phone.strip()
        existing_cust = db.query(Customer).filter(
            Customer.phone == phone_clean,
            Customer.tenant_id == tenant_id,
        ).first()
        if existing_cust:
            customer_id = existing_cust.id
            if customer_name and not existing_cust.name:
                existing_cust.name = customer_name.strip()
        elif customer_name:
            new_cust = Customer(tenant_id=tenant_id, name=customer_name.strip(), phone=phone_clean)
            db.add(new_cust)
            db.flush()
            customer_id = new_cust.id

    order = Order(
        tenant_id=tenant_id,
        order_number=generate_order_number(db, tenant_id=tenant_id),
        kot_number=generate_kot_number(db, tenant_id=tenant_id),
        customer_id=customer_id,
        table_id=table_id,
        order_type=clean_order_type,
        status="pending",
        subtotal=0,
        tax_amount=0,
        discount=0,
        service_charge=0,
        total_amount=0,
        notes=notes,
        created_by=created_by,
        is_paid=False,
    )
    db.add(order)
    db.flush()

    total = Decimal("0.00")
    added_count = 0
    for it in items:
        menu_id = it.get("menu_item_id")
        if not menu_id:
            continue
        menu = db.query(MenuItem).filter(
            MenuItem.id == int(menu_id),
            MenuItem.tenant_id == tenant_id,
        ).first()
        if not menu:
            raise ValueError(f"Menu item #{menu_id} not found")
        qty = int(it.get("quantity", 1))
        if qty < 1 or qty > 1000:
            raise ValueError("Item quantity must be between 1 and 1000")

        unit_price = menu.price
        sub = calculate_subtotal(unit_price, qty)
        oi = OrderItem(
            tenant_id=tenant_id,
            order_id=order.id,
            menu_item_id=menu.id,
            item_name=menu.name,
            quantity=qty,
            unit_price=unit_price,
            subtotal=sub,
        )
        db.add(oi)
        total += sub
        added_count += 1

    if added_count == 0:
        raise ValueError("Order must contain at least one valid menu item")

    order.subtotal = round_money(total)
    order.total_amount = round_money(total)

    if commit:
        db.commit()
        db.refresh(order)
    else:
        db.flush()

    return order


def list_orders(db: Session, limit: int = 200, tenant_id: str = "default") -> List[Order]:
    return (
        db.query(Order)
        .filter(Order.tenant_id == tenant_id)
        .order_by(Order.id.desc())
        .limit(limit)
        .all()
    )


def get_order(db: Session, order_id: int, tenant_id: str = "default") -> Optional[Order]:
    return db.query(Order).filter(Order.id == order_id, Order.tenant_id == tenant_id).first()


def update_status(db: Session, order_id: int, status: str, tenant_id: str = "default") -> Optional[Order]:
    clean_status = (status or "").strip().lower()
    if clean_status not in VALID_ORDER_STATUSES:
        raise ValueError(f"Invalid order status '{clean_status}'")
    o = db.query(Order).filter(
        Order.id == order_id,
        Order.tenant_id == tenant_id,
    ).with_for_update().first()
    if o:
        if clean_status == o.status:
            return o
        if clean_status == "cancelled" and o.bill_id is not None:
            raise ValueError("Cancel a billed order through the bill cancellation workflow")
        if clean_status not in ORDER_STATUS_TRANSITIONS.get(o.status, set()):
            raise ValueError(f"Order cannot move from '{o.status}' to '{clean_status}'")
        o.status = clean_status
        if clean_status == "completed":
            o.completed_at = _utcnow_naive()
        db.commit()
        db.refresh(o)
    return o


def complete_order(db: Session, order_id: int, tenant_id: str = "default") -> Optional[Order]:
    return update_status(db, order_id, "completed", tenant_id=tenant_id)
