from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text, Boolean
from sqlalchemy.orm import relationship
from config.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(30), unique=True, nullable=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    table_id = Column(Integer, ForeignKey("dining_tables.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    order_type = Column(String(20), default="dine-in", nullable=False)
    status = Column(String(20), default="pending", nullable=False, index=True)
    subtotal = Column(Float, default=0.0, nullable=False)
    tax_amount = Column(Float, default=0.0, nullable=False)
    discount = Column(Float, default=0.0, nullable=False)
    service_charge = Column(Float, default=0.0, nullable=False)
    total_amount = Column(Float, default=0.0, nullable=False)
    notes = Column(Text)
    is_paid = Column(Boolean, default=False, nullable=False)
    bill_id = Column(Integer, nullable=True, index=True)
    billed_at = Column(DateTime, nullable=True)
    bill_details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    customer = relationship("Customer", back_populates="orders")
    table = relationship("DiningTable", back_populates="orders")
    user = relationship("User", back_populates="orders")
    items = relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderItem.id",
    )
    bill = relationship("Bill", back_populates="order", uselist=False)
    payments = relationship("Payment", back_populates="order")


from models.order_item import OrderItem