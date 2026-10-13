from pydantic import BaseModel


class OrderItemUpdate(BaseModel):
    quantity: int | None = None
    notes: str | None = None
