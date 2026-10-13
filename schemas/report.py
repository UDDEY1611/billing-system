from datetime import date
from pydantic import BaseModel


class ReportFilter(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    payment_method: str | None = None
    order_type: str | None = None


class DailySalesRow(BaseModel):
    date: str
    orders: int
    items_sold: int
    subtotal: float
    tax: float
    discount: float
    total: float
