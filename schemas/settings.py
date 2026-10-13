from pydantic import BaseModel


class RestaurantSettings(BaseModel):
    name: str
    tagline: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    gst_number: str | None = None
    tax_percent: float = 5.0
    service_charge_percent: float = 0.0

    class Config:
        from_attributes = True
