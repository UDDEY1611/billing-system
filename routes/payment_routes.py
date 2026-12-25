from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.user import User
from models.order import Order
from services import payment_service
from schemas.payment import PaymentCreate, RefundCreate
from utils.audit import log_audit
from utils.timezone import to_local_datetime

router = APIRouter(prefix="/payments", tags=["payments"])
templates = Jinja2Templates(directory="templates")


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def payments_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    payments = payment_service.list_payments(db, limit=100, tenant_id=tid)
    for p in payments:
        p.created_at = to_local_datetime(p.created_at)
    by_method = payment_service.payments_by_method(db, tenant_id=tid)
    return templates.TemplateResponse(
        request=request,
        name="payments.html",
        context={
            "payments": payments,
            "by_method": by_method,
            "user": user,
        },
    )


@router.get("/api")
def api_list(
    order_id: Optional[int] = None,
    method: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return payment_service.list_payments(db, order_id=order_id, method=method, tenant_id=get_tenant_id(user))


@router.get("/api/order/{order_id}/summary")
def api_summary(order_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    try:
        return payment_service.order_payment_summary(db, order_id, tenant_id=get_tenant_id(user))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/by-method")
def api_by_method(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    return payment_service.payments_by_method(db, tenant_id=get_tenant_id(user))


@router.post("/api")
def api_create(
    payload: PaymentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("admin", "manager", "cashier", "owner")),
):
    tid = get_tenant_id(user)
    order = db.query(Order).filter(Order.id == payload.order_id, Order.tenant_id == tid).first()
    if not order or not order.bill_id or order.handover_status != "billed":
        raise HTTPException(status_code=409, detail="Payments can be recorded only against a cashier-created bill")
    try:
        user_id = getattr(user, "id", None) if not isinstance(user, dict) else user.get("id")
        return payment_service.create_payment(
            db,
            payload.order_id,
            payload.method,
            payload.amount,
            payload.reference,
            payload.notes,
            user_id,
            tenant_id=tid,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/{payment_id}/refund")
def api_refund(
    payment_id: int,
    payload: RefundCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    try:
        user_id = getattr(user, "id", None) if not isinstance(user, dict) else user.get("id")
        refund = payment_service.refund_payment(
            db, payment_id, payload.amount, payload.reason, user_id, tenant_id=tid
        )
        log_audit(db, "PAYMENT_REFUNDED", user=user, resource="payment", resource_id=payment_id, details=f"amount={refund.amount}", request=request)
        return refund
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/{payment_id}")
def api_delete_payment(
    payment_id: int,
    request: Request,
    reason: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "owner")),
):
    tid = get_tenant_id(user)
    try:
        ok = payment_service.delete_payment(db, payment_id, tenant_id=tid, reason=reason)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="Payment not found")
    log_audit(db, "PAYMENT_VOIDED", user=user, resource="payment", resource_id=payment_id, details=reason, request=request)
    return {"status": "success", "success": True, "message": f"Payment #{payment_id} voided; record retained"}
