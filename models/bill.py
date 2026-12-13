from datetime import datetime
from sqlalchemy import Column, Integer, String, Numeric, ForeignKey, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from config.database import Base


class Bill(Base):
    __tablename__ = "bills"
    __table_args__ = (
        UniqueConstraint("tenant_id", "bill_number", name="uq_bills_tenant_num"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_bills_tenant_idem"),
    )

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(64), default="default", nullable=False, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True, index=True)
    bill_number = Column(String(30), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), unique=True, nullable=False)
    subtotal = Column(Numeric(14, 2), default=0, nullable=False)
    tax_percent = Column(Numeric(7, 4), default=0)
    tax = Column(Numeric(14, 2), default=0, nullable=False)
    discount = Column(Numeric(14, 2), default=0, nullable=False)
    service_charge = Column(Numeric(14, 2), default=0)
    round_off = Column(Numeric(14, 2), default=0)
    total = Column(Numeric(14, 2), default=0, nullable=False)
    payment_method = Column(String(20), default="cash")
    payment_status = Column(String(20), default="paid")
    customer_name = Column(String(100))
    customer_phone = Column(String(20))
    notes = Column(Text)
    is_printed = Column(Integer, default=0)
    status = Column(String(20), nullable=False, default="active")
    cancelled_at = Column(DateTime)
    cancel_reason = Column(Text)
    cancelled_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    idempotency_key = Column(String(80), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    order = relationship("Order", back_populates="bill")
