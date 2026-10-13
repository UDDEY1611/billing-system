from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import customer_service
from schemas.customer import CustomerCreate

router = APIRouter(prefix="/customers", tags=["customers"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def customers_page(request: Request, db: Session = Depends(get_db),
                   user: dict = Depends(require_login)):
    customers = customer_service.list_customers(db)
    return templates.TemplateResponse(
        request=request,
        name="customers.html",
        context={"customers": customers, "user": user},
    )


@router.get("/api")
def api_list(search: str | None = None, db: Session = Depends(get_db)):
    customers = customer_service.list_customers(db)
    if search:
        s = search.lower()
        customers = [
            c for c in customers
            if (c.name and s in c.name.lower()) or (c.phone and s in c.phone.lower())
        ]
    return [
        {
            "id": c.id,
            "name": c.name,
            "phone": c.phone,
            "email": c.email,
            "address": c.address,
            "orders_count": len(c.orders) if hasattr(c, "orders") and c.orders else 0,
        }
        for c in customers
    ]


@router.get("/api/{customer_id}")
def api_get(customer_id: int, db: Session = Depends(get_db)):
    c = customer_service.get_customer(db, customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    return {
        "id": c.id,
        "name": c.name,
        "phone": c.phone,
        "email": c.email,
        "address": c.address,
    }


@router.post("/api", dependencies=[Depends(require_role("admin", "manager", "cashier"))])
def api_create(payload: CustomerCreate, db: Session = Depends(get_db)):
    return customer_service.create_customer(db, payload.model_dump())


@router.put("/api/{customer_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(customer_id: int, payload: CustomerCreate, db: Session = Depends(get_db)):
    c = customer_service.update_customer(db, customer_id, payload.model_dump())
    if not c:
        raise HTTPException(404, "Customer not found")
    return c


@router.delete("/api/{customer_id}", dependencies=[Depends(require_role("admin"))])
def api_delete(customer_id: int, db: Session = Depends(get_db)):
    customer_service.delete_customer(db, customer_id)
    return {"ok": True}
