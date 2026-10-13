from datetime import datetime, date, time, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from models.bill import Bill
from models.order import Order, OrderItem
from models.payment import Payment
from models.menu_item import MenuItem
from models.category import Category


def _range(start_date, end_date):
    if not end_date:
        end_date = date.today()
    if not start_date:
        start_date = end_date - timedelta(days=30)
    s = datetime.combine(start_date, datetime.min.time())
    e = datetime.combine(end_date, datetime.max.time())
    return s, e


def _paid_bills(db: Session):
    """Bills that have been paid.

    A bill counts as paid if EITHER:
      - its own `payment_status` column says `paid`, OR
      - the order it belongs to has at least one successful payment.

    Using OR ensures revenue appears on the dashboard even when
    `bill.payment_status` was not updated (e.g. standalone payment
    API calls, partial settlements).
    """
    successful_orders = db.query(Payment.order_id).filter(Payment.status == "success")
    return db.query(Bill).filter(
        or_(
            Bill.payment_status == "paid",
            Bill.order_id.in_(successful_orders),
        )
    )


def daily_sales(db: Session, start_date=None, end_date=None) -> dict:
    s, e = _range(start_date, end_date)
    bills = _paid_bills(db).filter(Bill.created_at.between(s, e)).all()
    by_day = {}
    for b in bills:
        key = b.created_at.strftime("%Y-%m-%d")
        row = by_day.setdefault(key, {"date": key, "orders": 0, "items_sold": 0,
                                       "subtotal": 0.0, "tax": 0.0,
                                       "discount": 0.0, "total": 0.0})
        row["orders"] += 1
        row["subtotal"] += b.subtotal or 0.0
        row["tax"] += b.tax or 0.0
        row["discount"] += b.discount or 0.0
        row["total"] += b.total or 0.0

    order_ids = [b.order_id for b in bills]
    if order_ids:
        item_rows = (db.query(OrderItem.order_id,
                              func.coalesce(func.sum(OrderItem.quantity), 0))
                     .filter(OrderItem.order_id.in_(order_ids))
                     .group_by(OrderItem.order_id).all())
        qty_map = {oid: q for oid, q in item_rows}
        for b in bills:
            key = b.created_at.strftime("%Y-%m-%d")
            by_day[key]["items_sold"] += qty_map.get(b.order_id, 0)

    rows = [by_day[k] for k in sorted(by_day.keys())]
    for r in rows:
        for k in ("subtotal", "tax", "discount", "total"):
            r[k] = round(r[k], 2)

    return {
        "start_date": s.date(), "end_date": e.date(),
        "total_orders": sum(r["orders"] for r in rows),
        "total_items": sum(r["items_sold"] for r in rows),
        "total_subtotal": round(sum(r["subtotal"] for r in rows), 2),
        "total_tax": round(sum(r["tax"] for r in rows), 2),
        "total_discount": round(sum(r["discount"] for r in rows), 2),
        "total_revenue": round(sum(r["total"] for r in rows), 2),
        "rows": rows,
    }


def top_items(db: Session, start_date=None, end_date=None, limit=10):
    s, e = _range(start_date, end_date)
    rows = (db.query(OrderItem.menu_item_id, OrderItem.item_name,
                     func.coalesce(func.sum(OrderItem.quantity), 0).label("qty"),
                     func.coalesce(func.sum(OrderItem.subtotal), 0.0).label("rev"))
            .join(Order, Order.id == OrderItem.order_id)
            .filter(Order.created_at.between(s, e))
            .group_by(OrderItem.menu_item_id, OrderItem.item_name)
            .order_by(func.sum(OrderItem.quantity).desc())
            .limit(limit).all())
    return [{"menu_item_id": m, "item_name": n,
             "quantity_sold": int(q), "revenue": round(r, 2)}
            for m, n, q, r in rows]


