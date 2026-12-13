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
    subtotal: Decimal
    tax: Decimal
    discount: Decimal
    total: Decimal
from decimal import Decimal
