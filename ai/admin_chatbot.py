"""
Admin-Only AI Assistant Chatbot Service.

Provides natural-language business intelligence over the existing tenant-scoped
billing, sales, revenue, product, inventory, customer, payment, and invoice data.
Never executes arbitrary SQL and never invents financial figures.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from ai.inventory import low_stock_and_reorder
from config.settings import settings
from models.bill import Bill
from models.category import Category
from models.customer import Customer
from models.menu_item import MenuItem
from models.order import Order
from models.payment import Payment
from services.dashboard_service import get_stats
from services.report_service import (
    category_sales,
    daily_sales,
    dashboard_summary,
    expense_summary,
    payment_breakdown,
    top_items,
)
from utils.calculations import round_money
from utils.timezone import format_local_datetime

logger = logging.getLogger("snack_city.admin_chatbot")

SUGGESTED_QUESTIONS: List[Dict[str, str]] = [
    {"category": "Sales", "label": "Today's total sales", "prompt": "What are today's total sales?"},
    {"category": "Sales", "label": "Today vs Yesterday", "prompt": "Compare today's sales with yesterday's sales."},
    {"category": "Sales", "label": "This week's sales", "prompt": "What are this week's sales?"},
    {"category": "Revenue", "label": "Monthly revenue", "prompt": "Show monthly revenue reports."},
    {"category": "Revenue", "label": "Net revenue", "prompt": "What is the net revenue?"},
    {"category": "Products", "label": "Best-selling products", "prompt": "Identify best-selling products."},
    {"category": "Products", "label": "Low stock items", "prompt": "Which products have low stock?"},
    {"category": "Invoices", "label": "Unpaid invoices", "prompt": "Find unpaid invoices."},
    {"category": "Payments", "label": "Payment summary", "prompt": "Show payment summaries."},
    {"category": "Customers", "label": "Customer count", "prompt": "How many total customers do we have?"},
    {"category": "Analytics", "label": "Business insights", "prompt": "Provide useful business insights."},
]


def _money(val: Any) -> float:
    return float(round_money(val or 0))


def _fmt_inr(val: Any) -> str:
    return f"₹{_money(val):,.2f}"


def _mask_phone(phone: Optional[str]) -> str:
    if not phone:
        return "—"
    digits = re.sub(r"\s+", "", str(phone))
    if len(digits) <= 4:
        return "****"
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def _period_bounds(kind: str) -> Tuple[date, date, str]:
    today = date.today()
    if kind == "today":
        return today, today, f"Today ({today.isoformat()})"
    if kind == "yesterday":
        yest = today - timedelta(days=1)
        return yest, yest, f"Yesterday ({yest.isoformat()})"
    if kind == "week":
        start = today - timedelta(days=today.weekday())
        return start, today, f"This Week ({start.isoformat()} to {today.isoformat()})"
    if kind == "month":
        start = today.replace(day=1)
        return start, today, f"This Month ({start.isoformat()} to {today.isoformat()})"
    if kind == "last_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        first_prev = last_prev.replace(day=1)
        return first_prev, last_prev, f"Last Month ({first_prev.isoformat()} to {last_prev.isoformat()})"
    # Default last 30 days
    start = today - timedelta(days=29)
    return start, today, f"Last 30 Days ({start.isoformat()} to {today.isoformat()})"


def _paid_bills_in_range(db: Session, tenant_id: str, start_d: date, end_d: date) -> List[Bill]:
    s = datetime.combine(start_d, datetime.min.time())
    e = datetime.combine(end_d, datetime.max.time())
    return (
        db.query(Bill)
        .filter(
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("paid", "partial")),
            Bill.created_at.between(s, e),
        )
        .order_by(Bill.created_at.desc())
        .all()
    )


def _handle_today_sales(db: Session, tenant_id: str) -> Dict[str, Any]:
    start_d, end_d, period = _period_bounds("today")
    bills = _paid_bills_in_range(db, tenant_id, start_d, end_d)
    total = _money(sum((b.total or Decimal("0.00") for b in bills), Decimal("0.00")))
    count = len(bills)
    avg = round(total / count, 2) if count else 0.0
    pay_rows = payment_breakdown(db, start_date=start_d, end_date=end_d, tenant_id=tenant_id)

    answer = (
        f"**Today's Sales ({period})**\n"
        f"- **Total Sales:** {_fmt_inr(total)}\n"
        f"- **Paid Bills:** {count}\n"
        f"- **Average Order Value:** {_fmt_inr(avg)}"
    )
    if count == 0:
        answer += "\n\nNo paid bills have been recorded today yet."

    chart = None
    if pay_rows:
        chart = {
            "type": "doughnut",
            "title": "Today's Sales by Payment Method",
            "labels": [str(r["method"]).upper() for r in pay_rows],
            "datasets": [{"label": "Sales (₹)", "data": [_money(r["total"]) for r in pay_rows]}],
        }

    table = {
        "headers": ["Metric", "Value"],
        "rows": [
            ["Source Period", period],
            ["Total Sales", _fmt_inr(total)],
            ["Paid Bills", str(count)],
            ["Average Order Value", _fmt_inr(avg)],
        ],
    }
    return {"intent": "sales_today", "period": period, "answer": answer, "table": table, "chart": chart}


def _handle_period_sales(db: Session, tenant_id: str, kind: str) -> Dict[str, Any]:
    start_d, end_d, period = _period_bounds(kind)
    data = daily_sales(db, start_date=start_d, end_date=end_d, tenant_id=tenant_id)
    total = _money(data["total_revenue"])
    orders = int(data["total_orders"])
    items = int(data["total_items_sold"])
    avg = round(total / orders, 2) if orders else 0.0

    label = "This Week's Sales" if kind == "week" else "This Month's Sales"
    answer = (
        f"**{label} ({period})**\n"
        f"- **Total Sales:** {_fmt_inr(total)}\n"
        f"- **Total Bills:** {orders}\n"
        f"- **Items Sold:** {items}\n"
        f"- **Average Bill Value:** {_fmt_inr(avg)}"
    )
    rows = data.get("rows") or []
    chart = None
    table = None
    if rows:
        chart = {
            "type": "bar" if kind == "week" else "line",
            "title": f"Daily Sales — {period}",
            "labels": [r["date"] for r in rows],
            "datasets": [{"label": "Revenue (₹)", "data": [_money(r["total"]) for r in rows]}],
        }
        table = {
            "headers": ["Date", "Bills", "Items", "Total"],
            "rows": [[r["date"], str(r["orders"]), str(r["items_sold"]), _fmt_inr(r["total"])] for r in rows[-10:]],
        }
    return {"intent": f"sales_{kind}", "period": period, "answer": answer, "table": table, "chart": chart}


def _handle_compare_today_yesterday(db: Session, tenant_id: str) -> Dict[str, Any]:
    stats = get_stats(db, tenant_id=tenant_id)
    today_rev = _money(stats["today_revenue"])
    yest_rev = _money(stats["yesterday_revenue"])
    today_bills = int(stats["today_bills"])
    yest_bills = int(stats["yesterday_bills"])

    diff = round(today_rev - yest_rev, 2)
    if yest_rev > 0:
        pct = round((diff / yest_rev) * 100, 1)
        trend = f"{'+' if diff >= 0 else ''}{pct}% vs yesterday"
    elif today_rev > 0:
        trend = "Up from ₹0.00 yesterday"
    else:
        trend = "No sales recorded on either day"

    today_str = date.today().isoformat()
    yest_str = (date.today() - timedelta(days=1)).isoformat()
    period = f"Today ({today_str}) vs Yesterday ({yest_str})"

    answer = (
        f"**Sales Comparison ({period})**\n"
        f"- **Today ({today_str}):** {_fmt_inr(today_rev)} ({today_bills} bills)\n"
        f"- **Yesterday ({yest_str}):** {_fmt_inr(yest_rev)} ({yest_bills} bills)\n"
        f"- **Difference:** {'+' if diff >= 0 else ''}{_fmt_inr(diff)} ({trend})"
    )
    chart = {
        "type": "bar",
        "title": "Today vs Yesterday Sales",
        "labels": [f"Yesterday ({yest_str})", f"Today ({today_str})"],
        "datasets": [{"label": "Revenue (₹)", "data": [yest_rev, today_rev]}],
    }
    table = {
        "headers": ["Period", "Bills", "Revenue"],
        "rows": [
            [f"Yesterday ({yest_str})", str(yest_bills), _fmt_inr(yest_rev)],
            [f"Today ({today_str})", str(today_bills), _fmt_inr(today_rev)],
            ["Change", f"{today_bills - yest_bills:+d}", f"{'+' if diff >= 0 else ''}{_fmt_inr(diff)}"],
        ],
    }
    return {"intent": "compare_today_yesterday", "period": period, "answer": answer, "table": table, "chart": chart}


def _handle_total_revenue(db: Session, tenant_id: str) -> Dict[str, Any]:
    summary = dashboard_summary(db, tenant_id=tenant_id)
    total_rev = _money(summary["total_revenue"])
    total_bills = int(summary["total_bills"])
    avg_order = _money(summary["avg_order"])
    period = "All Time (Active Paid & Partial Bills)"
    answer = (
        f"**Total Revenue ({period})**\n"
        f"- **Gross Revenue:** {_fmt_inr(total_rev)}\n"
        f"- **Total Paid Bills:** {total_bills}\n"
        f"- **Average Order Value:** {_fmt_inr(avg_order)}"
    )
    table = {
        "headers": ["Metric", "Value"],
        "rows": [
            ["Source Period", period],
            ["Total Revenue", _fmt_inr(total_rev)],
            ["Total Paid Bills", str(total_bills)],
            ["Total Items Sold", str(summary["total_items"])],
            ["Average Order Value", _fmt_inr(avg_order)],
        ],
    }
    return {"intent": "total_revenue", "period": period, "answer": answer, "table": table, "chart": None}


def _handle_net_revenue(db: Session, tenant_id: str, query: str) -> Dict[str, Any]:
    q_lower = query.lower()
    if "month" in q_lower:
        start_d, end_d, period = _period_bounds("month")
        bills = _paid_bills_in_range(db, tenant_id, start_d, end_d)
        exp = expense_summary(db, start_date=start_d, end_date=end_d, tenant_id=tenant_id)
    elif "week" in q_lower:
        start_d, end_d, period = _period_bounds("week")
        bills = _paid_bills_in_range(db, tenant_id, start_d, end_d)
        exp = expense_summary(db, start_date=start_d, end_date=end_d, tenant_id=tenant_id)
    else:
        period = "All Time"
        bills = (
            db.query(Bill)
            .filter(Bill.tenant_id == tenant_id, Bill.status == "active", Bill.payment_status.in_(("paid", "partial")))
            .all()
        )
        exp = expense_summary(db, start_date=date(2000, 1, 1), end_date=date.today(), tenant_id=tenant_id)

    gross = _money(sum((b.total or Decimal("0.00") for b in bills), Decimal("0.00")))
    tax_total = _money(sum((b.tax or Decimal("0.00") for b in bills), Decimal("0.00")))
    discount_total = _money(sum((b.discount or Decimal("0.00") for b in bills), Decimal("0.00")))
    expenses_total = _money(exp.get("total_expenses", 0))
    net_ex_tax = round(gross - tax_total, 2)
    net_after_expenses = round(net_ex_tax - expenses_total, 2)

    answer = (
        f"**Net Revenue Breakdown ({period})**\n"
        f"- **Gross Billed Revenue:** {_fmt_inr(gross)}\n"
        f"- **Taxes Collected:** {_fmt_inr(tax_total)}\n"
        f"- **Discounts Given:** {_fmt_inr(discount_total)}\n"
        f"- **Net Revenue (Excl. Tax):** {_fmt_inr(net_ex_tax)}\n"
        f"- **Recorded Operating Expenses:** {_fmt_inr(expenses_total)}\n"
        f"- **Net After Expenses:** {_fmt_inr(net_after_expenses)}"
    )
    table = {
        "headers": ["Component", "Amount"],
        "rows": [
            ["Gross Billed Revenue", _fmt_inr(gross)],
            ["Less: Taxes Collected", _fmt_inr(tax_total)],
            ["Net Revenue (Excl. Tax)", _fmt_inr(net_ex_tax)],
            ["Less: Recorded Expenses", _fmt_inr(expenses_total)],
            ["Net After Expenses", _fmt_inr(net_after_expenses)],
        ],
    }
    return {"intent": "net_revenue", "period": period, "answer": answer, "table": table, "chart": None}


def _monthly_buckets(db: Session, tenant_id: str, months: int = 6) -> List[Dict[str, Any]]:
    today = date.today()
    buckets: List[Dict[str, Any]] = []
    y, m = today.year, today.month
    month_starts: List[Tuple[int, int]] = []
    for _ in range(months):
        month_starts.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    month_starts.reverse()

    first_date = date(month_starts[0][0], month_starts[0][1], 1)
    bills = _paid_bills_in_range(db, tenant_id, first_date, today)
    grouped: Dict[str, Dict[str, Any]] = {}
    for yr, mo in month_starts:
        key = f"{yr:04d}-{mo:02d}"
        grouped[key] = {"month": key, "label": date(yr, mo, 1).strftime("%b %Y"), "bills": 0, "revenue": 0.0}

    for b in bills:
        if not b.created_at:
            continue
        key = b.created_at.strftime("%Y-%m")
        if key in grouped:
            grouped[key]["bills"] += 1
            grouped[key]["revenue"] = round(grouped[key]["revenue"] + _money(b.total), 2)

    for key in sorted(grouped.keys()):
        row = grouped[key]
        row["avg_order"] = round(row["revenue"] / row["bills"], 2) if row["bills"] else 0.0
        buckets.append(row)
    return buckets


def _handle_monthly_revenue_report(db: Session, tenant_id: str) -> Dict[str, Any]:
    buckets = _monthly_buckets(db, tenant_id, months=6)
    period = f"{buckets[0]['month']} to {buckets[-1]['month']}"
    total_6m = round(sum(b["revenue"] for b in buckets), 2)
    total_bills = sum(b["bills"] for b in buckets)

    answer = (
        f"**Monthly Revenue Report ({period})**\n"
        f"- **6-Month Total Revenue:** {_fmt_inr(total_6m)} across {total_bills} bills\n"
        f"- **Current Month ({buckets[-1]['label']}):** {_fmt_inr(buckets[-1]['revenue'])} ({buckets[-1]['bills']} bills)"
    )
    chart = {
        "type": "bar",
        "title": "Monthly Revenue (Last 6 Months)",
        "labels": [b["label"] for b in buckets],
        "datasets": [{"label": "Revenue (₹)", "data": [b["revenue"] for b in buckets]}],
    }
    table = {
        "headers": ["Month", "Bills", "Revenue", "Avg Bill"],
        "rows": [
            [b["label"], str(b["bills"]), _fmt_inr(b["revenue"]), _fmt_inr(b["avg_order"])]
            for b in buckets
        ],
    }
    return {"intent": "monthly_revenue", "period": period, "answer": answer, "table": table, "chart": chart}


def _handle_compare_monthly_sales(db: Session, tenant_id: str) -> Dict[str, Any]:
    buckets = _monthly_buckets(db, tenant_id, months=6)
    curr = buckets[-1]
    prev = buckets[-2]
    diff = round(curr["revenue"] - prev["revenue"], 2)
    if prev["revenue"] > 0:
        pct = round((diff / prev["revenue"]) * 100, 1)
        trend = f"{'+' if diff >= 0 else ''}{pct}%"
    elif curr["revenue"] > 0:
        trend = "Up from ₹0.00"
    else:
        trend = "No sales in either month"

    period = f"{prev['label']} vs {curr['label']} (with 6-month trend)"
    answer = (
        f"**Monthly Sales Comparison ({prev['label']} vs {curr['label']})**\n"
        f"- **{curr['label']}:** {_fmt_inr(curr['revenue'])} ({curr['bills']} bills)\n"
        f"- **{prev['label']}:** {_fmt_inr(prev['revenue'])} ({prev['bills']} bills)\n"
        f"- **Month-over-Month Change:** {'+' if diff >= 0 else ''}{_fmt_inr(diff)} ({trend})"
    )
    chart = {
        "type": "line",
        "title": "Monthly Sales Comparison",
        "labels": [b["label"] for b in buckets],
        "datasets": [{"label": "Revenue (₹)", "data": [b["revenue"] for b in buckets]}],
    }
    table = {
        "headers": ["Month", "Bills", "Revenue"],
        "rows": [[b["label"], str(b["bills"]), _fmt_inr(b["revenue"])] for b in buckets],
    }
    return {"intent": "compare_monthly_sales", "period": period, "answer": answer, "table": table, "chart": chart}


def _handle_best_selling_products(db: Session, tenant_id: str, query: str) -> Dict[str, Any]:
    q_lower = query.lower()
    if "today" in q_lower:
        start_d, end_d, period = _period_bounds("today")
    elif "week" in q_lower:
        start_d, end_d, period = _period_bounds("week")
    elif "month" in q_lower:
        start_d, end_d, period = _period_bounds("month")
    else:
        start_d, end_d, period = _period_bounds("30d")

    items = top_items(db, limit=10, start_date=start_d, end_date=end_d, tenant_id=tenant_id)
    if not items:
        return {
            "intent": "best_selling_products",
            "period": period,
            "answer": f"**Best-Selling Products ({period})**\n\nNo product sales were recorded during this period.",
            "table": None,
            "chart": None,
        }

    leader = items[0]
    answer = (
        f"**Best-Selling Products ({period})**\n"
        f"- **#1 Top Product:** {leader['name']} — **{leader['quantity']} units** sold ({_fmt_inr(leader['revenue'])})\n"
        f"- Showing top {len(items)} products by units sold."
    )
    chart = {
        "type": "bar",
        "title": f"Top Selling Products ({period})",
        "labels": [i["name"] for i in items[:7]],
        "datasets": [{"label": "Units Sold", "data": [i["quantity"] for i in items[:7]]}],
    }
    table = {
        "headers": ["#", "Product", "Qty Sold", "Revenue"],
        "rows": [
            [str(idx + 1), i["name"], str(i["quantity"]), _fmt_inr(i["revenue"])]
            for idx, i in enumerate(items)
        ],
    }
    return {"intent": "best_selling_products", "period": period, "answer": answer, "table": table, "chart": chart}


def _handle_low_stock(db: Session, tenant_id: str) -> Dict[str, Any]:
    data = low_stock_and_reorder(db, tenant_id)
    items = data.get("items") or []
    period = f"Current Inventory Snapshot ({date.today().isoformat()})"
    if not items:
        return {
            "intent": "low_stock",
            "period": period,
            "answer": f"**Low Stock Check ({period})**\n\nAll inventory items are currently above their reorder levels.",
            "table": None,
            "chart": None,
        }
    answer = (
        f"**Low Stock Alert ({period})**\n"
        f"- **{len(items)} item(s)** are at or below their reorder level."
    )
    table = {
        "headers": ["Item", "In Stock", "Reorder Level", "Unit", "Suggested Reorder"],
        "rows": [
            [
                i["name"],
                str(i["quantity"]),
                str(i["reorder_level"]),
                str(i.get("unit") or "pcs"),
                str(i["suggested_reorder_quantity"]),
            ]
            for i in items
        ],
    }
    chart = {
        "type": "bar",
        "title": "Low Stock Items (Current vs Reorder Level)",
        "labels": [i["name"] for i in items[:8]],
        "datasets": [
            {"label": "Current Stock", "data": [i["quantity"] for i in items[:8]]},
            {"label": "Reorder Level", "data": [i["reorder_level"] for i in items[:8]]},
        ],
    }
    return {"intent": "low_stock", "period": period, "answer": answer, "table": table, "chart": chart}


def _handle_available_products(db: Session, tenant_id: str) -> Dict[str, Any]:
    rows = (
        db.query(MenuItem, Category.name)
        .outerjoin(Category, Category.id == MenuItem.category_id)
        .filter(MenuItem.tenant_id == tenant_id, MenuItem.is_available.is_(True))
        .order_by(MenuItem.name.asc())
        .all()
    )
    period = f"Active Menu Catalog ({date.today().isoformat()})"
    if not rows:
        return {
            "intent": "available_products",
            "period": period,
            "answer": f"**Available Products ({period})**\n\nNo available products found in the menu.",
            "table": None,
            "chart": None,
        }
    answer = f"**Available Products ({period})**\n- **{len(rows)} active product(s)** are currently available for sale."
    table = {
        "headers": ["Product", "Category", "Price", "Type"],
        "rows": [
            [
                item.name,
                cat_name or "Uncategorized",
                _fmt_inr(item.price),
                "Veg" if item.is_veg else "Non-Veg",
            ]
            for item, cat_name in rows[:25]
        ],
    }
    return {"intent": "available_products", "period": period, "answer": answer, "table": table, "chart": None}


def _handle_total_customers(db: Session, tenant_id: str) -> Dict[str, Any]:
    total = db.query(Customer).filter(Customer.tenant_id == tenant_id).count()
    month_start = datetime.combine(date.today().replace(day=1), datetime.min.time())
    new_this_month = (
        db.query(Customer)
        .filter(Customer.tenant_id == tenant_id, Customer.created_at >= month_start)
        .count()
    )
    total_spent = _money(
        db.query(func.coalesce(func.sum(Customer.total_spent), 0.0))
        .filter(Customer.tenant_id == tenant_id)
        .scalar()
    )
    period = f"All Time (as of {date.today().isoformat()})"
    answer = (
        f"**Customer Summary ({period})**\n"
        f"- **Total Registered Customers:** {total}\n"
        f"- **New Registrations This Month:** {new_this_month}\n"
        f"- **Recorded Customer Spend:** {_fmt_inr(total_spent)}"
    )
    table = {
        "headers": ["Metric", "Value"],
        "rows": [
            ["Total Customers", str(total)],
            ["New This Month", str(new_this_month)],
            ["Recorded Customer Spend", _fmt_inr(total_spent)],
        ],
    }
    return {"intent": "total_customers", "period": period, "answer": answer, "table": table, "chart": None}


def _handle_recent_customers(db: Session, tenant_id: str) -> Dict[str, Any]:
    customers = (
        db.query(Customer)
        .filter(Customer.tenant_id == tenant_id)
        .order_by(Customer.created_at.desc(), Customer.id.desc())
        .limit(10)
        .all()
    )
    period = f"Latest {len(customers)} Registrations (All Time)"
    if not customers:
        return {
            "intent": "recent_customers",
            "period": period,
            "answer": "**Recent Customer Registrations**\n\nNo customers have been registered yet.",
            "table": None,
            "chart": None,
        }
    answer = (
        f"**Recent Customer Registrations ({period})**\n"
        f"- Showing the {len(customers)} most recently registered customers (contact details masked for privacy)."
    )
    table = {
        "headers": ["Name", "Phone (Masked)", "Loyalty Pts", "Total Spent", "Registered"],
        "rows": [
            [
                c.name,
                _mask_phone(c.phone),
                str(c.loyalty_points or 0),
                _fmt_inr(c.total_spent),
                format_local_datetime(c.created_at, "%d %b %Y") if c.created_at else "—",
            ]
            for c in customers
        ],
    }
    return {"intent": "recent_customers", "period": period, "answer": answer, "table": table, "chart": None}


def _handle_pending_payments_or_unpaid(db: Session, tenant_id: str, intent_name: str = "pending_payments") -> Dict[str, Any]:
    unpaid_bills = (
        db.query(Bill)
        .filter(
            Bill.tenant_id == tenant_id,
            Bill.status == "active",
            Bill.payment_status.in_(("unpaid", "partial")),
        )
        .order_by(Bill.created_at.desc())
        .limit(20)
        .all()
    )
    total_due = _money(sum((b.total or Decimal("0.00") for b in unpaid_bills), Decimal("0.00")))
    period = f"Current Open Invoices ({date.today().isoformat()})"
    title = "Unpaid Invoices" if intent_name == "unpaid_invoices" else "Pending Payments"

    if not unpaid_bills:
        return {
            "intent": intent_name,
            "period": period,
            "answer": f"**{title} ({period})**\n\nThere are currently no unpaid or partially paid active invoices.",
            "table": None,
            "chart": None,
        }
    answer = (
        f"**{title} ({period})**\n"
        f"- **Count:** {len(unpaid_bills)} invoice(s)\n"
        f"- **Total Billed Amount:** {_fmt_inr(total_due)}"
    )
    table = {
        "headers": ["Invoice #", "Customer", "Status", "Method", "Total", "Date"],
        "rows": [
            [
                b.bill_number,
                b.customer_name or "Walk-in",
                str(b.payment_status).upper(),
                str(b.payment_method or "—").upper(),
                _fmt_inr(b.total),
                format_local_datetime(b.created_at, "%d %b %Y %I:%M %p") if b.created_at else "—",
            ]
            for b in unpaid_bills
        ],
    }
    return {"intent": intent_name, "period": period, "answer": answer, "table": table, "chart": None}


def _handle_completed_payments(db: Session, tenant_id: str) -> Dict[str, Any]:
    payments = (
        db.query(Payment)
        .filter(Payment.tenant_id == tenant_id, Payment.status == "success")
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .limit(15)
        .all()
    )
    total_all = _money(
        db.query(func.coalesce(func.sum(Payment.amount), 0.0))
        .filter(Payment.tenant_id == tenant_id, Payment.status == "success")
        .scalar()
    )
    count_all = (
        db.query(Payment)
        .filter(Payment.tenant_id == tenant_id, Payment.status == "success")
        .count()
    )
    period = f"All Time (showing latest {len(payments)} transactions)"
    if not payments:
        return {
            "intent": "completed_payments",
            "period": period,
            "answer": "**Completed Payments**\n\nNo completed payment transactions found.",
            "table": None,
            "chart": None,
        }
    answer = (
        f"**Completed Payments ({period})**\n"
        f"- **Total Completed Transactions:** {count_all}\n"
        f"- **Total Completed Volume:** {_fmt_inr(total_all)}"
    )
    table = {
        "headers": ["Payment ID", "Order ID", "Method", "Amount", "Date"],
        "rows": [
            [
                f"#{p.id}",
                f"#{p.order_id}",
                str(p.method or "cash").upper(),
                _fmt_inr(p.amount),
                format_local_datetime(p.created_at, "%d %b %Y %I:%M %p") if p.created_at else "—",
            ]
            for p in payments
        ],
    }
    return {"intent": "completed_payments", "period": period, "answer": answer, "table": table, "chart": None}


def _handle_payment_summary(db: Session, tenant_id: str, query: str) -> Dict[str, Any]:
    q_lower = query.lower()
    if "today" in q_lower:
        start_d, end_d, period = _period_bounds("today")
    elif "week" in q_lower:
        start_d, end_d, period = _period_bounds("week")
    elif "month" in q_lower:
        start_d, end_d, period = _period_bounds("month")
    else:
        start_d, end_d, period = _period_bounds("30d")

    rows = payment_breakdown(db, start_date=start_d, end_date=end_d, tenant_id=tenant_id)
    if not rows:
        return {
            "intent": "payment_summary",
            "period": period,
            "answer": f"**Payment Summary ({period})**\n\nNo completed payments found in this period.",
            "table": None,
            "chart": None,
        }
    total = round(sum(_money(r["total"]) for r in rows), 2)
    total_cnt = sum(int(r["count"]) for r in rows)
    answer = (
        f"**Payment Summary ({period})**\n"
        f"- **Total Collected:** {_fmt_inr(total)} across {total_cnt} transaction(s)."
    )
    chart = {
        "type": "doughnut",
        "title": f"Payment Methods ({period})",
        "labels": [str(r["method"]).upper() for r in rows],
        "datasets": [{"label": "Amount (₹)", "data": [_money(r["total"]) for r in rows]}],
    }
    table = {
        "headers": ["Method", "Transactions", "Total Amount", "Share"],
        "rows": [
            [
                str(r["method"]).upper(),
                str(r["count"]),
                _fmt_inr(r["total"]),
                f"{round((_money(r['total']) / total) * 100, 1) if total else 0}%",
            ]
            for r in rows
        ],
    }
    return {"intent": "payment_summary", "period": period, "answer": answer, "table": table, "chart": chart}


def _handle_invoice_search(db: Session, tenant_id: str, query: str) -> Dict[str, Any]:
    # Extract candidate invoice token (e.g., INV-123, BILL-2026-001, A-1, #42, or digits)
    match = re.search(r"(?:invoice|bill)\s*(?:no\.?|number|#|:)?\s*([A-Za-z0-9\-_]+)", query, re.IGNORECASE)
    token = match.group(1).strip() if match else ""
    if not token or token.lower() in {"by", "number", "no", "search", "find", "for", "with"}:
        # Fallback: look for any code-like token with digits
        code_match = re.search(r"\b([A-Za-z]*-?\d+[A-Za-z0-9\-]*)\b", query)
        token = code_match.group(1).strip() if code_match else ""

    if not token:
        recent = (
            db.query(Bill)
            .filter(Bill.tenant_id == tenant_id)
            .order_by(Bill.id.desc())
            .limit(5)
            .all()
        )
        sample = ", ".join(b.bill_number for b in recent) if recent else "none yet"
        return {
            "intent": "invoice_search",
            "period": "All Time",
            "answer": (
                "Please provide an invoice or bill number to search (for example: `Search invoice BILL-001`).\n"
                f"Recent invoice numbers: {sample}"
            ),
            "table": None,
            "chart": None,
        }

    bills = (
        db.query(Bill)
        .filter(Bill.tenant_id == tenant_id, Bill.bill_number.ilike(f"%{token}%"))
        .order_by(Bill.id.desc())
        .limit(10)
        .all()
    )
    period = f"All Time (search: '{token}')"
    if not bills:
        return {
            "intent": "invoice_search",
            "period": period,
            "answer": f"No invoices found matching `{token}`.",
            "table": None,
            "chart": None,
        }
    answer = f"**Invoice Search Results for `{token}` ({len(bills)} match{'es' if len(bills) != 1 else ''})**"
    table = {
        "headers": ["Invoice #", "Customer", "Payment", "Status", "Total", "Date"],
        "rows": [
            [
                b.bill_number,
                b.customer_name or "Walk-in",
                f"{str(b.payment_method or 'cash').upper()} ({b.payment_status})",
                str(b.status).upper(),
                _fmt_inr(b.total),
                format_local_datetime(b.created_at, "%d %b %Y %I:%M %p") if b.created_at else "—",
            ]
            for b in bills
        ],
    }
    return {"intent": "invoice_search", "period": period, "answer": answer, "table": table, "chart": None}


def _handle_recent_invoices(db: Session, tenant_id: str) -> Dict[str, Any]:
    bills = (
        db.query(Bill)
        .filter(Bill.tenant_id == tenant_id)
        .order_by(Bill.created_at.desc(), Bill.id.desc())
        .limit(10)
        .all()
    )
    period = f"Latest {len(bills)} Invoices (All Time)"
    if not bills:
        return {
            "intent": "recent_invoices",
            "period": period,
            "answer": "**Recent Invoices**\n\nNo invoices have been generated yet.",
            "table": None,
            "chart": None,
        }
    answer = f"**Recent Invoices ({period})**"
    table = {
        "headers": ["Invoice #", "Customer", "Method", "Payment Status", "Total", "Date"],
        "rows": [
            [
                b.bill_number,
                b.customer_name or "Walk-in",
                str(b.payment_method or "cash").upper(),
                str(b.payment_status or "paid").upper(),
                _fmt_inr(b.total),
                format_local_datetime(b.created_at, "%d %b %Y %I:%M %p") if b.created_at else "—",
            ]
            for b in bills
        ],
    }
    return {"intent": "recent_invoices", "period": period, "answer": answer, "table": table, "chart": None}


def _handle_business_insights(db: Session, tenant_id: str) -> Dict[str, Any]:
    stats = get_stats(db, tenant_id=tenant_id)
    start_30, end_30, period_30 = _period_bounds("30d")
    top = top_items(db, limit=3, start_date=start_30, end_date=end_30, tenant_id=tenant_id)
    cats = category_sales(db, start_date=start_30, end_date=end_30, tenant_id=tenant_id)
    low_stock = low_stock_and_reorder(db, tenant_id)
    unpaid_cnt = (
        db.query(Bill)
        .filter(Bill.tenant_id == tenant_id, Bill.status == "active", Bill.payment_status.in_(("unpaid", "partial")))
        .count()
    )

    today_rev = _money(stats["today_revenue"])
    yest_rev = _money(stats["yesterday_revenue"])
    insights: List[str] = []

    if today_rev > yest_rev:
        insights.append(f"Today's sales ({_fmt_inr(today_rev)}) are ahead of yesterday ({_fmt_inr(yest_rev)}).")
    elif yest_rev > 0 and today_rev < yest_rev:
        insights.append(f"Today's sales ({_fmt_inr(today_rev)}) are currently below yesterday ({_fmt_inr(yest_rev)}).")
    else:
        insights.append(f"Today's sales stand at {_fmt_inr(today_rev)} across {stats['today_bills']} paid bill(s).")

    if top:
        insights.append(f"Top-performing item (30d): **{top[0]['name']}** ({top[0]['quantity']} units, {_fmt_inr(top[0]['revenue'])}).")
    if cats:
        insights.append(f"Leading category (30d): **{cats[0]['category']}** ({_fmt_inr(cats[0]['total_sales'])}).")

    low_cnt = int(low_stock.get("low_stock_count", 0))
    if low_cnt > 0:
        names = ", ".join(i["name"] for i in low_stock["items"][:3])
        insights.append(f"**Restock needed:** {low_cnt} inventory item(s) at or below reorder level ({names}).")
    else:
        insights.append("Inventory health is good — no items below reorder level.")

    if unpaid_cnt > 0:
        insights.append(f"**Action item:** {unpaid_cnt} unpaid/partial invoice(s) need follow-up.")

    period = f"Today ({date.today().isoformat()}) + {period_30}"
    answer = "**Executive Business Insights**\n" + "\n".join(f"- {line}" for line in insights)
    table = {
        "headers": ["KPI", "Value"],
        "rows": [
            ["Today's Sales", _fmt_inr(today_rev)],
            ["Yesterday's Sales", _fmt_inr(yest_rev)],
            ["All-Time Revenue", _fmt_inr(stats["total_revenue"])],
            ["Total Customers", str(stats["total_customers"])],
            ["Low Stock Alerts", str(low_cnt)],
            ["Unpaid Invoices", str(unpaid_cnt)],
        ],
    }
    return {"intent": "business_insights", "period": period, "answer": answer, "table": table, "chart": None}


def _optional_llm_polish(question: str, result: Dict[str, Any]) -> str:
    """
    If GEMINI_API_KEY is configured on the server, use Gemini to produce a concise,
    executive natural-language summary strictly grounded on the verified database result.
    Falls back to the deterministic answer on any error or when unconfigured.
    """
    api_key = (getattr(settings, "GEMINI_API_KEY", "") or "").strip()
    if not api_key:
        return result["answer"]

    model = (getattr(settings, "AI_MODEL", "") or "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    system_prompt = (
        "You are an Admin Business Assistant for a Restaurant POS & Billing System. "
        "Rewrite the verified database summary below to directly answer the admin's question. "
        "CRITICAL RULES: Use ONLY the exact numbers, dates, and facts provided in the JSON payload. "
        "Never invent, estimate, or alter any number. Always state the source period clearly. Keep it concise."
    )
    payload_text = json.dumps(
        {
            "period": result.get("period"),
            "deterministic_summary": result.get("answer"),
            "table": result.get("table"),
        },
        ensure_ascii=False,
    )
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(
                url,
                json={
                    "contents": [
                        {
                            "role": "user",
                            "parts": [{"text": f"{system_prompt}\n\nQuestion: {question}\n\nVerified Data:\n{payload_text}"}],
                        }
                    ],
                    "generationConfig": {"temperature": 0.1, "maxOutputTokens": 450},
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                    .strip()
                )
                if text:
                    return text
    except Exception as exc:
        logger.warning("Optional Gemini API polish skipped: %s", exc)
    return result["answer"]


def answer_admin_query(db: Session, tenant_id: str, question: str) -> Dict[str, Any]:
    """Route an admin's natural-language question to verified database analytics."""
    q = (question or "").strip()
    ql = q.lower()

    if not q:
        return {
            "intent": "empty",
            "period": "N/A",
            "answer": "Please enter a question about sales, revenue, products, customers, payments, invoices, or analytics.",
            "table": None,
            "chart": None,
        }

    # 1. Invoice / Bill search & listing
    if any(k in ql for k in ("unpaid invoice", "unpaid bill", "pending invoice", "due invoice")):
        res = _handle_pending_payments_or_unpaid(db, tenant_id, intent_name="unpaid_invoices")
    elif ("search" in ql or "find" in ql or "lookup" in ql or "show" in ql) and (
        "invoice" in ql or "bill" in ql
    ) and (
        "number" in ql or "#" in ql or re.search(r"\b[A-Za-z]*-\d+\b|\b\d{2,}\b", ql)
    ):
        res = _handle_invoice_search(db, tenant_id, q)
    elif "recent" in ql and ("invoice" in ql or "bill" in ql):
        res = _handle_recent_invoices(db, tenant_id)
    elif "invoice" in ql and not any(k in ql for k in ("unpaid", "recent", "search")):
        res = _handle_invoice_search(db, tenant_id, q)

    # 2. Payments
    elif "pending payment" in ql or "unpaid payment" in ql or "due payment" in ql:
        res = _handle_pending_payments_or_unpaid(db, tenant_id, intent_name="pending_payments")
    elif "completed payment" in ql or "successful payment" in ql or "paid payment" in ql:
        res = _handle_completed_payments(db, tenant_id)
    elif "payment" in ql and any(k in ql for k in ("summary", "summaries", "breakdown", "method", "upi", "cash", "card")):
        res = _handle_payment_summary(db, tenant_id, q)
    elif "payment" in ql:
        res = _handle_payment_summary(db, tenant_id, q)

    # 3. Customers
    elif "customer" in ql and any(k in ql for k in ("recent", "new", "latest", "registration", "registered")):
        res = _handle_recent_customers(db, tenant_id)
    elif "customer" in ql:
        res = _handle_total_customers(db, tenant_id)

    # 4. Products & Inventory
    elif any(k in ql for k in ("low stock", "out of stock", "reorder", "shortage", "inventory")):
        res = _handle_low_stock(db, tenant_id)
    elif any(k in ql for k in ("available product", "available item", "menu item", "show product", "list product")):
        res = _handle_available_products(db, tenant_id)
    elif any(k in ql for k in ("sell the most", "sells the most", "sold the most", "best selling", "best-selling", "top selling", "top product", "top item", "most popular", "most sold", "highest selling")):
        res = _handle_best_selling_products(db, tenant_id, q)

    # 5. Comparisons & Monthly Reports
    elif ("compare" in ql or "vs" in ql or "versus" in ql) and "yesterday" in ql:
        res = _handle_compare_today_yesterday(db, tenant_id)
    elif ("compare" in ql or "vs" in ql or "versus" in ql) and "month" in ql:
        res = _handle_compare_monthly_sales(db, tenant_id)
    elif "monthly" in ql and any(k in ql for k in ("revenue", "report", "sales")):
        res = _handle_monthly_revenue_report(db, tenant_id)

    # 6. Revenue
    elif "net revenue" in ql or "profit" in ql:
        res = _handle_net_revenue(db, tenant_id, q)
    elif "total revenue" in ql or ("revenue" in ql and "today" not in ql and "week" not in ql and "month" not in ql):
        res = _handle_total_revenue(db, tenant_id)

    # 7. Sales by period
    elif "today" in ql and ("sale" in ql or "revenue" in ql):
        res = _handle_today_sales(db, tenant_id)
    elif "week" in ql and ("sale" in ql or "revenue" in ql):
        res = _handle_period_sales(db, tenant_id, "week")
    elif "month" in ql and ("sale" in ql or "revenue" in ql):
        res = _handle_period_sales(db, tenant_id, "month")

    # 8. Insights / Analytics fallback
    elif any(k in ql for k in ("insight", "analytics", "recommend", "overview", "summary", "how is business", "help")):
        res = _handle_business_insights(db, tenant_id)
    else:
        res = {
            "intent": "fallback",
            "period": f"As of {date.today().isoformat()}",
            "answer": (
                "I can help you analyze **Sales**, **Revenue**, **Products & Stock**, **Customers**, "
                "**Payments**, **Invoices**, and **Business Analytics**.\n\n"
                "Try one of the suggested questions below or ask something like:\n"
                "- *What are today's total sales?*\n"
                "- *Compare today's sales with yesterday's sales.*\n"
                "- *Show monthly revenue reports.*\n"
                "- *Which products have low stock?*\n"
                "- *Search invoice BILL-001*"
            ),
            "table": None,
            "chart": None,
        }

    res["answer"] = _optional_llm_polish(q, res)
    return res
