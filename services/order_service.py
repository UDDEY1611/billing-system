from datetime import datetime
from sqlalchemy.orm import Session
from models.order import Order
from models.order_item import OrderItem
from models.menu_item import MenuItem
from models.customer import Customer
from models.table import DiningTable
from models.inventory import InventoryItem, StockMovement
from utils.calculations import calculate_subtotal
from utils.timezone import format_local_datetime


def create_order(
    db: Session,
    customer_id=None,
    items: list[dict] = None,
    table_id=None,
    order_type="dine-in",
    created_by=None,
    notes=None,
    customer_name=None,
    customer_phone=None,
    commit: bool = True,
):
    items = items or []
    if not items:
        raise ValueError("Add at least one product to the order")

    # Handle customer creation if name or phone provided
    if not customer_id and (customer_name or customer_phone):
        cust = None
        if customer_phone:
            cust = db.query(Customer).filter(Customer.phone == customer_phone).first()
        if not cust and customer_name:
            cust = Customer(
                name=customer_name.strip(),
                phone=customer_phone.strip() if customer_phone else None,
            )
            db.add(cust)
            db.flush()
        if cust:
            customer_id = cust.id

    order = Order(
        customer_id=customer_id,
        table_id=table_id,
        order_type=order_type,
        status="pending",
        notes=notes,
        subtotal=0.0,
        total_amount=0.0,
        created_by=created_by,
    )
    db.add(order)
    db.flush()

    # Generate sequential/readable order number
    order.order_number = f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{order.id:04d}"

    total = 0.0
    for it in items:
        qty = int(it.get("quantity", 1))
        if qty <= 0:
            raise ValueError("Product quantity must be greater than zero")
        menu = db.query(MenuItem).filter(MenuItem.id == it["menu_item_id"]).first()
        if not menu or not menu.is_available:
            raise ValueError("One or more selected products are unavailable")
        sub = calculate_subtotal(menu.price, qty)
        oi = OrderItem(
            order_id=order.id,
            menu_item_id=menu.id,
            item_name=menu.name,
            quantity=qty,
            unit_price=menu.price,
            subtotal=sub,
        )
        db.add(oi)
        total += sub

        # Auto-deduct inventory if linked
        inv_items = db.query(InventoryItem).filter(InventoryItem.menu_item_id == menu.id).all()
        for inv in inv_items:
            deduct_qty = float(qty)
            inv.quantity = max(0.0, round(inv.quantity - deduct_qty, 3))
            movement = StockMovement(
                inventory_item_id=inv.id,
                movement_type="out",
                quantity=deduct_qty,
                reason=f"Order #{order.order_number}",
                reference=f"order_{order.id}",
                recorded_by=created_by,
            )
            db.add(movement)

    order.subtotal = round(total, 2)
    order.total_amount = round(total, 2)

    # If dine-in, mark table as occupied
    if table_id:
        table = db.query(DiningTable).filter(DiningTable.id == table_id).first()
        if table:
            table.status = "occupied"

    if commit:
        db.commit()
        db.refresh(order)
    else:
        db.flush()
    return order


def list_orders(db: Session, limit: int = 200, status: str | None = None):
    q = db.query(Order)
    if status:
        q = q.filter(Order.status == status)
    # Changed to asc() so the oldest/lowest queue number is handled first
    return q.order_by(Order.created_at.asc()).limit(limit).all()

def delete_order(db: Session, order_id: int):
    """Delete an order and every row that references it.

    Uses a fresh engine connection with raw SQL — the ORM session is
    never told about the Order, so SQLAlchemy cannot try to nullify
    bills.order_id (which is NOT NULL and would raise IntegrityError).
    """
    from config.database import engine
    from sqlalchemy import text as _sql

    with engine.begin() as conn:
        row = conn.execute(
            _sql("SELECT id, table_id FROM orders WHERE id = :oid"),
            {"oid": order_id},
        ).first()
        if not row:
            return False
        oid, table_id = row[0], row[1]

        conn.execute(_sql("DELETE FROM payments    WHERE order_id = :oid"), {"oid": oid})
        conn.execute(_sql("DELETE FROM bills       WHERE order_id = :oid"), {"oid": oid})
        conn.execute(_sql("DELETE FROM order_items WHERE order_id = :oid"), {"oid": oid})
        conn.execute(_sql("DELETE FROM orders      WHERE id       = :oid"), {"oid": oid})

        if table_id:
            conn.execute(
                _sql("UPDATE dining_tables SET status='free' WHERE id=:tid AND status='occupied'"),
                {"tid": table_id},
            )

    # clear any stale ORM state on the request session
    try:
        db.expunge_all()
    except Exception:
        pass
    return True


def clear_orders(db: Session):
    """Wipe every order + every child row using a fresh engine connection."""
    from config.database import engine
    from sqlalchemy import text as _sql

    with engine.begin() as conn:
        conn.execute(_sql("DELETE FROM payments"))
        conn.execute(_sql("DELETE FROM bills"))
        conn.execute(_sql("DELETE FROM order_items"))
        conn.execute(_sql("DELETE FROM orders"))
        conn.execute(_sql("UPDATE dining_tables SET status='free' WHERE status='occupied'"))

    try:
        db.expunge_all()
    except Exception:
        pass
    return True


def get_order(db: Session, order_id: int):
    return db.query(Order).filter(Order.id == order_id).first()


def update_status(db: Session, order_id: int, status: str):
    o = get_order(db, order_id)
    if o:
        o.status = status
        if status in ("completed", "cancelled") and o.table_id:
            table = db.query(DiningTable).filter(DiningTable.id == o.table_id).first()
            if table and table.status == "occupied":
                table.status = "free"
        db.commit()
        db.refresh(o)
    return o


def complete_order(db: Session, order_id: int):
    return update_status(db, order_id, "completed")


def get_kot_data(db: Session, order_id: int) -> dict:
    order = get_order(db, order_id)
    if not order:
        return {}
    return {
        "order_id": order.id,
        "order_number": order.order_number or f"ORD-{order.id}",
        "order_type": order.order_type,
        "table": order.table.table_number if order.table else "N/A",
        "customer": order.customer.name if order.customer else "Walk-in",
        "created_at": format_local_datetime(order.created_at, "%Y-%m-%d %H:%M:%S"),
        "created_at_dt": order.created_at,
        "notes": order.notes,
        "items": [
            {
                "item_name": it.item_name,
                "quantity": it.quantity,
            }
            for it in order.items
        ],
    }
