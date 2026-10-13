from typing import Literal

from pydantic import BaseModel, Field

from schemas.order import OrderCreate


class CheckoutCreate(BaseModel):
    parcel_charge: float = 0.0
    order: OrderCreate
    discount: float = Field(default=0.0, ge=0.0)
    payment_method: Literal["cash", "upi", "card"] = "cash"
    reference: str | None = None


class BillCreate(BaseModel):
    parcel_charge: float = 0.0
    order_id: int
    discount: float = 0.0
    payment_method: str = "cash"


class BillOut(BaseModel):
    id: int
    bill_number: str
    order_id: int
    subtotal: float
    tax: float
    discount: float
    total: float
    payment_method: str

    class Config:
        from_attributes = True
