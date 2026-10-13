from sqlalchemy import Column, Integer, String, Float, Boolean, Text
from config.database import Base


class Restaurant(Base):
    __tablename__ = "restaurant"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), default="UH Billing System", nullable=False)
    tagline = Column(String(150))
    address = Column(Text)
    phone = Column(String(20))
    email = Column(String(120))
    gst_number = Column(String(30))
    fssai_number = Column(String(30))
    tax_percent = Column(Float, default=5.0, nullable=False)
    service_charge_percent = Column(Float, default=0.0)
    currency_symbol = Column(String(5), default="₹")
    logo_url = Column(String(255))
    receipt_footer = Column(Text, default="Thank you! Visit again.")
    upi_id      = Column(String(120), nullable=True)
    upi_qr_path = Column(String(300), nullable=True)
    is_open = Column(Boolean, default=True)
