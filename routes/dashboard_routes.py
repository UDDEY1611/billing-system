from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import get_tenant_id, require_login
from models.user import User
from services import dashboard_service

router = APIRouter(tags=["dashboard"])
templates = Jinja2Templates(directory="templates")


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_login),
):
    tid = get_tenant_id(user)
    stats = dashboard_service.get_stats(db, tenant_id=tid)
    sales = dashboard_service.get_sales_details(db, "today", tenant_id=tid)
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "stats": stats,
            "user": user,
            "today_sales": sales,
        },
    )


@router.get("/api/dashboard/stats")
def api_stats(db: Session = Depends(get_db), user: User = Depends(require_login)):
    return dashboard_service.get_stats(db, tenant_id=get_tenant_id(user))


@router.get("/api/dashboard/sales")
def api_sales(period: str = "today", db: Session = Depends(get_db), user: User = Depends(require_login)):
    return dashboard_service.get_sales_details(db, period=period, tenant_id=get_tenant_id(user))


@router.get("/api/dashboard/sales/{period}")
def api_sales_by_period(period: str, db: Session = Depends(get_db), user: User = Depends(require_login)):
    return dashboard_service.get_sales_details(db, period=period, tenant_id=get_tenant_id(user))