def payment_breakdown(db: Session, start_date=None, end_date=None):
    s, e = _range(start_date, end_date)
    rows = (db.query(Payment.method,
                     func.count(Payment.id),
                     func.coalesce(func.sum(Payment.amount), 0.0))
            .filter(Payment.created_at.between(s, e), Payment.status == "success")
            .group_by(Payment.method).all())
    return [{"method": m, "count": int(c), "total": round(t, 2)}
            for m, c, t in rows]


def category_sales(db: Session, start_date=None, end_date=None):
    s, e = _range(start_date, end_date)
    rows = (
        db.query(
            Category.name,
            func.coalesce(func.sum(OrderItem.quantity), 0).label("qty"),
            func.coalesce(func.sum(OrderItem.subtotal), 0.0).label("rev"),
        )
        .join(MenuItem, MenuItem.id == OrderItem.menu_item_id)
        .join(Category, Category.id == MenuItem.category_id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.created_at.between(s, e))
        .group_by(Category.name)
        .order_by(func.sum(OrderItem.subtotal).desc())
        .all()
    )
    return [
        {"category": cat_name, "quantity_sold": int(q), "revenue": round(r, 2)}
        for cat_name, q, r in rows
    ]


def _revenue_for(db: Session, start=None, end=None) -> float:
    """Sum of successful payments in the given window (or all time if None).

    Payments are the ground truth of money received. We deliberately do
    NOT require a matching bill to exist, because payments can be created
    for orders whose bill was deleted or never generated.
    """
    q = db.query(func.coalesce(func.sum(Payment.amount), 0.0)).filter(
        Payment.status == "success"
    )
    if start is not None:
        q = q.filter(Payment.created_at >= start)
    if end is not None:
        q = q.filter(Payment.created_at < end)
    return round(q.scalar() or 0.0, 2)


def _order_count_for(db: Session, start=None, end=None) -> int:
    """Distinct orders that received a successful payment in the window."""
    q = db.query(func.count(func.distinct(Payment.order_id))).filter(
        Payment.status == "success"
    )
    if start is not None:
        q = q.filter(Payment.created_at >= start)
    if end is not None:
        q = q.filter(Payment.created_at < end)
    return int(q.scalar() or 0)


def dashboard_summary(db: Session) -> dict:
    today = date.today()
    yesterday = today - timedelta(days=1)

    t_start = datetime.combine(today, time.min)
    t_end   = datetime.combine(today + timedelta(days=1), time.min)
    y_start = datetime.combine(yesterday, time.min)
    y_end   = datetime.combine(today, time.min)

    today_rev  = _revenue_for(db, t_start, t_end)
    today_cnt  = _order_count_for(db, t_start, t_end)
    yest_rev   = _revenue_for(db, y_start, y_end)
    yest_cnt   = _order_count_for(db, y_start, y_end)
    total_rev  = _revenue_for(db)
    total_ord  = db.query(func.count(Order.id)).scalar()

    return {
        "today_revenue": today_rev,
        "today_orders": today_cnt,
        "today_bills": today_cnt,
        "yesterday_revenue": yest_rev,
        "yesterday_bills": yest_cnt,
        "total_revenue": total_rev,
        "total_orders": int(total_ord or 0),
    }


def export_daily_sales_csv(db: Session, start_date=None, end_date=None) -> str:
    data = daily_sales(db, start_date, end_date)
    lines = ["date,orders,items_sold,subtotal,tax,discount,total"]
    for r in data["rows"]:
        lines.append(f'{r["date"]},{r["orders"]},{r["items_sold"]},'
                     f'{r["subtotal"]},{r["tax"]},{r["discount"]},{r["total"]}')
    lines.append(f'TOTAL,{data["total_orders"]},{data["total_items"]},'
                 f'{data["total_subtotal"]},{data["total_tax"]},'
                 f'{data["total_discount"]},{data["total_revenue"]}')
    return "\n".join(lines)
