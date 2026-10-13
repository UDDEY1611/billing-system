from fastapi import APIRouter, Depends, Request, HTTPException, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import inventory_service
from schemas.inventory import (InventoryItemCreate, InventoryItemUpdate,
                                StockMovementCreate)

router = APIRouter(prefix="/inventory", tags=["inventory"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def inventory_page(request: Request, db: Session = Depends(get_db),
                   user: dict = Depends(require_login)):
    items = inventory_service.list_items(db)
    low = inventory_service.low_stock_items(db)
    return templates.TemplateResponse(
        request=request,
        name="inventory.html",
        context={
            "items": items,
            "low_stock": low,
            "user": user,
            "saved": request.query_params.get("saved") == "1",
        },
    )


@router.post("/", response_class=RedirectResponse)
def create_inventory_form(
    name: str = Form(..., min_length=1, max_length=100),
    unit: str = Form(..., min_length=1, max_length=20),
    quantity: float = Form(..., ge=0),
    reorder_level: float = Form(0, ge=0),
    cost_per_unit: float = Form(0, ge=0),
    db: Session = Depends(get_db),
    user: dict = Depends(require_role("admin", "manager")),
):
    try:
        inventory_service.create_item(db, {
            "name": name,
            "unit": unit,
            "quantity": quantity,
            "reorder_level": reorder_level,
            "cost_per_unit": cost_per_unit,
        })
    except ValueError as e:
        raise HTTPException(400, str(e))
    return RedirectResponse(url="/inventory/?saved=1", status_code=303)


@router.get("/api/items")
def api_items(low_stock_only: bool = False, db: Session = Depends(get_db)):
    if low_stock_only:
        return inventory_service.low_stock_items(db)
    return inventory_service.list_items(db)


@router.post("/api/items", dependencies=[Depends(require_role("admin", "manager"))])
def api_create(payload: InventoryItemCreate, db: Session = Depends(get_db)):
    try:
        return inventory_service.create_item(db, payload.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.put("/api/items/{item_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(item_id: int, payload: InventoryItemUpdate, db: Session = Depends(get_db)):
    item = inventory_service.update_item(db, item_id, payload.model_dump(exclude_unset=True))
    if not item:
        raise HTTPException(404, "Item not found")
    return item


@router.delete("/api/items/{item_id}", dependencies=[Depends(require_role("admin"))])
def api_delete(item_id: int, db: Session = Depends(get_db)):
    inventory_service.delete_item(db, item_id)
    return {"ok": True}


@router.get("/api/movements")
def api_movements(inventory_item_id: int | None = None, movement_type: str | None = None,
                  limit: int = 100, db: Session = Depends(get_db)):
    return inventory_service.list_movements(db, inventory_item_id, movement_type, limit)


@router.post("/api/movements",
             dependencies=[Depends(require_role("admin", "manager", "cashier"))])
def api_movement(payload: StockMovementCreate, db: Session = Depends(get_db)):
    try:
        return inventory_service.record_movement(db, payload.inventory_item_id,
                                                   payload.movement_type, payload.quantity,
                                                   payload.reason, payload.reference)
    except ValueError as e:
        raise HTTPException(400, str(e))
