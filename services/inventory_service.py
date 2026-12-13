"""
Inventory service for UH Billing System (tenant-isolated).
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.orm import Session
from sqlalchemy import func

from models.inventory import InventoryItem, StockMovement
from models.menu_item import MenuItem
from utils.calculations import as_decimal, round_money, round_quantity

VALID_MOVEMENT_TYPES = {"in", "out", "adjust", "waste"}
VALID_UNITS = {"pcs", "kg", "g", "l", "ml", "dozen", "pack", "box", "bottle"}


def list_items(db: Session, tenant_id: str = "default"):
    return (
        db.query(InventoryItem)
        .filter(InventoryItem.tenant_id == tenant_id)
        .order_by(InventoryItem.name)
        .all()
    )


def get_item(db: Session, item_id: int, tenant_id: str = "default", for_update: bool = False):
    query = db.query(InventoryItem).filter(
        InventoryItem.id == item_id,
        InventoryItem.tenant_id == tenant_id,
    )
    if for_update:
        query = query.with_for_update()
    return query.first()


def get_item_by_name(db: Session, name: str, tenant_id: str = "default"):
    return (
        db.query(InventoryItem)
        .filter(InventoryItem.name == name, InventoryItem.tenant_id == tenant_id)
        .first()
    )


def low_stock_items(db: Session, tenant_id: str = "default"):
    return (
        db.query(InventoryItem)
        .filter(
            InventoryItem.tenant_id == tenant_id,
            InventoryItem.quantity <= InventoryItem.reorder_level,
        )
        .order_by(InventoryItem.quantity.asc())
        .all()
    )


def items_linked_to_menu(db: Session, menu_item_id: int, tenant_id: str = "default"):
    return (
        db.query(InventoryItem)
        .filter(
            InventoryItem.menu_item_id == menu_item_id,
            InventoryItem.tenant_id == tenant_id,
        )
        .all()
    )


def create_item(db: Session, data: dict, tenant_id: str = "default"):
    clean_data = {k: v for k, v in data.items() if k != "tenant_id"}
    name = (clean_data.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")

    unit = (clean_data.get("unit") or "pcs").lower()
    if unit not in VALID_UNITS:
        raise ValueError(
            f"Invalid unit '{unit}'. Must be one of: {', '.join(sorted(VALID_UNITS))}"
        )

    if get_item_by_name(db, name, tenant_id=tenant_id):
        raise ValueError(f"Inventory item '{name}' already exists")

    menu_item_id = clean_data.get("menu_item_id")
    if menu_item_id is not None:
        if not db.query(MenuItem.id).filter(MenuItem.id == menu_item_id, MenuItem.tenant_id == tenant_id).first():
            raise ValueError("Linked menu item not found for this restaurant")

    clean_data["name"] = name
    clean_data["unit"] = unit

    item = InventoryItem(tenant_id=tenant_id, **clean_data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, item_id: int, data: dict, tenant_id: str = "default"):
    item = get_item(db, item_id, tenant_id=tenant_id)
    if not item:
        return None

    clean_data = {k: v for k, v in data.items() if k != "tenant_id"}
    new_name = clean_data.get("name")
    if new_name and new_name != item.name:
        existing = get_item_by_name(db, new_name, tenant_id=tenant_id)
        if existing and existing.id != item.id:
            raise ValueError(f"Inventory item '{new_name}' already exists")

    if "unit" in clean_data:
        unit = (clean_data["unit"] or "").lower()
        if unit not in VALID_UNITS:
            raise ValueError(
                f"Invalid unit '{unit}'. Must be one of: {', '.join(sorted(VALID_UNITS))}"
            )
        clean_data["unit"] = unit

    if "menu_item_id" in clean_data and clean_data["menu_item_id"] is not None:
        if not db.query(MenuItem.id).filter(MenuItem.id == clean_data["menu_item_id"], MenuItem.tenant_id == tenant_id).first():
            raise ValueError("Linked menu item not found for this restaurant")

    for k, v in clean_data.items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item_id: int, tenant_id: str = "default"):
    item = get_item(db, item_id, tenant_id=tenant_id)
    if item:
        db.delete(item)
        db.commit()
    return item


def list_movements(
    db: Session,
    inventory_item_id: int | None = None,
    movement_type: str | None = None,
    limit: int = 100,
    tenant_id: str = "default",
):
    q = db.query(StockMovement).filter(StockMovement.tenant_id == tenant_id)
    if inventory_item_id:
        q = q.filter(StockMovement.inventory_item_id == inventory_item_id)
    if movement_type:
        q = q.filter(StockMovement.movement_type == movement_type)
    return q.order_by(StockMovement.id.desc()).limit(limit).all()


def get_movement(db: Session, movement_id: int, tenant_id: str = "default"):
    return (
        db.query(StockMovement)
        .filter(StockMovement.id == movement_id, StockMovement.tenant_id == tenant_id)
        .first()
    )


def record_movement(
    db: Session,
    inventory_item_id: int,
    movement_type: str,
    quantity,
    reason: str | None = None,
    reference: str | None = None,
    recorded_by: int | None = None,
    tenant_id: str = "default",
    commit: bool = True,
):
    movement_type = (movement_type or "").lower()
    if movement_type not in VALID_MOVEMENT_TYPES:
        raise ValueError(
            f"Invalid movement_type '{movement_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_MOVEMENT_TYPES))}"
        )

    quantity = round_quantity(quantity)
    if movement_type == "adjust":
        if quantity < 0:
            raise ValueError("Adjusted stock quantity cannot be negative")
    elif quantity <= 0:
        raise ValueError("Quantity must be greater than 0")

    item = get_item(db, inventory_item_id, tenant_id=tenant_id, for_update=True)
    if not item:
        raise ValueError("Inventory item not found")

    if movement_type == "in":
        item.quantity = round_quantity(item.quantity + quantity)
    elif movement_type in ("out", "waste"):
        if item.quantity < quantity:
            raise ValueError(
                f"Insufficient stock for '{item.name}'. "
                f"Available: {item.quantity} {item.unit}, requested: {quantity}"
            )
        item.quantity = round_quantity(item.quantity - quantity)
    elif movement_type == "adjust":
        item.quantity = quantity

    movement = StockMovement(
        tenant_id=tenant_id,
        inventory_item_id=inventory_item_id,
        movement_type=movement_type,
        quantity=quantity,
        reason=reason,
        reference=reference,
        recorded_by=recorded_by,
    )
    db.add(movement)
    if commit:
        db.commit()
        db.refresh(movement)
    else:
        db.flush()
    return movement


def stock_in(db: Session, item_id: int, qty: Decimal, reason: str = "Stock received", reference: str | None = None, recorded_by: int | None = None, tenant_id: str = "default"):
    return record_movement(db, item_id, "in", qty, reason=reason, reference=reference, recorded_by=recorded_by, tenant_id=tenant_id)


def stock_out(db: Session, item_id: int, qty: Decimal, reason: str = "Consumed", reference: str | None = None, recorded_by: int | None = None, tenant_id: str = "default"):
    return record_movement(db, item_id, "out", qty, reason=reason, reference=reference, recorded_by=recorded_by, tenant_id=tenant_id)


def record_waste(db: Session, item_id: int, qty: Decimal, reason: str = "Spoilage", recorded_by: int | None = None, tenant_id: str = "default"):
    return record_movement(db, item_id, "waste", qty, reason=reason, recorded_by=recorded_by, tenant_id=tenant_id)


def adjust_stock(db: Session, item_id: int, new_qty: Decimal, reason: str = "Physical count adjustment", recorded_by: int | None = None, tenant_id: str = "default"):
    return record_movement(db, item_id, "adjust", new_qty, reason=reason, recorded_by=recorded_by, tenant_id=tenant_id)


def total_inventory_value(db: Session, tenant_id: str = "default") -> Decimal:
    items = db.query(InventoryItem).filter(InventoryItem.tenant_id == tenant_id).all()
    return round_money(sum(i.quantity * i.cost_per_unit for i in items))


def total_item_count(db: Session, tenant_id: str = "default") -> int:
    return db.query(func.count(InventoryItem.id)).filter(InventoryItem.tenant_id == tenant_id).scalar() or 0


def stock_summary(db: Session, tenant_id: str = "default") -> dict:
    low = low_stock_items(db, tenant_id=tenant_id)
    return {
        "total_items": total_item_count(db, tenant_id=tenant_id),
        "low_stock_count": len(low),
        "total_value": total_inventory_value(db, tenant_id=tenant_id),
        "low_stock_items": [
            {
                "id": i.id,
                "name": i.name,
                "quantity": i.quantity,
                "reorder_level": i.reorder_level,
                "unit": i.unit,
            }
            for i in low
        ],
    }


def movement_summary(db: Session, days: int = 30, tenant_id: str = "default") -> list[dict]:
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    rows = (
        db.query(
            StockMovement.movement_type,
            func.coalesce(func.sum(StockMovement.quantity), 0.0).label("qty"),
            func.count(StockMovement.id).label("count"),
        )
        .filter(StockMovement.tenant_id == tenant_id, StockMovement.created_at >= since)
        .group_by(StockMovement.movement_type)
        .all()
    )
    return [
        {"movement_type": m, "total_quantity": round_quantity(q), "count": int(c)}
        for m, q, c in rows
    ]


def consume_for_order(db: Session, order_id: int, tenant_id: str | None = None) -> list[dict]:
    from models.order import Order
    from models.inventory import RecipeIngredient
    q = db.query(Order).filter(Order.id == order_id)
    if tenant_id is not None:
        q = q.filter(Order.tenant_id == tenant_id)
    order = q.first()
    if not order or not order.items:
        return []

    eff_tenant = order.tenant_id or tenant_id or "default"
    deducted = []
    for oi in order.items:
        recipes = (
            db.query(RecipeIngredient)
            .filter(
                RecipeIngredient.tenant_id == eff_tenant,
                RecipeIngredient.menu_item_id == oi.menu_item_id,
            )
            .all()
        )
        if not recipes:
            recipes = []
            for inv in items_linked_to_menu(db, oi.menu_item_id, tenant_id=eff_tenant):
                recipes.append(type("_FallbackRecipe", (), {"inventory_item_id": inv.id, "quantity": Decimal("1.000")})())

        for recipe in recipes:
            inv = get_item(db, recipe.inventory_item_id, tenant_id=eff_tenant, for_update=True)
            if not inv:
                continue
            qty_to_deduct = round_quantity(as_decimal(recipe.quantity) * oi.quantity)
            if inv.quantity < qty_to_deduct:
                raise ValueError(
                    f"Insufficient stock for '{inv.name}'. Available: {inv.quantity} {inv.unit}, required: {qty_to_deduct}"
                )
            db.query(InventoryItem).filter(
                InventoryItem.id == inv.id,
                InventoryItem.tenant_id == eff_tenant,
            ).update(
                {InventoryItem.quantity: InventoryItem.quantity - qty_to_deduct},
                synchronize_session="fetch",
            )
            movement = StockMovement(
                tenant_id=eff_tenant,
                inventory_item_id=inv.id,
                movement_type="out",
                quantity=qty_to_deduct,
                reason="POS Order Sale",
                reference=f"Order #{order.order_number or order.id}",
            )
            db.add(movement)
            deducted.append({"item_id": inv.id, "name": inv.name, "quantity": qty_to_deduct})

    return deducted
