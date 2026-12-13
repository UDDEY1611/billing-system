from typing import Optional
from pydantic import BaseModel, ConfigDict


class DiningTableCreate(BaseModel):
    table_number: str
    capacity: int = 2
    location: Optional[str] = None
    floor: str = "Ground"
    qr_code_url: Optional[str] = None
    notes: Optional[str] = None


class DiningTableUpdate(BaseModel):
    table_number: Optional[str] = None
    capacity: Optional[int] = None
    location: Optional[str] = None
    floor: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class TableStatusUpdate(BaseModel):
    status: str


class DiningTableOut(BaseModel):
    id: int
    table_number: str
    capacity: int
    location: Optional[str] = None
    floor: str
    status: str
    is_active: bool
    model_config = ConfigDict(from_attributes=True)
