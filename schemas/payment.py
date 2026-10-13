from datetime import datetime
from pydantic import BaseModel


class PaymentCreate(BaseModel):
    order_id: int
    method: str = "cash"
    amount: float
    reference: str | None = None
    notes: str | None = None


class RefundCreate(BaseModel):
    amount: float | None = None
    reason: str | None = None


class PaymentOut(BaseModel):
    id: int
    order_id: int
    method: str
    amount: float
    reference: str | None = None
    status: str
    notes: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True
