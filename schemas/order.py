from typing import List, Optional
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_ORDER_TYPES = {"dine-in", "takeaway", "delivery"}
VALID_ORDER_STATUSES = {"pending", "preparing", "ready", "completed", "cancelled"}


class OrderItemCreate(BaseModel):
    menu_item_id: int = Field(..., gt=0)
    quantity: int = Field(default=1, ge=1, le=1000)
    notes: Optional[str] = Field(default=None, max_length=500)


class OrderCreate(BaseModel):
    customer_id: Optional[int] = Field(default=None, gt=0)
    table_id: Optional[int] = Field(default=None, gt=0)
    customer_name: Optional[str] = Field(default=None, max_length=100)
    customer_phone: Optional[str] = Field(default=None, max_length=20)
    order_type: str = "dine-in"
    notes: Optional[str] = Field(default=None, max_length=500)
    items: List[OrderItemCreate] = Field(..., min_length=1)

    @field_validator("order_type")
    @classmethod
    def validate_order_type(cls, v: str) -> str:
        val = (v or "dine-in").strip().lower()
        if val not in VALID_ORDER_TYPES:
            raise ValueError(f"Invalid order_type '{val}'")
        return val


class OrderItemOut(BaseModel):
    id: int
    menu_item_id: int
    item_name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    model_config = ConfigDict(from_attributes=True)


class OrderOut(BaseModel):
    id: int
    customer_id: Optional[int] = None
    status: str
    total_amount: Decimal
    items: List[OrderItemOut] = []
    model_config = ConfigDict(from_attributes=True)


class OrderUpdateStatus(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        val = (v or "").strip().lower()
        if val not in VALID_ORDER_STATUSES:
            raise ValueError(f"Invalid status '{val}'. Must be one of: {', '.join(sorted(VALID_ORDER_STATUSES))}")
        return val
