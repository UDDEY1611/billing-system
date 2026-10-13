from sqlalchemy import Column, Integer, String, Float, Boolean
from sqlalchemy.orm import relationship
from config.database import Base


class Tax(Base):
    __tablename__ = "taxes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)
    percent = Column(Float, nullable=False, default=5.0)
    is_active = Column(Boolean, default=True, nullable=False)

    items = relationship("MenuItem", back_populates="tax")
