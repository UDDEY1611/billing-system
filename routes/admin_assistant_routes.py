import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ai.admin_chatbot import SUGGESTED_QUESTIONS, answer_admin_query
from config.database import get_db
from dependencies.auth import get_restaurant_id, get_tenant_id, require_admin
from models.admin_chat import AdminChatMessage
from models.user import User
from utils.audit import log_audit
from utils.timezone import format_local_datetime

router = APIRouter(prefix="/api/admin-assistant", tags=["admin-assistant"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)


def _serialize_message(msg: AdminChatMessage) -> dict:
    payload: Optional[dict] = None
    if msg.payload_json:
        try:
            payload = json.loads(msg.payload_json)
        except Exception:
            payload = None
    return {
        "id": msg.id,
        "role": msg.role,
        "content": msg.content,
        "period": (payload or {}).get("period"),
        "intent": (payload or {}).get("intent"),
        "table": (payload or {}).get("table"),
        "chart": (payload or {}).get("chart"),
        "created_at": format_local_datetime(msg.created_at, "%I:%M %p") if msg.created_at else "",
    }


@router.get("/suggestions")
def get_suggestions(
    user: User = Depends(require_admin),
):
    return {"suggestions": SUGGESTED_QUESTIONS}


@router.get("/history")
def get_chat_history(
    limit: int = 50,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    tid = get_tenant_id(user)
    safe_limit = max(1, min(limit, 100))
    rows = (
        db.query(AdminChatMessage)
        .filter(
            AdminChatMessage.tenant_id == tid,
            AdminChatMessage.user_id == user.id,
        )
        .order_by(AdminChatMessage.id.desc())
        .limit(safe_limit)
        .all()
    )
    rows.reverse()
    return {"messages": [_serialize_message(r) for r in rows]}


@router.delete("/history")
def clear_chat_history(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    tid = get_tenant_id(user)
    deleted = (
        db.query(AdminChatMessage)
        .filter(
            AdminChatMessage.tenant_id == tid,
            AdminChatMessage.user_id == user.id,
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    log_audit(
        db,
        "ADMIN_CHATBOT_HISTORY_CLEARED",
        user=user,
        resource="admin_chat_messages",
        details=f"deleted={deleted}",
        request=request,
    )
    return {"status": "success", "deleted": int(deleted)}


@router.post("/chat")
def admin_chat(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    question = payload.message.strip()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question cannot be empty.",
        )

    tid = get_tenant_id(user)
    rid = get_restaurant_id(user)

    try:
        result = answer_admin_query(db, tid, question)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process business query. Please try again.",
        ) from exc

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

    return _serialize_message(assistant_msg)
