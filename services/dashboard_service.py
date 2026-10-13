from datetime import date, datetime, time, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.payment import Payment
from services import report_service
from models.order import Order
from models.bill import Bill
from models.menu_item import MenuItem
from models.customer import Customer
from models.inventory import InventoryItem


def get_stats(db: Session) -> dict:
    sales = report_service.dashboard_summary(db)
    
    # Missing Date ranges for Sales
    today = date.today()
    start_of_week = today - timedelta(days=today.weekday())
    start_of_month = today.replace(day=1)
    start_of_year = today.replace(month=1, day=1)
    
    def get_revenue_since(start_date: date):
        start_dt = datetime.combine(start_date, time.min)
        total = db.query(func.coalesce(func.sum(Payment.amount), 0.0)).filter(
            Payment.status == "success",
            Payment.created_at >= start_dt,
        ).scalar()
        return round(total or 0.0, 2)
    
    weekly_rev = get_revenue_since(start_of_week)
    monthly_rev = get_revenue_since(start_of_month)
    yearly_rev = get_revenue_since(start_of_year)
    
    # Order Status counts
    today_orders = db.query(Order).filter(Order.created_at >= datetime.combine(today, time.min)).count()
    pending = db.query(Order).filter(Order.status == 'pending').count()
    completed = db.query(Order).filter(Order.status == 'completed').count()
    cancelled = db.query(Order).filter(Order.status == 'cancelled').count()
    
    # Inventory counts
    low_stock = db.query(InventoryItem).filter(InventoryItem.quantity <= InventoryItem.min_stock, InventoryItem.quantity > 0).count() if hasattr(InventoryItem, 'min_stock') else 0
    out_of_stock = db.query(InventoryItem).filter(InventoryItem.quantity <= 0).count()
    
    return {
        "total_orders": db.query(Order).count(),
        "today_orders": today_orders,
        "pending_orders": pending,
        "completed_orders": completed,
        "cancelled_orders": cancelled,
        "total_bills": db.query(Bill).count(),
        "total_items": db.query(MenuItem).count(),
        "total_customers": db.query(Customer).count(),
        "total_revenue": sales["total_revenue"],
        "today_revenue": sales["today_revenue"],
        "weekly_revenue": weekly_rev,
        "monthly_revenue": monthly_rev,
        "yearly_revenue": yearly_rev,
        "today_bills": sales["today_bills"],
        "yesterday_revenue": sales["yesterday_revenue"],
        "yesterday_bills": sales["yesterday_bills"],
        "low_stock_items": low_stock,
        "out_of_stock_items": out_of_stock,
    }


def dashboard_summary(db: Session) -> dict:
    return get_stats(db)


def get_sales_details(db: Session, period: str) -> list[dict]:
    query = db.query(Bill).filter(
        Bill.payment_status == "paid",
        Bill.order_id.in_(db.query(Payment.order_id).filter(Payment.status == "success")),
    )
    today = date.today()
    if period == "today":
        start = datetime.combine(today, time.min)
        end = datetime.combine(today + timedelta(days=1), time.min)
        query = query.filter(Bill.created_at >= start, Bill.created_at < end)
    elif period == "yesterday":
        start = datetime.combine(today - timedelta(days=1), time.min)
        end = datetime.combine(today, time.min)
        query = query.filter(Bill.created_at >= start, Bill.created_at < end)

    bills = query.order_by(Bill.created_at.desc(), Bill.id.desc()).all()
    return [
        {
            "id": bill.id,
            "bill_number": bill.bill_number,
            "order_number": bill.order.order_number if bill.order else f"ORD-{bill.order_id}",
            "customer_name": bill.customer_name or "Walk-in",
            "created_at": bill.created_at.strftime("%d %b %Y, %I:%M %p") if bill.created_at else "",
            "payment_method": bill.payment_method or "Other",
            "total": bill.total,
            "items": [
                {"name": item.item_name, "quantity": item.quantity}
                for item in (bill.order.items if bill.order else [])
            ],
        }
        for bill in bills
    ]
