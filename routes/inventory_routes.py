import logging
from typing import Optional
from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends, Form, HTTPException, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.inventory import InventoryItem, RecipeIngredient, Supplier, PurchaseRecord, Expense
from models.menu_item import MenuItem
from models.user import User
from schemas.inventory import (
    InventoryItemCreate,
    InventoryItemUpdate,
    StockMovementCreate,
    RecipeIngredientCreate,
    SupplierCreate,
    SupplierUpdate,
    PurchaseCreate,
    ExpenseCreate,
    ExpenseUpdate,
)
from services import inventory_service
from utils.calculations import round_money
from utils.audit import log_audit
from utils.timezone import to_local_datetime

logger = logging.getLogger("snack_city.inventory")
router = APIRouter(prefix="/inventory", tags=["inventory"])
templates = Jinja2Templates(directory="templates")


def _purchase_matches_payload(purchase: PurchaseRecord, payload: PurchaseCreate) -> bool:
    return (
        purchase.supplier_id == payload.supplier_id
        and purchase.inventory_item_id == payload.inventory_item_id
        and purchase.quantity == payload.quantity
        and purchase.unit_cost == payload.unit_cost
        and purchase.amount_paid == payload.amount_paid
        and purchase.payment_method == payload.payment_method
        and purchase.reference == payload.reference
        and (payload.purchase_date is None or purchase.purchase_date == payload.purchase_date)
    )


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def inventory_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    items = inventory_service.list_items(db, tenant_id=tid)
    low = inventory_service.low_stock_items(db, tenant_id=tid)
    summary = inventory_service.stock_summary(db, tenant_id=tid)
    movements = inventory_service.list_movements(db, limit=50, tenant_id=tid)
    for m in movements:
        m.created_at = to_local_datetime(m.created_at)
    saved = request.query_params.get("saved") == "1"
    return templates.TemplateResponse(
        request=request,
        name="inventory.html",
        context={
            "items": items,
            "low": low,
            "summary": summary,
            "movements": movements,
            "user": user,
            "saved": saved,
        },
    )


