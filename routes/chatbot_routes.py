import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ai.admin_chatbot import SUGGESTED_QUESTIONS as ADMIN_SUGGESTIONS
from ai.admin_chatbot import answer_admin_query
from ai.public_chatbot import (
    STAFF_SUGGESTIONS,
    VISITOR_SUGGESTIONS,
    answer_staff_general_query,
    answer_visitor_query,
)
from config.database import get_db
from dependencies.auth import get_current_user, get_restaurant_id, get_tenant_id
from models.admin_chat import AdminChatMessage
from models.user import User
from utils.audit import log_audit
from utils.timezone import format_local_datetime

router = APIRouter(prefix="/api/chatbot", tags=["chatbot"])


class ChatbotRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)


def _is_verified_admin(user: Optional[User]) -> bool:
    if not user:
        return False
    role = (getattr(user, "role", "") or "").lower()
    return role in ("admin", "owner", "super_admin", "superadmin") and bool(getattr(user, "is_admin", False))


@router.get("/context")
def get_chatbot_context(
    user: Optional[User] = Depends(get_current_user),
):
    """Return server-verified chatbot capabilities and suggestions for the current caller."""
    if not user:
        return {
            "authenticated": False,
            "access_level": "visitor",
            "is_admin": False,
            "role": "visitor",
            "title": "UH Billing Assistant",
            "subtitle": "Website & Service Guide",
            "badge": "VISITOR",
            "welcome_message": (
                "Welcome to **UH Billing System**! Ask me general questions about our POS features, "
                "Kitchen Display, or how to get started."
            ),
            "suggestions": VISITOR_SUGGESTIONS,
            "has_history": False,
        }

    if _is_verified_admin(user):
        return {
            "authenticated": True,
            "access_level": "admin",
            "is_admin": True,
            "role": getattr(user, "role", "admin"),
            "title": "Admin AI Assistant",
            "subtitle": "Sales, Revenue, Inventory & Insights",
            "badge": "ADMIN",
            "welcome_message": (
                "Hello Admin! Ask me anything about **sales**, **revenue**, **top products**, "
                "**low stock**, **customers**, **payments**, or **invoices**."
            ),
            "suggestions": ADMIN_SUGGESTIONS,
            "has_history": True,
        }

    role = (getattr(user, "role", "staff") or "staff").lower()
    role_label = role.capitalize()
    return {
        "authenticated": True,
        "access_level": "staff",
        "is_admin": False,
        "role": role,
        "title": "POS Help Assistant",
        "subtitle": f"{role_label} Operations Guide",
        "badge": role.upper(),
        "welcome_message": (
            f"Hello **{getattr(user, 'username', role_label)}**! I can help with general POS navigation and workflow questions. "
            "Confidential sales, revenue, and admin reports are restricted to Admin users."
        ),
        "suggestions": STAFF_SUGGESTIONS,
        "has_history": False,
    }


@router.post("/chat")
def chatbot_message(
    payload: ChatbotRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user),
):
    """Role-aware chatbot endpoint. Strictly verifies user role on the server."""
    question = payload.message.strip()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question cannot be empty.",
        )

    # 1. Website Visitor (unauthenticated)
    if not user:
        res = answer_visitor_query(question)
        return {
            "id": None,
            "role": "assistant",
            "access_level": "visitor",
            "content": res["content"],
            "period": res["period"],
            "intent": res["intent"],
            "table": None,
            "chart": None,
            "created_at": "",
        }

    # 2. Authenticated Non-Admin (staff, manager, cashier, kitchen)
    if not _is_verified_admin(user):
        role = (getattr(user, "role", "staff") or "staff").lower()
        res = answer_staff_general_query(question, role)
        return {
            "id": None,
            "role": "assistant",
            "access_level": "staff",
            "content": res["content"],
            "period": res["period"],
            "intent": res["intent"],
            "table": None,
            "chart": None,
            "created_at": "",
        }

    # 3. Authenticated Admin (admin, owner, super_admin, superadmin)
    tid = get_tenant_id(user)
    rid = get_restaurant_id(user)
    result = answer_admin_query(db, tid, question)

    user_msg = AdminChatMessage(
        tenant_id=tid,
        restaurant_id=rid,
        user_id=user.id,
        role="user",
        content=question,
    )
    meta = {
        "period": result.get("period"),
        "intent": result.get("intent"),
        "table": result.get("table"),
        "chart": result.get("chart"),
    }
    assistant_msg = AdminChatMessage(
        tenant_id=tid,
        restaurant_id=rid,
        user_id=user.id,
        role="assistant",
        content=result["answer"],
        payload_json=json.dumps(meta, ensure_ascii=False),
    )
    db.add(user_msg)
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    log_audit(
        db,
        "ADMIN_CHATBOT_QUERY",
        user=user,
        resource="admin_chat_messages",
        resource_id=assistant_msg.id,
        details=f"intent={result.get('intent', 'unknown')}",
        request=request,
    )

    return {
        "id": assistant_msg.id,
        "role": "assistant",
        "access_level": "admin",
        "content": assistant_msg.content,
        "period": meta["period"],
        "intent": meta["intent"],
        "table": meta["table"],
        "chart": meta["chart"],
        "created_at": format_local_datetime(assistant_msg.created_at, "%I:%M %p") if assistant_msg.created_at else "",
    }
