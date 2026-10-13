from pydantic import BaseModel, Field
from typing import List


class OrderItemCreate(BaseModel):
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(default=1, gt=0)


class OrderCreate(BaseModel):
    customer_id: int | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    table_id: int | None = None
    order_type: str = "dine-in"
    notes: str | None = None
    items: List[OrderItemCreate] = Field(min_length=1)


class OrderItemOut(BaseModel):
    id: int
    menu_item_id: int
    item_name: str
    quantity: int
    unit_price: float
    subtotal: float

    class Config:
        from_attributes = True


class OrderOut(BaseModel):
    id: int
    customer_id: int | None = None
    status: str
    total_amount: float
    items: List[OrderItemOut] = []

    class Config:
        from_attributes = True


class OrderUpdateStatus(BaseModel):
    status: str
