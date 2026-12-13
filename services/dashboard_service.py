from datetime import datetime, date, timedelta
from typing import List
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.order import Order
from models.bill import Bill
from utils.calculations import round_money
from models.menu_item import MenuItem
from models.customer import Customer
from utils.timezone import format_local_datetime


def get_stats(db: Session, tenant_id: str = "default") -> dict:
    today_start = datetime.combine(date.today(), datetime.min.time())
    today_end = datetime.combine(date.today(), datetime.max.time())
    yesterday_date = date.today() - timedelta(days=1)
    yest_start = datetime.combine(yesterday_date, datetime.min.time())
    yest_end = datetime.combine(yesterday_date, datetime.max.time())

    total_sales = (
        db.query(func.coalesce(func.sum(Bill.total), 0.0))
        .filter(Bill.tenant_id == tenant_id, Bill.status == "active", Bill.payment_status.in_(("paid", "partial")))
        .scalar()
        or 0.0
    )
    today_sales = (
        db.query(func.coalesce(func.sum(Bill.total), 0.0))
        .filter(Bill.tenant_id == tenant_id, Bill.status == "active", Bill.payment_status.in_(("paid", "partial")), Bill.created_at.between(today_start, today_end))
        .scalar()
        or 0.0
    )
    today_bills_cnt = (
        db.query(Bill)
        .filter(Bill.tenant_id == tenant_id, Bill.status == "active", Bill.payment_status.in_(("paid", "partial")), Bill.created_at.between(today_start, today_end))
        .count()
    )

    yest_sales = (
        db.query(func.coalesce(func.sum(Bill.total), 0.0))
        .filter(Bill.tenant_id == tenant_id, Bill.status == "active", Bill.payment_status.in_(("paid", "partial")), Bill.created_at.between(yest_start, yest_end))
        .scalar()
        or 0.0
    )
    yest_bills_cnt = (
        db.query(Bill)
        .filter(Bill.tenant_id == tenant_id, Bill.status == "active", Bill.payment_status.in_(("paid", "partial")), Bill.created_at.between(yest_start, yest_end))
        .count()
    )

    return {
        "total_orders": db.query(Order).filter(Order.tenant_id == tenant_id).count(),
        "total_bills": db.query(Bill).filter(Bill.tenant_id == tenant_id).count(),
        "total_items": db.query(MenuItem).filter(MenuItem.tenant_id == tenant_id, MenuItem.is_available == True).count(),
        "total_customers": db.query(Customer).filter(Customer.tenant_id == tenant_id).count(),
        "total_revenue": round_money(total_sales),
        "today_revenue": round_money(today_sales),
        "today_bills": today_bills_cnt,
        "yesterday_revenue": round_money(yest_sales),
        "yesterday_bills": yest_bills_cnt,
    }


def dashboard_summary(db: Session, tenant_id: str = "default") -> dict:
    return get_stats(db, tenant_id=tenant_id)


def get_sales_details(db: Session, period: str = "today", tenant_id: str = "default") -> List[dict]:
    """Retrieve detailed paid bill items for dashboard reporting within a tenant."""
    q = db.query(Bill).filter(
        Bill.tenant_id == tenant_id,
        Bill.status == "active",
        Bill.payment_status.in_(("paid", "partial")),
    )
    clean_period = (period or "today").strip().lower()
    if clean_period == "today":
        today_start = datetime.combine(date.today(), datetime.min.time())
        today_end = datetime.combine(date.today(), datetime.max.time())
        q = q.filter(Bill.created_at.between(today_start, today_end))
    elif clean_period == "yesterday":
        yest = date.today() - timedelta(days=1)
        yest_start = datetime.combine(yest, datetime.min.time())
        yest_end = datetime.combine(yest, datetime.max.time())
        q = q.filter(Bill.created_at.between(yest_start, yest_end))

    bills = q.order_by(Bill.id.desc()).all()
    results = []
    for b in bills:
        order = b.order
        items_list = []
        if order and order.items:
            for oi in order.items:
                items_list.append({"name": oi.item_name, "quantity": oi.quantity})
        cust_name = b.customer_name or (order.customer.name if order and order.customer else None) or "Walk-in"
        results.append({
            "bill_id": b.id,
            "bill_number": b.bill_number,
            "order_id": b.order_id,
            "order_number": order.order_number if order else f"ORD-{b.order_id}",
            "customer_name": cust_name,
            "payment_method": (b.payment_method or "cash").upper(),
            "total": b.total,
            "created_at": format_local_datetime(b.created_at, "%d %b %Y, %I:%M %p") if b.created_at else "",
            "items": items_list,
        })
    return results
