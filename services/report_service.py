from datetime import datetime, date, timedelta
from decimal import Decimal
from typing import Optional, Union
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.bill import Bill
from models.order import Order
from models.order_item import OrderItem
from models.payment import Payment
from utils.calculations import round_money


def _parse_date(d: Optional[Union[str, date]]) -> Optional[date]:
    if not d:
        return None
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    if isinstance(d, str):
        clean = d.strip()[:10]
        try:
            return datetime.strptime(clean, "%Y-%m-%d").date()
        except ValueError:
            return None
    return None


def _range(start_date, end_date):
    parsed_end = _parse_date(end_date) or date.today()
    parsed_start = _parse_date(start_date) or (parsed_end - timedelta(days=30))
    s = datetime.combine(parsed_start, datetime.min.time())
    e = datetime.combine(parsed_end, datetime.max.time())
    return s, e


def daily_sales(db: Session, start_date=None, end_date=None, tenant_id: str = "default") -> dict:
    s, e = _range(start_date, end_date)
    bills = (
        db.query(Bill)
        .filter(
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("paid", "partial")),
            Bill.created_at.between(s, e),
        )
        .all()
    )
    by_day = {}
    for b in bills:
        key = b.created_at.strftime("%Y-%m-%d")
        row = by_day.setdefault(
            key,
            {
                "date": key,
                "orders": 0,
                "items_sold": 0,
                "subtotal": Decimal("0.00"),
                "tax": Decimal("0.00"),
                "discount": Decimal("0.00"),
                "total": Decimal("0.00"),
            },
        )
        row["orders"] += 1
        row["subtotal"] += b.subtotal or Decimal("0.00")
        row["tax"] += b.tax or Decimal("0.00")
        row["discount"] += b.discount or Decimal("0.00")
        row["total"] += b.total or Decimal("0.00")

    order_ids = [b.order_id for b in bills]
    if order_ids:
        item_rows = (
            db.query(OrderItem.order_id, func.coalesce(func.sum(OrderItem.quantity), 0))
            .filter(OrderItem.tenant_id == tenant_id, OrderItem.order_id.in_(order_ids))
            .group_by(OrderItem.order_id)
            .all()
        )
        qty_map = {oid: q for oid, q in item_rows}
        for b in bills:
            key = b.created_at.strftime("%Y-%m-%d")
            by_day[key]["items_sold"] += qty_map.get(b.order_id, 0)

    rows = [by_day[k] for k in sorted(by_day.keys())]
    for r in rows:
        for k in ("subtotal", "tax", "discount", "total"):
            r[k] = round_money(r[k])

    total_rev = round_money(sum((r["total"] for r in rows), Decimal("0.00")))
    total_ord = sum(r["orders"] for r in rows)
    total_items = sum(r["items_sold"] for r in rows)

    return {
        "start_date": s.strftime("%Y-%m-%d"),
        "end_date": e.strftime("%Y-%m-%d"),
        "total_revenue": total_rev,
        "total_orders": total_ord,
        "total_items_sold": total_items,
        "rows": rows,
    }


def top_items(db: Session, limit: int = 10, start_date=None, end_date=None, tenant_id: str = "default"):
    s, e = _range(start_date, end_date)
    rows = (
        db.query(
            OrderItem.menu_item_id,
            OrderItem.item_name,
            func.sum(OrderItem.quantity).label("qty"),
            func.sum(OrderItem.subtotal).label("revenue"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .join(Bill, Bill.order_id == Order.id)
        .filter(
            Order.tenant_id == tenant_id,
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("paid", "partial")),
            Order.created_at.between(s, e),
        )
        .group_by(OrderItem.menu_item_id, OrderItem.item_name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(limit)
        .all()
    )
    return [{"menu_item_id": mid, "name": name, "quantity": int(q), "revenue": round_money(rev)} for mid, name, q, rev in rows]


def payment_breakdown(db: Session, start_date=None, end_date=None, tenant_id: str = "default"):
    s, e = _range(start_date, end_date)
    rows = (
        db.query(
            Payment.method,
            func.coalesce(func.sum(Payment.amount), 0.0).label("total"),
            func.count(Payment.id).label("count"),
        )
        .filter(Payment.tenant_id == tenant_id, Payment.created_at.between(s, e), Payment.status == "success")
        .group_by(Payment.method)
        .all()
    )
    return [{"method": m, "total": round_money(t), "count": int(c)} for m, t, c in rows]


def dashboard_summary(db: Session, start_date=None, end_date=None, tenant_id: str = "default"):
    today_s = datetime.combine(date.today(), datetime.min.time())
    today_e = datetime.combine(date.today(), datetime.max.time())
    today_rev = (
        db.query(func.coalesce(func.sum(Bill.total), 0.0))
        .filter(
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("paid", "partial")),
            Bill.created_at.between(today_s, today_e),
        )
        .scalar()
    )
    today_bills = (
        db.query(Bill)
        .filter(
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("paid", "partial")),
            Bill.created_at.between(today_s, today_e),
        )
        .count()
    )

    bill_query = db.query(Bill).filter(
        Bill.tenant_id == tenant_id,
        Bill.status == "active",
        Bill.payment_status.in_(("paid", "partial")),
    )
    if start_date or end_date:
        s, e = _range(start_date, end_date)
        bill_query = bill_query.filter(Bill.created_at.between(s, e))

    bills = bill_query.all()
    total_rev = round_money(sum((b.total or Decimal("0.00") for b in bills), Decimal("0.00")))
    total_bills = len(bills)
    order_ids = [b.order_id for b in bills if b.order_id is not None]
    total_items = 0
    if order_ids:
        total_items = int(
            db.query(func.coalesce(func.sum(OrderItem.quantity), 0))
            .filter(OrderItem.tenant_id == tenant_id, OrderItem.order_id.in_(order_ids))
            .scalar()
            or 0
        )
    avg_order = round_money(total_rev / total_bills) if total_bills > 0 else Decimal("0.00")

    return {
        "today_revenue": round_money(today_rev or 0.0),
        "today_bills": today_bills,
        "total_revenue": total_rev,
        "total_bills": total_bills,
        "total_orders": total_bills,
        "total_items": total_items,
        "avg_order": avg_order,
    }