@router.get("/operations", response_class=HTMLResponse)
def inventory_operations_page(
    request: Request,
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    return templates.TemplateResponse(
        request=request,
        name="inventory_operations.html",
        context={"user": user},
    )


@router.get("/expenses", response_class=HTMLResponse)
def expenses_page(
    request: Request,
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    return templates.TemplateResponse(
        request=request,
        name="expenses.html",
        context={"user": user},
    )


@router.post("/", include_in_schema=False)
def create_inventory_form(
    name: str = Form(...),
    unit: str = Form("pcs"),
    quantity: Decimal = Form(Decimal("0")),
    reorder_level: Decimal = Form(Decimal("0")),
    cost_per_unit: Decimal = Form(Decimal("0")),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    clean_name = name.strip()
    item = db.query(InventoryItem).filter_by(name=clean_name, tenant_id=tid).first()
    if item:
        item.unit = unit.strip()
        item.quantity = quantity
        item.reorder_level = reorder_level
        item.cost_per_unit = cost_per_unit
    else:
        item = InventoryItem(
            tenant_id=tid,
            name=clean_name,
            unit=unit.strip(),
            quantity=quantity,
            reorder_level=reorder_level,
            cost_per_unit=cost_per_unit,
        )
        db.add(item)
    db.commit()
    db.refresh(item)
    return RedirectResponse(url="/inventory/?saved=1", status_code=303)


@router.get("/api/items")
def api_items(low_stock_only: bool = False, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    if low_stock_only:
        return inventory_service.low_stock_items(db, tenant_id=tid)
    return inventory_service.list_items(db, tenant_id=tid)


@router.post("/api/items")
def api_create(
    payload: InventoryItemCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    try:
        item = inventory_service.create_item(db, payload.model_dump(), tenant_id=tid)
        log_audit(db, "INVENTORY_CREATED", user=user, resource="inventory_item", resource_id=item.id, details=item.name, request=request)
        return item
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/items/{item_id}")
def api_update(
    item_id: int,
    payload: InventoryItemUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    try:
        item = inventory_service.update_item(db, item_id, payload.model_dump(exclude_unset=True), tenant_id=tid)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    log_audit(db, "INVENTORY_UPDATED", user=user, resource="inventory_item", resource_id=item.id, details=item.name, request=request)
    return item


@router.delete("/api/items/{item_id}")
def api_delete(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "owner")),
):
    tid = get_tenant_id(user)
    deleted = inventory_service.delete_item(db, item_id, tenant_id=tid)
    if not deleted:
        raise HTTPException(status_code=404, detail="Item not found")
    log_audit(db, "INVENTORY_DELETED", user=user, resource="inventory_item", resource_id=item_id, request=request)
    return {"ok": True}


@router.get("/api/movements")
def api_movements(
    inventory_item_id: Optional[int] = None,
    movement_type: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return inventory_service.list_movements(
        db, inventory_item_id, movement_type, limit, tenant_id=get_tenant_id(user)
    )


@router.post("/api/movements")
def api_movement(
    payload: StockMovementCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    try:
        user_id = getattr(user, "id", None) if not isinstance(user, dict) else user.get("id")
        mov = inventory_service.record_movement(
            db,
            payload.inventory_item_id,
            payload.movement_type,
            payload.quantity,
            payload.reason,
            payload.reference,
            recorded_by=user_id,
            tenant_id=tid,
        )
        log_audit(db, "STOCK_MOVEMENT", user=user, resource="inventory_item", resource_id=payload.inventory_item_id, details=f"{payload.movement_type}:{payload.quantity}", request=request)
        return mov
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/recipes")
def api_list_recipes(
    menu_item_id: Optional[int] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    q = db.query(RecipeIngredient).filter(RecipeIngredient.tenant_id == tid)
    if menu_item_id:
        q = q.filter(RecipeIngredient.menu_item_id == menu_item_id)
    return q.all()


@router.post("/api/recipes")
def api_create_recipe(
    payload: RecipeIngredientCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    if payload.quantity <= 0:
        raise HTTPException(status_code=400, detail="Recipe quantity must be greater than zero")
    if not db.query(MenuItem.id).filter(
        MenuItem.id == payload.menu_item_id,
        MenuItem.tenant_id == tid,
    ).first():
        raise HTTPException(status_code=404, detail="Menu item not found")
    if not db.query(InventoryItem.id).filter(
        InventoryItem.id == payload.inventory_item_id,
        InventoryItem.tenant_id == tid,
    ).first():
        raise HTTPException(status_code=404, detail="Inventory item not found")
    recipe = RecipeIngredient(
        tenant_id=tid,
        menu_item_id=payload.menu_item_id,
        inventory_item_id=payload.inventory_item_id,
        quantity=payload.quantity,
    )
    db.add(recipe)
    db.commit()
    db.refresh(recipe)
    return recipe


@router.get("/api/suppliers")
def api_suppliers(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    return db.query(Supplier).filter(Supplier.tenant_id == get_tenant_id(user)).order_by(Supplier.name).all()


@router.post("/api/suppliers")
def api_create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Supplier name is required")
    if db.query(Supplier).filter(Supplier.tenant_id == tid, Supplier.name == name).first():
        raise HTTPException(status_code=400, detail="Supplier already exists")
    supplier = Supplier(tenant_id=tid, name=name, phone=payload.phone, email=payload.email, address=payload.address)
    db.add(supplier)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Supplier already exists")
    db.refresh(supplier)
    return supplier


@router.put("/api/suppliers/{supplier_id}")
def api_update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    supplier = db.query(Supplier).filter(
        Supplier.id == supplier_id,
        Supplier.tenant_id == tid,
    ).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
        duplicate = db.query(Supplier.id).filter(
            Supplier.tenant_id == tid,
            Supplier.name == changes["name"],
            Supplier.id != supplier_id,
        ).first()
        if duplicate:
            raise HTTPException(status_code=409, detail="Supplier already exists")
    for field, value in changes.items():
        setattr(supplier, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Supplier already exists")
    log_audit(db, "SUPPLIER_UPDATED", user=user, resource="supplier", resource_id=supplier.id, request=request)
    db.refresh(supplier)
    return supplier


@router.delete("/api/suppliers/{supplier_id}")
def api_deactivate_supplier(
    supplier_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    supplier = db.query(Supplier).filter(
        Supplier.id == supplier_id,
        Supplier.tenant_id == tid,
    ).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    supplier.is_active = False
    db.commit()
    log_audit(db, "SUPPLIER_DEACTIVATED", user=user, resource="supplier", resource_id=supplier.id, request=request)
    return {"id": supplier.id, "is_active": False}


@router.get("/api/purchases")
def api_list_purchases(
    supplier_id: Optional[int] = None,
    inventory_item_id: Optional[int] = None,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    query = db.query(PurchaseRecord).filter(PurchaseRecord.tenant_id == tid)
    if supplier_id:
        query = query.filter(PurchaseRecord.supplier_id == supplier_id)
    if inventory_item_id:
        query = query.filter(PurchaseRecord.inventory_item_id == inventory_item_id)
    return query.order_by(PurchaseRecord.purchase_date.desc(), PurchaseRecord.id.desc()).limit(limit).all()


@router.get("/api/purchases/{purchase_id}")
def api_get_purchase(
    purchase_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    purchase = db.query(PurchaseRecord).filter(
        PurchaseRecord.id == purchase_id,
        PurchaseRecord.tenant_id == get_tenant_id(user),
    ).first()
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    return purchase


@router.post("/api/purchases")
def api_create_purchase(
    payload: PurchaseCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    idempotency_key = (
        payload.idempotency_key or request.headers.get("X-Idempotency-Key") or ""
    ).strip() or None
    if payload.quantity <= 0 or payload.unit_cost < 0:
        raise HTTPException(status_code=400, detail="Invalid purchase quantity or cost")
    if idempotency_key:
        prior = db.query(PurchaseRecord).filter(
            PurchaseRecord.tenant_id == tid,
            PurchaseRecord.idempotency_key == idempotency_key,
        ).first()
        if prior:
            if not _purchase_matches_payload(prior, payload):
                raise HTTPException(status_code=409, detail="Idempotency key was already used for a different purchase")
            return prior
    item = (
        db.query(InventoryItem)
        .filter(InventoryItem.id == payload.inventory_item_id, InventoryItem.tenant_id == tid)
        .with_for_update()
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    if payload.supplier_id:
        supplier = db.query(Supplier).filter(
            Supplier.id == payload.supplier_id,
            Supplier.tenant_id == tid,
            Supplier.is_active.is_(True),
        ).first()
        if not supplier:
            raise HTTPException(status_code=404, detail="Supplier not found")
    total_cost = round_money(payload.quantity * payload.unit_cost)
    if payload.amount_paid > total_cost:
        raise HTTPException(status_code=400, detail="Amount paid cannot exceed purchase total")
    if payload.amount_paid and not payload.payment_method:
        raise HTTPException(status_code=400, detail="Payment method is required when an amount is paid")
    payment_status = (
        "paid" if payload.amount_paid >= total_cost
        else ("partial" if payload.amount_paid > 0 else "unpaid")
    )
    purchase = PurchaseRecord(
        tenant_id=tid,
        supplier_id=payload.supplier_id,
        inventory_item_id=payload.inventory_item_id,
        quantity=payload.quantity,
        unit_cost=payload.unit_cost,
        total_cost=total_cost,
        amount_paid=payload.amount_paid,
        payment_status=payment_status,
        payment_method=payload.payment_method,
        reference=payload.reference,
        idempotency_key=idempotency_key,
        purchase_date=payload.purchase_date or datetime.utcnow(),
    )
    try:
        db.add(purchase)
        db.flush()
        inventory_service.record_movement(
            db,
            payload.inventory_item_id,
            "in",
            payload.quantity,
            reason="Purchase receipt",
            reference=payload.reference,
            tenant_id=tid,
            recorded_by=getattr(user, "id", None),
            commit=False,
        )
        db.commit()
        db.refresh(purchase)
        log_audit(db, "PURCHASE_RECORDED", user=user, resource="purchase", resource_id=purchase.id, details=str(purchase.total_cost), request=request)
        return purchase
    except IntegrityError:
        db.rollback()
        if idempotency_key:
            prior = db.query(PurchaseRecord).filter(
                PurchaseRecord.tenant_id == tid,
                PurchaseRecord.idempotency_key == idempotency_key,
            ).first()
            if prior:
                if not _purchase_matches_payload(prior, payload):
                    raise HTTPException(status_code=409, detail="Idempotency key was already used for a different purchase")
                return prior
        raise HTTPException(status_code=409, detail="Purchase could not be recorded due to a conflicting retry")
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        logger.exception("Purchase transaction failed for tenant %s", tid)
        raise HTTPException(status_code=500, detail="Purchase could not be recorded")


@router.get("/api/expenses")
def api_expenses(
    include_voided: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    query = db.query(Expense).filter(Expense.tenant_id == get_tenant_id(user))
    if not include_voided:
        query = query.filter(Expense.status == "posted")
    return query.order_by(Expense.expense_date.desc(), Expense.id.desc()).all()


@router.post("/api/expenses")
def api_create_expense(
    payload: ExpenseCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    if not payload.category.strip():
        raise HTTPException(status_code=400, detail="Expense category is required")
    expense = Expense(
        tenant_id=tid,
        category=payload.category.strip(),
        description=payload.description,
        amount=round_money(payload.amount),
        payment_method=payload.payment_method,
        expense_date=payload.expense_date or datetime.utcnow(),
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)
    log_audit(db, "EXPENSE_RECORDED", user=user, resource="expense", resource_id=expense.id, details=str(expense.amount), request=request)
    return expense


@router.put("/api/expenses/{expense_id}")
def api_update_expense(
    expense_id: int,
    payload: ExpenseUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.tenant_id == get_tenant_id(user),
    ).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    if expense.status != "posted":
        raise HTTPException(status_code=409, detail="Voided expenses cannot be edited")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "category" and value is not None:
            value = value.strip()
        if field == "amount" and value is not None:
            value = round_money(value)
        setattr(expense, field, value)
    db.commit()
    db.refresh(expense)
    log_audit(db, "EXPENSE_UPDATED", user=user, resource="expense", resource_id=expense.id, request=request)
    return expense


@router.delete("/api/expenses/{expense_id}")
def api_void_expense(
    expense_id: int,
    request: Request,
    reason: Optional[str] = Query(None, max_length=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.tenant_id == get_tenant_id(user),
    ).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    if expense.status == "voided":
        raise HTTPException(status_code=409, detail="Expense is already voided")
    expense.status = "voided"
    expense.voided_at = datetime.utcnow()
    expense.void_reason = (reason or "").strip() or None
    expense.voided_by = getattr(user, "id", None)
    db.commit()
    log_audit(db, "EXPENSE_VOIDED", user=user, resource="expense", resource_id=expense.id, details=expense.void_reason, request=request)
    return {"id": expense.id, "status": expense.status}
