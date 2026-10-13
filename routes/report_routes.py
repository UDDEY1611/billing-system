from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import require_login
from services import report_service

router = APIRouter(prefix="/reports", tags=["reports"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def reports_page(
    request: Request,
    db: Session = Depends(get_db),
    user: dict = Depends(require_login),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    daily = report_service.daily_sales(db, start_date, end_date)
    top = report_service.top_items(db, start_date, end_date)
    payments = report_service.payment_breakdown(db, start_date, end_date)
    # Compute real per-period stats from the range
    total_rev = daily.get("total_revenue", 0)
    total_ord = daily.get("total_orders", 0)
    total_items = daily.get("total_items", 0)
    avg_order = round(total_rev / total_ord, 2) if total_ord else 0.0

    summary = {
        "total_revenue": total_rev,
        "total_orders": total_ord,
        "total_items": total_items,
        "avg_order": avg_order,
        "days_in_range": len(daily.get("rows", [])),
    }
    return templates.TemplateResponse(
        request=request,
        name="reports.html",
        context={
            "daily": daily,
            "top_items": top,
            "payments": payments,
            "summary": summary,
            "user": user,
            "start_date": start_date,
            "end_date": end_date,
        },
    )


@router.get("/api/summary")
def api_summary(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    return report_service.daily_sales(db, start_date, end_date)


@router.get("/api/daily-sales")
def api_daily(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    return report_service.daily_sales(db, start_date, end_date)


@router.get("/api/top-items")
def api_top(
    limit: int = 10,
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    return report_service.top_items(db, start_date, end_date, limit=limit)


@router.get("/api/payment-breakdown")
def api_payments(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    return report_service.payment_breakdown(db, start_date, end_date)


@router.get("/api/category-sales")
def api_categories(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    return report_service.category_sales(db, start_date, end_date)


@router.get("/export/daily-sales.csv", response_class=PlainTextResponse)
def export_csv(
    db: Session = Depends(get_db),
    user: dict = Depends(require_login),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    csv_data = report_service.export_daily_sales_csv(db, start_date, end_date)
    return PlainTextResponse(
        csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="daily_sales.csv"'},
    )
