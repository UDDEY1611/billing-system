
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login
from models.user import User
from models.approval import ApprovalRequest
from routes.approval_routes import _serialize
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

    pending_approvals = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.tenant_id == tid,
            ApprovalRequest.status == "pending",
        )
        .count()
        if (user.role or "").lower() in ("owner", "admin")
        else 0
    )

    pending_requests = []
    if (user.role or "").lower() in ("owner", "admin"):
        rows = (
            db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.tenant_id == tid,
                ApprovalRequest.status == "pending",
            )
            .order_by(
                ApprovalRequest.created_at.asc(),
                ApprovalRequest.id.asc(),
            )
            .limit(20)
            .all()
        )
        pending_requests = [_serialize(row) for row in rows]

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "stats": stats,
            "user": user,
            "today_sales": sales,
            "pending_approvals": pending_approvals,
            "pending_approval_requests": pending_requests,
        },
    )


@router.get("/api/dashboard/stats")
def api_stats(
    db: Session = Depends(get_db),
    user: User = Depends(require_login),
):
    return dashboard_service.get_stats(db, tenant_id=get_tenant_id(user))


@router.get("/api/dashboard/sales")
def api_sales(
    period: str = "today",
    db: Session = Depends(get_db),
    user: User = Depends(require_login),
):
    return dashboard_service.get_sales_details(
        db, period=period, tenant_id=get_tenant_id(user)
    )


@router.get("/api/dashboard/sales/{period}")
def api_sales_by_period(
    period: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_login),
):
    return dashboard_service.get_sales_details(
        db, period=period, tenant_id=get_tenant_id(user)
    )
