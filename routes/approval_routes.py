import base64
import json
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_work_role
from models.approval import ApprovalRequest
from models.user import User

router = APIRouter(tags=["approvals"])
templates = Jinja2Templates(directory="templates")


def _serialize(item: ApprovalRequest) -> dict:
    if item.content_type.startswith("base64:"):
        details = "[file attachment]"
    else:
        details = item.body
        # Never show submitted credentials in the admin approval UI or API.
        try:
            parsed = json.loads(details)
            if isinstance(parsed, dict):
                for key in ("password", "password_hash", "hashed_password"):
                    if key in parsed:
                        parsed[key] = "[protected]"
                details = json.dumps(parsed, ensure_ascii=False, indent=2)
        except (TypeError, ValueError):
            pass
    return {
        "id": item.id,
        "submitted_by_id": item.submitted_by_id,
        "submitted_by": item.submitted_by_name,
        "method": item.method,
        "path": item.path,
        "content_type": item.content_type.removeprefix("base64:"),
        "body": details,
        "status": item.status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "reviewed_by_id": item.reviewed_by_id,
        "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
        "reviewer_note": item.reviewer_note,
    }


@router.get("/approvals", response_class=HTMLResponse, include_in_schema=False)
def approvals_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("owner", "admin")),
):
    rows = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.tenant_id == get_tenant_id(user))
        .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
        .limit(100)
        .all()
    )
    return templates.TemplateResponse(
        request=request,
        name="approvals.html",
        context={"user": user, "requests": [_serialize(row) for row in rows]},
    )


@router.get("/api/approvals")
def api_approvals(
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("owner", "admin")),
):
    rows = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.tenant_id == get_tenant_id(user))
        .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
        .limit(100)
        .all()
    )
    return [_serialize(row) for row in rows]


@router.post("/api/approvals/{approval_id}/decision")
async def api_decide_approval(
    approval_id: int,
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("owner", "admin")),
):
    approve = payload.get("approve") is True
    item = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.id == approval_id, ApprovalRequest.tenant_id == get_tenant_id(user))
        .with_for_update()
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if item.status != "pending":
        raise HTTPException(status_code=409, detail="This request has already been reviewed")

    if approve:
        encoded = item.content_type.startswith("base64:")
        content_type = item.content_type.removeprefix("base64:")
        body = base64.b64decode(item.body) if encoded else item.body.encode("utf-8")
        headers = {"content-type": content_type}
        authorization = request.headers.get("authorization")
        cookies = {}
        if authorization:
            headers["authorization"] = authorization
        elif request.cookies.get("access_token"):
            cookies["access_token"] = request.cookies["access_token"]
        transport = httpx.ASGITransport(app=request.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://approval.internal") as client:
            result = await client.request(item.method, item.path, content=body, headers=headers, cookies=cookies)
        if result.status_code >= 400:
            detail = result.text[:500] or f"Change failed with status {result.status_code}"
            raise HTTPException(status_code=409, detail=f"Could not apply request: {detail}")
        item.status = "approved"
    else:
        item.status = "rejected"
    item.reviewed_by_id = user.id
    item.reviewer_note = str(payload.get("note") or "").strip()[:500] or None
    item.reviewed_at = datetime.utcnow()
    db.commit()
    return {"id": item.id, "status": item.status, "message": "Change applied." if approve else "Request rejected."}
