from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class Bill(Base):
    __tablename__ = "bills"

    id = Column(Integer, primary_key=True, index=True)
    bill_number = Column(String(30), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), unique=True, nullable=False)
    subtotal = Column(Float, default=0.0, nullable=False)
    tax_percent = Column(Float, default=0.0)
    tax = Column(Float, default=0.0, nullable=False)
    discount = Column(Float, default=0.0, nullable=False)
    service_charge = Column(Float, default=0.0)
    parcel_charge = Column(Float, default=0.0, nullable=False, server_default='0')
    round_off = Column(Float, default=0.0)
    total = Column(Float, default=0.0, nullable=False)
    payment_method = Column(String(20), default="cash")
    payment_status = Column(String(20), default="paid")
    customer_name = Column(String(100))
    customer_phone = Column(String(20))
    notes = Column(Text)
    is_printed = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    order = relationship("Order", back_populates="bill")
