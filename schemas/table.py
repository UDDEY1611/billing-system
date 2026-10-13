from pydantic import BaseModel


class DiningTableCreate(BaseModel):
    table_number: str
    capacity: int = 2
    location: str | None = None
    floor: str = "Ground"
    qr_code_url: str | None = None
    notes: str | None = None


class DiningTableUpdate(BaseModel):
    table_number: str | None = None
    capacity: int | None = None
    location: str | None = None
    floor: str | None = None
    notes: str | None = None
    is_active: bool | None = None


class TableStatusUpdate(BaseModel):
    status: str


class DiningTableOut(BaseModel):
    id: int
    table_number: str
    capacity: int
    location: str | None = None
    floor: str
    status: str
    is_active: bool

    class Config:
        from_attributes = True
