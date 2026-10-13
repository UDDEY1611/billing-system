"""
Inventory service for UH Billing System.

Handles:
    - CRUD for InventoryItem
    - Stock movements (in / out / adjust / waste) with audit trail
    - Low-stock detection and inventory valuation
    - Recipe-based auto-deduction hook (called by order_service)
"""

from datetime import datetime

from sqlalchemy.orm import Session
from sqlalchemy import func

from models.inventory import InventoryItem, StockMovement


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
VALID_MOVEMENT_TYPES = {"in", "out", "adjust", "waste"}
VALID_UNITS = {"pcs", "kg", "g", "l", "ml", "dozen", "pack", "box", "bottle"}


# ===========================================================================
# Queries — InventoryItem
# ===========================================================================
def list_items(db: Session):
    """Return all inventory items, alphabetically sorted."""
    return db.query(InventoryItem).order_by(InventoryItem.name).all()


def get_item(db: Session, item_id: int):
    """Fetch a single inventory item by ID."""
    return db.query(InventoryItem).filter(InventoryItem.id == item_id).first()


def get_item_by_name(db: Session, name: str):
    """Fetch an inventory item by its unique name."""
    return db.query(InventoryItem).filter(InventoryItem.name == name).first()


def low_stock_items(db: Session):
    """Items whose quantity is at or below reorder_level."""
    return (
        db.query(InventoryItem)
        .filter(InventoryItem.quantity <= InventoryItem.reorder_level)
        .order_by(InventoryItem.quantity.asc())
        .all()
    )


def items_linked_to_menu(db: Session, menu_item_id: int):
    """Return inventory items that are linked to a given menu item."""
    return (
        db.query(InventoryItem)
        .filter(InventoryItem.menu_item_id == menu_item_id)
        .all()
    )


# ===========================================================================
# CRUD — InventoryItem
# ===========================================================================
def create_item(db: Session, data: dict):
    """
    Create a new inventory item.

    Raises:
        ValueError: name missing or already exists, invalid unit
    """
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")

    unit = (data.get("unit") or "pcs").lower()
    if unit not in VALID_UNITS:
        raise ValueError(
            f"Invalid unit '{unit}'. Must be one of: "
            f"{', '.join(sorted(VALID_UNITS))}"
        )

    existing = get_item_by_name(db, name)
    if existing:
        raise ValueError(f"Inventory item '{name}' already exists")

    data["name"] = name
    data["unit"] = unit

    item = InventoryItem(**data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, item_id: int, data: dict):
    """
    Update an inventory item (partial updates allowed).

    Raises:
        ValueError: renaming to an existing name, invalid unit
    """
    item = get_item(db, item_id)
    if not item:
        return None

    # --- Guard against renaming to an existing name ---
    new_name = data.get("name")
    if new_name and new_name != item.name:
        existing = get_item_by_name(db, new_name)
        if existing and existing.id != item.id:
            raise ValueError(f"Inventory item '{new_name}' already exists")

    # --- Validate unit if provided ---
    if "unit" in data:
        unit = (data["unit"] or "").lower()
        if unit not in VALID_UNITS:
            raise ValueError(
                f"Invalid unit '{unit}'. Must be one of: "
                f"{', '.join(sorted(VALID_UNITS))}"
            )
        data["unit"] = unit

    for k, v in data.items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item_id: int):
    """
    Delete an inventory item and all its stock movements
    (cascade via SQLAlchemy relationship).
    """
    item = get_item(db, item_id)
    if item:
        db.delete(item)
        db.commit()
    return item


# ===========================================================================
# Stock movements
# ===========================================================================
def list_movements(
    db: Session,
    inventory_item_id: int | None = None,
    movement_type: str | None = None,
    limit: int = 100,
):
    """
    List stock movements, newest first.

    Args:
        inventory_item_id: filter by a specific item
        movement_type: one of in | out | adjust | waste
        limit: max rows to return
    """
    q = db.query(StockMovement)
    if inventory_item_id:
        q = q.filter(StockMovement.inventory_item_id == inventory_item_id)
    if movement_type:
        q = q.filter(StockMovement.movement_type == movement_type)
    return q.order_by(StockMovement.id.desc()).limit(limit).all()


def get_movement(db: Session, movement_id: int):
    """Fetch a single stock movement by ID."""
    return (
        db.query(StockMovement)
        .filter(StockMovement.id == movement_id)
        .first()
    )


