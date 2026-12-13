from datetime import datetime
from sqlalchemy import Column, Integer, String, Numeric, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(64), default="default", nullable=False, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    processed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    method = Column(String(20), default="cash", nullable=False)
    amount = Column(Numeric(14, 2), default=0, nullable=False)
    reference = Column(String(100))
    status = Column(String(20), default="success")
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    order = relationship("Order", back_populates="payments")
    processed_by_user = relationship("User", back_populates="payments")
