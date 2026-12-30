from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from config.database import Base


class AdminChatMessage(Base):
    """Persisted conversation history for the Admin-only AI Assistant."""

    __tablename__ = "admin_chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(64), default="default", nullable=False, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurant.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    payload_json = Column(Text, nullable=True)  # JSON metadata: period, table, chart, intent
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
