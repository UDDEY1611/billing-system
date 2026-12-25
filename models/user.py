from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import relationship
from config.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(64), default="default", nullable=False, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100))
    email = Column(String(120), unique=True, nullable=True)
    phone = Column(String(20))
    role = Column(String, default="owner", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=True, nullable=False)
    token_version = Column(Integer, default=1, nullable=False)
    last_login = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = relationship("Order", back_populates="created_by_user", foreign_keys="Order.created_by")
    payments = relationship("Payment", back_populates="processed_by_user")

    @hybrid_property
    def is_admin(self) -> bool:
        return (self.role or "").lower() in ("admin", "owner", "super_admin", "superadmin")

    @hybrid_property
    def is_super_admin(self) -> bool:
        return (self.role or "").lower() in ("super_admin", "superadmin")
