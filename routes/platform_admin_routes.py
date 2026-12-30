from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from config.database import get_db
from config.settings import settings
from dependencies.auth import require_super_admin
from models.audit_log import AuditLog
from models.bill import Bill
from models.order import Order
from models.restaurant import Restaurant
from models.subscription import RestaurantSubscription, SubscriptionPlan
from models.user import User
from utils.audit import log_audit
from utils.branding import restaurant_display_name
from utils.rate_limit import rate_limiter

router = APIRouter(tags=["platform-admin"])
templates = Jinja2Templates(directory="templates")


class RestaurantStatusUpdate(BaseModel):
    status: str = Field(..., description="active or suspended")
    reason: Optional[str] = None


class RestaurantSubscriptionUpdate(BaseModel):
    plan_code: str = Field(..., min_length=2, max_length=40)
    subscription_status: str = Field(default="active", max_length=30)
    extend_days: Optional[int] = Field(default=None, ge=1, le=3650)
    notes: Optional[str] = None


def _ensure_default_plans(db: Session) -> None:
    if db.query(SubscriptionPlan).count() > 0:
        return
    defaults = [
        SubscriptionPlan(
            code="free_trial",
            name="14-Day Free Trial",
            description="Full POS access during initial trial period.",
            price_monthly=0.0,
            max_staff=10,
            max_menu_items=250,
            max_tables=50,
            trial_days=14,
            is_active=True,
        ),
        SubscriptionPlan(
            code="starter",
            name="Starter Plan",
            description="Single outlet POS & thermal receipt billing.",
            price_monthly=999.0,
            max_staff=15,
            max_menu_items=500,
            max_tables=80,
            trial_days=14,
            is_active=True,
        ),
        SubscriptionPlan(
            code="growth",
            name="Growth Plan",
            description="Unlimited menu items, analytics & priority support.",
            price_monthly=2499.0,
            max_staff=50,
            max_menu_items=2000,
            max_tables=200,
            trial_days=14,
            is_active=True,
        ),
    ]
    db.add_all(defaults)
    db.commit()


