from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.user import User
from services import customer_service
from schemas.customer import CustomerCreate

router = APIRouter(prefix="/customers", tags=["customers"])
templates = Jinja2Templates(directory="templates")


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def customers_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    customers = customer_service.list_customers(db, tenant_id=get_tenant_id(user))
    return templates.TemplateResponse(
        request=request,
        name="customers.html",
        context={"customers": customers, "user": user},
    )


@router.get("/api")
def api_list(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "cashier", "staff", "owner", "admin"))):
    return customer_service.list_customers(db, tenant_id=get_tenant_id(user))


@router.get("/api/{customer_id}")
def api_get(customer_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "cashier", "staff", "owner", "admin"))):
    c = customer_service.get_customer(db, customer_id, tenant_id=get_tenant_id(user))
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    return c


@router.post("/api")
def api_create(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "cashier", "staff", "owner")),
):
    try:
        return customer_service.create_customer(db, payload.model_dump(), tenant_id=get_tenant_id(user))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Customer phone already exists in this restaurant")


@router.put("/api/{customer_id}")
def api_update(
    customer_id: int,
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "cashier", "staff", "owner")),
):
    try:
        c = customer_service.update_customer(
            db, customer_id, payload.model_dump(exclude_unset=True), tenant_id=get_tenant_id(user)
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Customer phone conflict")
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    return c


@router.delete("/api/{customer_id}")
def api_delete(
    customer_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "owner")),
):
    c = customer_service.delete_customer(db, customer_id, tenant_id=get_tenant_id(user))
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    return {"ok": True}
