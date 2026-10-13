from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, Boolean, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    description = Column(Text)
    sku = Column(String(50), unique=True, nullable=True, index=True)
    price = Column(Float, nullable=False, default=0.0)
    cost_price = Column(Float, default=0.0)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    tax_id = Column(Integer, ForeignKey("taxes.id"), nullable=True)
    image_url = Column(String(255))
    is_available = Column(Boolean, default=True, nullable=False)
    is_veg = Column(Boolean, default=True, nullable=False)
    preparation_time = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    category = relationship("Category", back_populates="items")
    tax = relationship("Tax", back_populates="items")
    order_items = relationship("OrderItem", back_populates="menu_item")
    inventory_links = relationship("InventoryItem", back_populates="menu_item")
