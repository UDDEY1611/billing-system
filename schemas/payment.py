from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class PaymentCreate(BaseModel):
    order_id: int = Field(..., gt=0)
    method: str = "cash"
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    reference: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("method")
    @classmethod
    def validate_method(cls, v: str) -> str:
        val = (v or "cash").strip().lower()
        if val not in ("cash", "upi", "card"):
            raise ValueError("Invalid payment method")
        return val


class RefundCreate(BaseModel):
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    reason: Optional[str] = Field(default=None, max_length=500)


class PaymentOut(BaseModel):
    id: int
    order_id: int
    method: str
    amount: Decimal
    reference: Optional[str] = None
    status: str
    notes: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
