from datetime import datetime
from sqlalchemy import Column, Integer, String, Numeric, DateTime, Text, UniqueConstraint, ForeignKey
from sqlalchemy.orm import relationship
from config.database import Base


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "phone", name="uq_customers_tenant_phone"),
    )

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(64), default="default", nullable=False, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    phone = Column(String(20), nullable=True, index=True)
    email = Column(String(120), nullable=True, index=True)
    address = Column(Text)
    loyalty_points = Column(Integer, default=0, nullable=False)
    total_spent = Column(Numeric(14, 2), default=0, nullable=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = relationship("Order", back_populates="customer")
