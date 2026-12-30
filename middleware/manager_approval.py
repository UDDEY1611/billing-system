"""Stage manager edits to restaurant master data for owner/admin review."""

import base64
import json

from fastapi.responses import JSONResponse

from config.database import SessionLocal, clear_pg_tenant_context, set_pg_auth_lookup, set_pg_tenant_context
from dependencies.auth import resolve_authorized_membership
from models.approval import ApprovalRequest
from models.user import User
from utils.security import decode_token, get_password_hash

MANAGED_PREFIXES = (
    "/menu", "/categories", "/inventory", "/tables", "/customers",
    "/settings", "/devices", "/orders", "/bills", "/payments", "/api/staff",
)
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_APPROVAL_BODY = 2 * 1024 * 1024


async def manager_approval_gate(request, call_next):
    if request.method not in WRITE_METHODS or not request.url.path.startswith(MANAGED_PREFIXES):
        return await call_next(request)

    auth_header = request.headers.get("authorization", "")
    token = None
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
    if not token:
        token = request.cookies.get("access_token")
    payload = decode_token(token) if token else None
    if not payload or payload.get("type", "access") != "access":
        return await call_next(request)

    try:
        user_id = int(payload.get("uid") or payload.get("sub"))
    except (TypeError, ValueError):
        return await call_next(request)
    tenant_id = str(payload.get("tid") or "default")

    db = SessionLocal()
    try:
        set_pg_auth_lookup(db)
        actor = db.query(User).filter(User.id == user_id, User.tenant_id == tenant_id).first()
        if not actor or not actor.is_active or (payload.get("tv") is not None and payload.get("tv") != actor.token_version):
            return await call_next(request)
        if (actor.role or "").lower() != "manager":
            return await call_next(request)
        membership = resolve_authorized_membership(db, actor, requested_tenant_id=tenant_id)
        if membership is None:
            return JSONResponse({"detail": "No active restaurant membership is available."}, status_code=403)
        set_pg_tenant_context(db, tenant_id=tenant_id, restaurant_id=membership.restaurant_id, user_id=actor.id)

        raw_body = await request.body()
        if len(raw_body) > MAX_APPROVAL_BODY:
            return JSONResponse({"detail": "This change is too large to submit for approval."}, status_code=413)
        content_type = request.headers.get("content-type", "application/json")
        body_text = raw_body.decode("utf-8", errors="strict")
        encoded = False
        # Staff creation includes a password. Keep only its one-way hash in the
        # approval record; the admin-only replay endpoint accepts that hash.
        if request.url.path == "/api/staff" and request.method == "POST" and "application/json" in content_type:
            try:
                staff_payload = json.loads(body_text)
            except (TypeError, ValueError):
                return JSONResponse({"detail": "Invalid staff account request."}, status_code=400)
            if isinstance(staff_payload, dict) and staff_payload.get("password"):
                staff_payload["password_hash"] = get_password_hash(str(staff_payload.pop("password")))
                body_text = json.dumps(staff_payload, separators=(",", ":"))
        if "multipart/form-data" in content_type:
            body_text = base64.b64encode(raw_body).decode("ascii")
            encoded = True
        item = ApprovalRequest(
            tenant_id=tenant_id,
            submitted_by_id=actor.id,
            submitted_by_name=actor.full_name or actor.username,
            method=request.method,
            path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
            content_type=("base64:" if encoded else "") + content_type,
            body=body_text,
            status="pending",
        )
        db.add(item)
        db.commit()
        return JSONResponse(
            {"status": "pending_approval", "approval_id": item.id, "message": "Sent to owner/admin for approval."},
            status_code=202,
        )
    except UnicodeDecodeError:
        return JSONResponse({"detail": "Could not safely stage this change for approval."}, status_code=400)
    finally:
        clear_pg_tenant_context(db)
        db.close()
