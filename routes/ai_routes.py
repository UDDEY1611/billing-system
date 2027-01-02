from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, constr
from sqlalchemy.orm import Session

from ai.forecasting import daily_revenue_forecast
from ai.inventory import low_stock_and_reorder
from ai.reports import ai_sales_report
from ai.sales_assistant import sales_assistant
from ai.rag_chat import (
    ChatAccessDenied,
    ChatProviderUnavailable,
    generate_answer,
    generate_public_answer,
    retrieve_live_context,
)
from config.database import get_db
from dependencies.auth import get_tenant_id, require_work_role
from models.user import User
from utils.rate_limit import client_ip, rate_limiter

router = APIRouter(prefix="/api/ai", tags=["ai"])


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=2, max_length=1200)
    page_context: str | None = Field(default=None, max_length=200)
    history: list[constr(max_length=300)] = Field(default_factory=list, max_length=6)


@router.post("/public-chat")
async def public_chat_endpoint(payload: ChatRequest, request: Request):
    try:
        rate_limiter.check(f"ai-public-chat:{client_ip(request)}", max_requests=10, window_seconds=60)
        history = [str(item).strip()[:300] for item in payload.history if str(item).strip()]
        answer = await generate_public_answer(payload.question, history[-4:])
    except ChatProviderUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"answer": answer, "sources": [], "role": "guest"}


@router.post("/chat")
async def chat_endpoint(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("admin", "owner", "manager", "cashier", "staff", "kitchen")),
):
    role = (user.role or "staff").casefold().strip()
    tenant_id = get_tenant_id(user)
    try:
        rate_limiter.check(f"ai-chat:{tenant_id}:{user.id}", max_requests=20, window_seconds=60)
        context, sources = retrieve_live_context(db, user, payload.question, payload.page_context)
        history = [str(item).strip()[:300] for item in payload.history if str(item).strip()]
        answer = await generate_answer(payload.question, role, context, history[-4:])
    except ChatAccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ChatProviderUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"answer": answer, "sources": sources, "role": role}


@router.get("/sales-assistant")
def sales_assistant_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return sales_assistant(db, get_tenant_id(user))


@router.get("/forecast")
def forecast_endpoint(
    days: int = Query(default=14, ge=7, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return daily_revenue_forecast(db, get_tenant_id(user), days)


@router.get("/inventory-demand")
def inventory_demand_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return low_stock_and_reorder(db, get_tenant_id(user))


@router.get("/sales-report")
def sales_report_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    return ai_sales_report(db, get_tenant_id(user))
