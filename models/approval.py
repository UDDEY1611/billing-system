from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text

from config.database import Base


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(64), nullable=False, index=True)
    submitted_by_id = Column(Integer, nullable=False, index=True)
    submitted_by_name = Column(String(120), nullable=False)
    method = Column(String(10), nullable=False)
    path = Column(String(300), nullable=False)
    content_type = Column(String(120), nullable=False, default="application/json")
    body = Column(Text, nullable=False, default="")
    status = Column(String(20), nullable=False, default="pending", index=True)
    reviewed_by_id = Column(Integer, nullable=True)
    reviewer_note = Column(String(500), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    reviewed_at = Column(DateTime, nullable=True)
