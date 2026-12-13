from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class MenuItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=1000)
    sku: Optional[str] = Field(default=None, max_length=50)
    price: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    cost_price: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    category_id: Optional[int] = None
    tax_id: Optional[int] = None
    is_available: bool = True
    is_veg: bool = True
    preparation_time: int = Field(default=0, ge=0)
    image_url: Optional[str] = Field(default=None, max_length=255)


class MenuItemUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=1000)
    sku: Optional[str] = Field(default=None, max_length=50)
    price: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    cost_price: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    category_id: Optional[int] = None
    tax_id: Optional[int] = None
    is_available: Optional[bool] = None
    is_veg: Optional[bool] = None
    preparation_time: Optional[int] = Field(default=None, ge=0)
    image_url: Optional[str] = Field(default=None, max_length=255)


class MenuItemOut(MenuItemCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)
