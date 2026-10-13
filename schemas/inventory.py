from datetime import datetime
from pydantic import BaseModel


class InventoryItemCreate(BaseModel):
    name: str
    unit: str = "pcs"
    quantity: float = 0.0
    reorder_level: float = 0.0
    cost_per_unit: float = 0.0
    supplier: str | None = None
    menu_item_id: int | None = None


class InventoryItemUpdate(BaseModel):
    name: str | None = None
    unit: str | None = None
    quantity: float | None = None
    reorder_level: float | None = None
    cost_per_unit: float | None = None
    supplier: str | None = None


class InventoryItemOut(BaseModel):
    id: int
    name: str
    unit: str
    quantity: float
    reorder_level: float
    cost_per_unit: float
    supplier: str | None = None
    menu_item_id: int | None = None

    class Config:
        from_attributes = True


class StockMovementCreate(BaseModel):
    inventory_item_id: int
    movement_type: str
    quantity: float
    reason: str | None = None
    reference: str | None = None


class StockMovementOut(BaseModel):
    id: int
    inventory_item_id: int
    movement_type: str
    quantity: float
    reason: str | None = None
    reference: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True