@router.get("/admin", response_class=HTMLResponse, include_in_schema=False)
def platform_admin_page(
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    _ensure_default_plans(db)
    overview = api_admin_overview(admin_user=admin_user, db=db)
    restaurants = api_admin_restaurants(limit=50, offset=0, status_filter=None, search=None, admin_user=admin_user, db=db)
    logs = api_admin_audit_logs(limit=30, offset=0, admin_user=admin_user, db=db)
    return templates.TemplateResponse(
        request=request,
        name="platform_admin.html",
        context={
            "user": admin_user,
            "overview": overview,
            "restaurants": restaurants["items"],
            "audit_logs": logs["items"],
        },
    )


@router.get("/api/admin/overview")
def api_admin_overview(
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    _ensure_default_plans(db)
    total_restaurants = db.query(Restaurant).count()
    active_restaurants = db.query(Restaurant).filter(Restaurant.status == "active").count()
    suspended_restaurants = db.query(Restaurant).filter(Restaurant.status == "suspended").count()
    pending_setup = db.query(Restaurant).filter(Restaurant.setup_completed == False).count()  # noqa: E712

    total_owners = db.query(User).filter(User.role == "owner").count()
    total_staff = db.query(User).filter(User.role.in_(["manager", "cashier", "staff"])).count()
    total_bills = db.query(Bill).count()
    total_orders = db.query(Order).count()

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    plans = db.query(SubscriptionPlan).filter(SubscriptionPlan.is_active == True).all()  # noqa: E712

    return {
        "total_restaurants": total_restaurants,
        "active_restaurants": active_restaurants,
        "suspended_restaurants": suspended_restaurants,
        "pending_setup_restaurants": pending_setup,
        "total_owners": total_owners,
        "total_staff": total_staff,
        "total_orders": total_orders,
        "total_bills": total_bills,
        "platform_health": "healthy" if db_ok else "degraded",
        "database_health": "connected" if db_ok else "error",
        "rate_limiter_backend": rate_limiter.backend_name,
        "environment": settings.ENV,
        "plans": [
            {
                "code": p.code,
                "name": p.name,
                "price_monthly": p.price_monthly,
                "max_staff": p.max_staff,
                "max_menu_items": p.max_menu_items,
                "max_tables": p.max_tables,
            }
            for p in plans
        ],
    }


@router.get("/api/admin/restaurants")
def api_admin_restaurants(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Restaurant)
    if status_filter:
        q = q.filter(Restaurant.status == status_filter.strip().lower())
    if search:
        term = f"%{search.strip()}%"
        q = q.filter((Restaurant.name.ilike(term)) | (Restaurant.tenant_id.ilike(term)) | (Restaurant.email.ilike(term)))

    total = q.count()
    rows = q.order_by(Restaurant.id.desc()).offset(offset).limit(limit).all()

    items = []
    for r in rows:
        owner = db.query(User).filter(User.id == r.owner_id).first() if r.owner_id else None
        staff_cnt = db.query(User).filter(User.tenant_id == r.tenant_id, User.role != "owner").count()
        bills_cnt = db.query(Bill).filter(Bill.tenant_id == r.tenant_id).count()
        items.append(
            {
                "id": r.id,
                "tenant_id": r.tenant_id,
                "name": restaurant_display_name(r.name),
                "email": r.email,
                "phone": r.phone,
                "status": r.status,
                "setup_completed": bool(r.setup_completed),
                "setup_step": r.setup_step,
                "plan_code": r.plan_code,
                "subscription_status": r.subscription_status,
                "trial_ends_at": r.trial_ends_at.isoformat() if r.trial_ends_at else None,
                "owner_username": owner.username if owner else None,
                "owner_email": owner.email if owner else r.email,
                "staff_count": staff_cnt,
                "bill_count": bills_cnt,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )

    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.patch("/api/admin/restaurants/{restaurant_id}/status")
def api_admin_update_restaurant_status(
    restaurant_id: int,
    payload: RestaurantStatusUpdate,
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    target_status = (payload.status or "").strip().lower()
    if target_status not in ("active", "suspended"):
        raise HTTPException(status_code=400, detail="Status must be 'active' or 'suspended'")

    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
    if not rest:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    prev = rest.status
    rest.status = target_status
    rest.is_open = target_status == "active"

    # Bump token_version for all tenant users on suspension to revoke existing sessions
    if target_status == "suspended":
        for u in db.query(User).filter(User.tenant_id == rest.tenant_id).all():
            u.token_version = (getattr(u, "token_version", 1) or 1) + 1

    db.commit()
    log_audit(
        db,
        f"PLATFORM_RESTAURANT_{target_status.upper()}",
        user=admin_user,
        resource="restaurant",
        resource_id=rest.id,
        details=f"tenant={rest.tenant_id}, prev={prev}, reason={payload.reason or ''}",
        request=request,
    )
    return {
        "status": "success",
        "restaurant_id": rest.id,
        "tenant_id": rest.tenant_id,
        "restaurant_status": rest.status,
    }


@router.patch("/api/admin/restaurants/{restaurant_id}/subscription")
def api_admin_update_subscription(
    restaurant_id: int,
    payload: RestaurantSubscriptionUpdate,
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    _ensure_default_plans(db)
    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
    if not rest:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == payload.plan_code).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Subscription plan not found")

    allowed_sub_statuses = {"trial", "active", "past_due", "suspended", "cancelled"}
    sub_status = payload.subscription_status.strip().lower()
    if sub_status not in allowed_sub_statuses:
        raise HTTPException(status_code=400, detail="Invalid subscription status")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    end_dt = now + timedelta(days=payload.extend_days or plan.trial_days)

    rest.plan_code = plan.code
    rest.subscription_status = sub_status
    if sub_status == "trial":
        rest.trial_ends_at = end_dt

    sub_record = RestaurantSubscription(
        restaurant_id=rest.id,
        tenant_id=rest.tenant_id,
        plan_id=plan.id,
        plan_code=plan.code,
        status=sub_status,
        started_at=now,
        trial_ends_at=end_dt if sub_status == "trial" else rest.trial_ends_at,
        current_period_end=end_dt,
        notes=payload.notes,
    )
    db.add(sub_record)
    db.commit()

    log_audit(
        db,
        "PLATFORM_SUBSCRIPTION_UPDATED",
        user=admin_user,
        resource="restaurant",
        resource_id=rest.id,
        details=f"plan={plan.code}, status={sub_status}",
        request=request,
    )
    return {
        "status": "success",
        "restaurant_id": rest.id,
        "plan_code": rest.plan_code,
        "subscription_status": rest.subscription_status,
    }


@router.get("/api/admin/audit-logs")
def api_admin_audit_logs(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    total = q.count()
    rows = q.order_by(AuditLog.id.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": r.id,
                "tenant_id": r.tenant_id,
                "restaurant_id": r.restaurant_id,
                "username": r.username,
                "action": r.action,
                "resource": r.resource,
                "resource_id": r.resource_id,
                "details": r.details,
                "ip_address": r.ip_address,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }
