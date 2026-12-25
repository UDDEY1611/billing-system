from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_PAYMENT_METHODS = {"cash", "upi", "card"}
VALID_ORDER_TYPES = {"dine-in", "takeaway", "delivery"}


class CheckoutOrderItem(BaseModel):
    menu_item_id: int = Field(..., gt=0)
    quantity: int = Field(default=1, ge=1, le=1000)
    model_config = ConfigDict(from_attributes=True)


class CheckoutOrder(BaseModel):
    customer_id: Optional[int] = Field(default=None, gt=0)
    customer_name: Optional[str] = Field(default=None, max_length=100)
    customer_phone: Optional[str] = Field(default=None, max_length=20)
    order_type: str = "dine-in"
    table_id: Optional[int] = Field(default=None, gt=0)
    notes: Optional[str] = Field(default=None, max_length=500)
    items: List[CheckoutOrderItem] = Field(..., min_length=1)
    model_config = ConfigDict(from_attributes=True)

    @field_validator("order_type")
    @classmethod
    def validate_order_type(cls, v: str) -> str:
        val = (v or "dine-in").strip().lower()
        if val not in VALID_ORDER_TYPES:
            raise ValueError(f"Invalid order_type '{val}'. Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}")
        return val


class CheckoutCreate(BaseModel):
    order: CheckoutOrder
    existing_order_id: Optional[int] = Field(default=None, gt=0)
    discount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    parcel_charge: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    payment_method: str = "cash"
    reference: Optional[str] = Field(default=None, max_length=100)
    amount_paid: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)
    model_config = ConfigDict(from_attributes=True)

    @field_validator("payment_method")
    @classmethod
    def validate_method(cls, v: str) -> str:
        val = (v or "cash").strip().lower()
        if val not in VALID_PAYMENT_METHODS:
            raise ValueError(f"Invalid payment_method '{val}'. Must be one of: {', '.join(sorted(VALID_PAYMENT_METHODS))}")
        return val


class BillCreate(BaseModel):
    order_id: int = Field(..., gt=0)
    discount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    parcel_charge: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    payment_method: str = "cash"
    notes: Optional[str] = Field(default=None, max_length=500)
    model_config = ConfigDict(from_attributes=True)

    @field_validator("payment_method")
    @classmethod
    def validate_method(cls, v: str) -> str:
        val = (v or "cash").strip().lower()
        if val not in VALID_PAYMENT_METHODS:
            raise ValueError(f"Invalid payment_method '{val}'. Must be one of: {', '.join(sorted(VALID_PAYMENT_METHODS))}")
        return val


class BillOut(BaseModel):
    id: int
    bill_number: str
    order_id: int
    subtotal: Decimal
    tax: Decimal
    discount: Decimal
    total: Decimal
    payment_method: str
    payment_status: Optional[str] = "paid"
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    is_printed: Optional[bool] = False
    model_config = ConfigDict(from_attributes=True)
