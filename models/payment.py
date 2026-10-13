from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    processed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    method = Column(String(20), default="cash", nullable=False)
    amount = Column(Float, default=0.0, nullable=False)
    reference = Column(String(100))
    status = Column(String(20), default="success")
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    order = relationship("Order", back_populates="payments")
    processed_by_user = relationship(
        "User",
        back_populates="payments",
        foreign_keys="[Payment.processed_by]",
    )
