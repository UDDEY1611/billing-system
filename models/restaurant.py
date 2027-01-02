from datetime import datetime
from sqlalchemy import JSON, Column, Integer, String, Numeric, Boolean, Text, DateTime, UniqueConstraint, ForeignKey
from sqlalchemy.orm import relationship
from config.database import Base


class Restaurant(Base):
    __tablename__ = "restaurant"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(64), unique=True, default="default", nullable=False, index=True)
    owner_id = Column(Integer, nullable=True)
    name = Column(String(100), default="Bizflow", nullable=False)
    tagline = Column(String(150))
    address = Column(Text)
    phone = Column(String(20))
    email = Column(String(120))
    gst_number = Column(String(30))
    fssai_number = Column(String(30))
    tax_percent = Column(Numeric(7, 4), default=5, nullable=False)
    service_charge_percent = Column(Numeric(7, 4), default=0)
    parcel_charge_default = Column(Numeric(14, 2), default=0, nullable=False)
    currency_symbol = Column(String(5), default="₹")
    logo_url = Column(String(255))
    upi_id = Column(String(120), nullable=True)
    upi_qr_url = Column(String(255), nullable=True)
    receipt_footer = Column(Text, default="Thank you! Visit again.")
    is_open = Column(Boolean, default=True)
    device_config = Column(JSON, nullable=False, default=dict)

    # Multi-restaurant SaaS lifecycle & onboarding state
    status = Column(String(20), default="active", nullable=False, index=True)
    setup_completed = Column(Boolean, default=False, nullable=False)
    setup_step = Column(Integer, default=1, nullable=False)
    plan_code = Column(String(40), default="free_trial", nullable=False)
    subscription_status = Column(String(30), default="trial", nullable=False)
    trial_ends_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    subscriptions = relationship("RestaurantSubscription", back_populates="restaurant", cascade="all, delete-orphan")


class RestaurantMembership(Base):
    """Authorized membership for a user across one or more restaurants."""

    __tablename__ = "restaurant_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "restaurant_id", name="uq_membership_user_restaurant"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    restaurant_id = Column(
        Integer,
        ForeignKey("restaurant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id = Column(String(64), nullable=False, index=True)
    role = Column(String(50), nullable=False, default="staff")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
