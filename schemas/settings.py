from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class RestaurantSettings(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    tagline: Optional[str] = Field(default=None, max_length=150)
    address: Optional[str] = Field(default=None, max_length=500)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = Field(default=None, max_length=120)
    gst_number: Optional[str] = Field(default=None, max_length=30)
    fssai_number: Optional[str] = Field(default=None, max_length=30)
    currency_symbol: Optional[str] = Field(default=None, max_length=5)
    tax_percent: Optional[Decimal] = Field(default=None, ge=0, le=100, max_digits=7, decimal_places=4)
    service_charge_percent: Optional[Decimal] = Field(default=None, ge=0, le=100, max_digits=7, decimal_places=4)
    parcel_charge_default: Optional[Decimal] = Field(default=None, ge=0, le=1000, max_digits=14, decimal_places=2)
    receipt_footer: Optional[str] = Field(default=None, max_length=500)
    upi_id: Optional[str] = Field(default=None, max_length=120)
    model_config = ConfigDict(from_attributes=True)
