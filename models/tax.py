from sqlalchemy import Column, Integer, String, Numeric, Boolean, UniqueConstraint, ForeignKey
from sqlalchemy.orm import relationship
from config.database import Base


class Tax(Base):
    __tablename__ = "taxes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_taxes_tenant_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(64), default="default", nullable=False, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(50), nullable=False)
    percent = Column(Numeric(7, 4), nullable=False, default=5)
    is_active = Column(Boolean, default=True, nullable=False)

    items = relationship("MenuItem", back_populates="tax")
