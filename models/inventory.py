from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    unit = Column(String(20), default="pcs")
    quantity = Column(Float, default=0.0, nullable=False)
    reorder_level = Column(Float, default=0.0)
    cost_per_unit = Column(Float, default=0.0)
    supplier = Column(String(100))
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    menu_item = relationship("MenuItem", back_populates="inventory_links")
    movements = relationship("StockMovement", back_populates="inventory_item",
                             cascade="all, delete-orphan")


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    inventory_item_id = Column(Integer, ForeignKey("inventory_items.id"),
                               nullable=False, index=True)
    movement_type = Column(String(20), nullable=False)
    quantity = Column(Float, nullable=False)
    reason = Column(String(200))
    reference = Column(String(100))
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    inventory_item = relationship("InventoryItem", back_populates="movements")
