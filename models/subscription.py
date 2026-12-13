from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Numeric, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from config.database import Base


class SubscriptionPlan(Base):
    """SaaS subscription plan catalog (payment gateway integration disabled by default)."""

    __tablename__ = "subscription_plans"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(80), nullable=False)
    description = Column(Text, nullable=True)
    price_monthly = Column(Numeric(14, 2), default=0, nullable=False)
    max_staff = Column(Integer, default=10, nullable=False)
    max_menu_items = Column(Integer, default=200, nullable=False)
    max_tables = Column(Integer, default=50, nullable=False)
    trial_days = Column(Integer, default=14, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    subscriptions = relationship("RestaurantSubscription", back_populates="plan")


class RestaurantSubscription(Base):
    """Per-restaurant subscription state and history."""

    __tablename__ = "restaurant_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(String(64), nullable=False, index=True)
    plan_id = Column(Integer, ForeignKey("subscription_plans.id"), nullable=True)
    plan_code = Column(String(40), default="free_trial", nullable=False)
    status = Column(String(30), default="trial", nullable=False, index=True)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    trial_ends_at = Column(DateTime, nullable=True)
    current_period_end = Column(DateTime, nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)

    restaurant = relationship("Restaurant", back_populates="subscriptions")
    plan = relationship("SubscriptionPlan", back_populates="subscriptions")