def _csv_safe(val) -> str:
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def export_daily_sales_csv(db: Session, start_date=None, end_date=None, tenant_id: str = "default") -> str:
    data = daily_sales(db, start_date, end_date, tenant_id=tenant_id)
    lines = ["Date,Orders,Items Sold,Subtotal,Tax,Discount,Total"]
    for r in data["rows"]:
        lines.append(
            f"{_csv_safe(r['date'])},{r['orders']},{r['items_sold']},"
            f"{r['subtotal']},{r['tax']},{r['discount']},{r['total']}"
        )
    return "\n".join(lines)


def category_sales(db: Session, start_date=None, end_date=None, tenant_id: str = "default") -> list:
    from models.category import Category
    from models.menu_item import MenuItem
    from sqlalchemy import desc

    s, e = _range(start_date, end_date)
    q = (
        db.query(
            Category.name.label("category_name"),
            func.sum(OrderItem.quantity).label("quantity_sold"),
            func.sum(OrderItem.subtotal).label("total_sales"),
        )
        .join(MenuItem, MenuItem.category_id == Category.id)
        .join(OrderItem, OrderItem.menu_item_id == MenuItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Bill, Bill.order_id == Order.id)
        .filter(
            Order.tenant_id == tenant_id,
            Category.tenant_id == tenant_id,
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("paid", "partial")),
            Order.created_at.between(s, e),
        )
    )

    rows = q.group_by(Category.id, Category.name).order_by(desc("total_sales")).all()
    return [
        {
            "category": r.category_name,
            "quantity_sold": int(r.quantity_sold or 0),
            "total_sales": round_money(r.total_sales or 0.0),
        }
        for r in rows
    ]


def expense_summary(db: Session, start_date=None, end_date=None, tenant_id: str = "default") -> dict:
    from models.inventory import Expense

    s, e = _range(start_date, end_date)
    rows = (
        db.query(
            Expense.category,
            func.coalesce(func.sum(Expense.amount), 0.0).label("total"),
        )
        .filter(
            Expense.tenant_id == tenant_id,
            Expense.status == "posted",
            Expense.expense_date.between(s, e),
        )
        .group_by(Expense.category)
        .all()
    )
    categories = [{"category": category, "total": round_money(total)} for category, total in rows]
    total_expenses = round_money(sum(item["total"] for item in categories))
    return {
        "start_date": s.strftime("%Y-%m-%d"),
        "end_date": e.strftime("%Y-%m-%d"),
        "total_expenses": total_expenses,
        "categories": categories,
    }


def profit_estimate(db: Session, start_date=None, end_date=None, tenant_id: str = "default") -> dict:
    from models.menu_item import MenuItem

    summary = dashboard_summary(db, start_date=start_date, end_date=end_date, tenant_id=tenant_id)
    expenses = expense_summary(db, start_date=start_date, end_date=end_date, tenant_id=tenant_id)
    s, e = _range(start_date, end_date)
    cost = (
        db.query(func.coalesce(func.sum(MenuItem.cost_price * OrderItem.quantity), 0.0))
        .select_from(OrderItem)
        .join(MenuItem, MenuItem.id == OrderItem.menu_item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Bill, Bill.order_id == Order.id)
        .filter(
            Order.tenant_id == tenant_id,
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("paid", "partial")),
            Order.created_at.between(s, e),
        )
        .scalar()
        or 0.0
    )
    known_cost = round_money(cost)
    revenue = summary["total_revenue"]
    missing_cost_items = (
        db.query(func.count(OrderItem.id))
        .select_from(OrderItem)
        .join(MenuItem, MenuItem.id == OrderItem.menu_item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Bill, Bill.order_id == Order.id)
        .filter(
            Order.tenant_id == tenant_id,
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("paid", "partial")),
            Order.created_at.between(s, e),
            (MenuItem.cost_price.is_(None)) | (MenuItem.cost_price <= 0),
        )
        .scalar()
        or 0
    )
    estimate = (
        round_money(revenue - known_cost - expenses["total_expenses"])
        if not missing_cost_items
        else None
    )
    return {
        "revenue": revenue,
        "known_product_cost": known_cost,
        "expenses": expenses["total_expenses"],
        "estimated_profit": estimate,
        "profit_available": not bool(missing_cost_items),
        "missing_cost_items": int(missing_cost_items),
        "method": (
            "revenue_minus_current_menu_cost_minus_recorded_expenses"
            if not missing_cost_items
            else "unavailable_until_all_sold_items_have_cost_data"
        ),
    }