def record_movement(
    db: Session,
    inventory_item_id: int,
    movement_type: str,
    quantity: float,
    reason: str | None = None,
    reference: str | None = None,
    recorded_by: int | None = None,
):
    """
    Record a stock movement and update the item's quantity atomically.

    movement_type:
        in      — stock received  (+quantity)
        out     — stock consumed  (-quantity)
        waste   — spoilage/damage (-quantity)
        adjust  — manual correction (sets quantity to absolute value)

    Raises:
        ValueError: invalid type, non-positive quantity, item missing,
                    insufficient stock for out/waste.
    """
    movement_type = (movement_type or "").lower()
    if movement_type not in VALID_MOVEMENT_TYPES:
        raise ValueError(
            f"Invalid movement_type '{movement_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_MOVEMENT_TYPES))}"
        )

    if quantity <= 0:
        raise ValueError("Quantity must be greater than 0")

    item = get_item(db, inventory_item_id)
    if not item:
        raise ValueError("Inventory item not found")

    # --- Apply the movement to the item's quantity ---
    if movement_type == "in":
        item.quantity = round(item.quantity + quantity, 3)

    elif movement_type in ("out", "waste"):
        if item.quantity < quantity:
            raise ValueError(
                f"Insufficient stock for '{item.name}'. "
                f"Available: {item.quantity} {item.unit}, requested: {quantity}"
            )
        item.quantity = round(item.quantity - quantity, 3)

    elif movement_type == "adjust":
        # Set to absolute value (useful after a physical count)
        item.quantity = round(quantity, 3)

    # --- Write the audit trail row ---
    movement = StockMovement(
        inventory_item_id=inventory_item_id,
        movement_type=movement_type,
        quantity=round(quantity, 3),
        reason=reason,
        reference=reference,
        recorded_by=recorded_by,
    )
    db.add(movement)
    db.commit()
    db.refresh(movement)
    return movement


# ===========================================================================
# Convenience wrappers around record_movement
# ===========================================================================
def stock_in(
    db: Session,
    item_id: int,
    qty: float,
    reason: str = "Stock received",
    reference: str | None = None,
    recorded_by: int | None = None,
):
    """Shortcut for movement_type='in'."""
    return record_movement(
        db, item_id, "in", qty,
        reason=reason, reference=reference, recorded_by=recorded_by,
    )


def stock_out(
    db: Session,
    item_id: int,
    qty: float,
    reason: str = "Consumed",
    reference: str | None = None,
    recorded_by: int | None = None,
):
    """Shortcut for movement_type='out'."""
    return record_movement(
        db, item_id, "out", qty,
        reason=reason, reference=reference, recorded_by=recorded_by,
    )


def record_waste(
    db: Session,
    item_id: int,
    qty: float,
    reason: str = "Spoilage",
    recorded_by: int | None = None,
):
    """Shortcut for movement_type='waste'."""
    return record_movement(
        db, item_id, "waste", qty,
        reason=reason, recorded_by=recorded_by,
    )


def adjust_stock(
    db: Session,
    item_id: int,
    new_qty: float,
    reason: str = "Physical count adjustment",
    recorded_by: int | None = None,
):
    """Shortcut for movement_type='adjust' (sets absolute quantity)."""
    return record_movement(
        db, item_id, "adjust", new_qty,
        reason=reason, recorded_by=recorded_by,
    )


# ===========================================================================
# Aggregates
# ===========================================================================
def total_inventory_value(db: Session) -> float:
    """Total ₹ value of all stock on hand (quantity × cost_per_unit)."""
    items = db.query(InventoryItem).all()
    return round(sum(i.quantity * i.cost_per_unit for i in items), 2)


def total_item_count(db: Session) -> int:
    """Number of distinct inventory items."""
    return db.query(func.count(InventoryItem.id)).scalar() or 0


def stock_summary(db: Session) -> dict:
    """
    High-level summary for dashboards.

    Returns:
        {
            "total_items": int,
            "low_stock_count": int,
            "total_value": float,
            "low_stock_items": [ {id, name, quantity, reorder_level, unit}, ... ]
        }
    """
    low = low_stock_items(db)
    return {
        "total_items": total_item_count(db),
        "low_stock_count": len(low),
        "total_value": total_inventory_value(db),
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


def movement_summary(db: Session, days: int = 30) -> list[dict]:
    """
    Summarize stock movements per type over the last `days` days.
    Useful for a quick "what's been happening" panel.
    """
    from datetime import timedelta

    since = datetime.utcnow() - timedelta(days=days)
    rows = (
        db.query(
            StockMovement.movement_type,
            func.coalesce(func.sum(StockMovement.quantity), 0.0).label("qty"),
            func.count(StockMovement.id).label("count"),
        )
        .filter(StockMovement.created_at >= since)
        .group_by(StockMovement.movement_type)
        .all()
    )
    return [
        {"movement_type": m, "total_quantity": round(q, 3), "count": int(c)}
        for m, q, c in rows
    ]


# ===========================================================================
# Auto-deduction hook (called by order_service when an order is placed)
# ===========================================================================
def consume_for_order(db: Session, order_id: int) -> list[dict]:
    """
    Recipe-based stock auto-deduction.

    This is a placeholder. In a real POS, you would:
        1. Look up the recipe for each menu item in the order
        2. Deduct each ingredient's required quantity × order quantity
        3. Record an "out" movement with reference=f"Order #{order_id}"

    For now this is a safe no-op that returns an empty list, so
    order_service can call it without special handling.
    """
    # TODO: implement recipe-based deduction
    return []