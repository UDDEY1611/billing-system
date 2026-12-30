from datetime import datetime
from sqlalchemy import Column, Integer, String, Numeric, ForeignKey, DateTime, Text, Boolean, UniqueConstraint
from sqlalchemy.orm import relationship
from config.database import Base


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("tenant_id", "order_number", name="uq_orders_tenant_num"),
    )

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(30), nullable=True, index=True)
    kot_number = Column(String(30), nullable=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    table_id = Column(Integer, ForeignKey("dining_tables.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    order_type = Column(String(20), default="dine-in", nullable=False)
    status = Column(String(20), default="pending", nullable=False, index=True)
    subtotal = Column(Numeric(14, 2), default=0, nullable=False)
    tax_amount = Column(Numeric(14, 2), default=0, nullable=False)
    discount = Column(Numeric(14, 2), default=0, nullable=False)
    service_charge = Column(Numeric(14, 2), default=0, nullable=False)
    total_amount = Column(Numeric(14, 2), default=0, nullable=False)
    notes = Column(Text)
    is_paid = Column(Boolean, default=False, nullable=False)
    bill_id = Column(Integer, nullable=True)
    billed_at = Column(DateTime, nullable=True)
    bill_details = Column(Text, nullable=True)
    tenant_id = Column(String(64), default="default", nullable=False, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    handover_status = Column(String(20), default="cashier_queue", nullable=False, index=True)
    handed_over_at = Column(DateTime, nullable=True)
    handed_over_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    returned_at = Column(DateTime, nullable=True)
    return_reason = Column(String(500), nullable=True)

    customer = relationship("Customer", back_populates="orders")
    table = relationship("DiningTable", back_populates="orders")
    created_by_user = relationship("User", back_populates="orders", foreign_keys=[created_by])
    items = relationship("OrderItem", back_populates="order",
                         cascade="all, delete-orphan", order_by="OrderItem.id")
    bill = relationship("Bill", back_populates="order", uselist=False)
    payments = relationship("Payment", back_populates="order")
