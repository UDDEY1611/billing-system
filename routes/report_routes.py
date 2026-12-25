from typing import Optional
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_work_role
from models.user import User
from services import report_service

router = APIRouter(prefix="/reports", tags=["reports"])
templates = Jinja2Templates(directory="templates")


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def reports_page(
    request: Request,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    daily = report_service.daily_sales(db, start_date=start_date, end_date=end_date, tenant_id=tid)
    top = report_service.top_items(db, start_date=start_date, end_date=end_date, tenant_id=tid)
    payments = report_service.payment_breakdown(db, start_date=start_date, end_date=end_date, tenant_id=tid)
    categories = report_service.category_sales(db, start_date=start_date, end_date=end_date, tenant_id=tid)
    expenses = report_service.expense_summary(db, start_date=start_date, end_date=end_date, tenant_id=tid)
    profit = report_service.profit_estimate(db, start_date=start_date, end_date=end_date, tenant_id=tid)
    summary = report_service.dashboard_summary(db, start_date=start_date, end_date=end_date, tenant_id=tid)
    return templates.TemplateResponse(
        request=request,
        name="reports.html",
        context={
            "daily": daily,
            "top": top,
            "payments": payments,
            "categories": categories,
            "expenses": expenses,
            "profit": profit,
            "summary": summary,
            "user": user,
            "start_date": start_date or "",
            "end_date": end_date or "",
        },
    )


@router.get("/api/summary")
def api_summary(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return report_service.dashboard_summary(db, start_date=start_date, end_date=end_date, tenant_id=get_tenant_id(user))


@router.get("/api/daily-sales")
def api_daily(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return report_service.daily_sales(db, start_date=start_date, end_date=end_date, tenant_id=get_tenant_id(user))


@router.get("/api/top-items")
def api_top(
    limit: int = 10,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return report_service.top_items(db, limit=limit, start_date=start_date, end_date=end_date, tenant_id=get_tenant_id(user))


@router.get("/api/payment-breakdown")
def api_payments(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return report_service.payment_breakdown(db, start_date=start_date, end_date=end_date, tenant_id=get_tenant_id(user))


@router.get("/api/category-sales")
def api_category_sales(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return report_service.category_sales(db, start_date=start_date, end_date=end_date, tenant_id=get_tenant_id(user))


@router.get("/export/daily-sales.csv", response_class=PlainTextResponse)
def export_csv(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    csv_data = report_service.export_daily_sales_csv(db, start_date=start_date, end_date=end_date, tenant_id=get_tenant_id(user))
    return PlainTextResponse(
        csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="daily_sales.csv"'},
    )


@router.get("/api/expenses")
def api_expenses(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return report_service.expense_summary(db, start_date=start_date, end_date=end_date, tenant_id=get_tenant_id(user))


@router.get("/api/profit")
def api_profit(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return report_service.profit_estimate(db, start_date=start_date, end_date=end_date, tenant_id=get_tenant_id(user))
