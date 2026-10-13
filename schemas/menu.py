from pydantic import BaseModel, Field


class MenuItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    sku: str | None = None
    price: float = Field(gt=0)
    cost_price: float = Field(default=0.0, ge=0)
    category_id: int | None = None
    tax_id: int | None = None
    is_available: bool = True
    is_veg: bool = True
    preparation_time: int = Field(default=0, ge=0)
    image_url: str | None = None


class MenuItemUpdate(MenuItemCreate):
    name: str | None = None
    price: float | None = None


class MenuItemOut(MenuItemCreate):
    id: int

    class Config:
        from_attributes = True
