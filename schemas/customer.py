from pydantic import BaseModel


class CustomerCreate(BaseModel):
    name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None


class CustomerUpdate(CustomerCreate):
    name: str | None = None


class CustomerOut(CustomerCreate):
    id: int

    class Config:
        from_attributes = True
