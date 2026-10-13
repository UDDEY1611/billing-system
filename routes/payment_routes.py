from fastapi import APIRouter, Depends, Request, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import payment_service
from schemas.payment import PaymentCreate, RefundCreate

router = APIRouter(prefix="/payments", tags=["payments"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def payments_page(request: Request, db: Session = Depends(get_db),
                  user: dict = Depends(require_login)):
    payments = payment_service.list_payments(db, limit=100)
    by_method = payment_service.payments_by_method(db)
    return templates.TemplateResponse(
        request=request,
        name="payments.html",
        context={"payments": payments, "by_method": by_method, "user": user},
    )


@router.get("/api")
def api_list(order_id: int | None = None, method: str | None = None,
             db: Session = Depends(get_db)):
    return payment_service.list_payments(db, order_id=order_id, method=method)


@router.get("/api/order/{order_id}/summary")
def api_summary(order_id: int, db: Session = Depends(get_db)):
    try:
        return payment_service.order_payment_summary(db, order_id)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.get("/api/by-method")
def api_by_method(db: Session = Depends(get_db)):
    return payment_service.payments_by_method(db)


@router.post("/api", dependencies=[Depends(require_role("admin", "manager", "cashier"))])
def api_create(payload: PaymentCreate, db: Session = Depends(get_db),
               user: dict = Depends(require_login)):
    try:
        return payment_service.create_payment(db, payload.order_id, payload.method,
                                               payload.amount, payload.reference,
                                               payload.notes, user.get("id"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/api/{payment_id}/refund",
             dependencies=[Depends(require_role("admin", "manager"))])
def api_refund(payment_id: int, payload: RefundCreate,
               db: Session = Depends(get_db), user: dict = Depends(require_login)):
    try:
        return payment_service.refund_payment(db, payment_id, payload.amount,
                                               payload.reason, user.get("id"))
    except ValueError as e:
        raise HTTPException(400, str(e))

@router.delete("/api/{payment_id}")
def api_delete_payment(payment_id: int, db: Session = Depends(get_db), user: dict = Depends(require_login)):
    try:
        success = payment_service.delete_payment_and_cancel_order(db, payment_id)
        return {"success": True, "message": "Payment deleted and order cancelled"}
    except ValueError as e:
        raise HTTPException(404, str(e))
