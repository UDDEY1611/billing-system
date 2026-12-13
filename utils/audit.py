"""Audit logging helper for sensitive admin and security actions."""

import logging
from typing import Any, Optional

from fastapi import Request
from sqlalchemy.orm import Session

from models.audit_log import AuditLog

logger = logging.getLogger("snack_city.audit")


def log_audit(
    db: Optional[Session],
    action: str,
    user: Any = None,
    resource: Optional[str] = None,
    resource_id: Optional[Any] = None,
    details: Optional[str] = None,
    request: Optional[Request] = None,
) -> None:
    """Write an audit trail record without expiring caller ORM objects or breaking the request."""
    user_id = None
    username = None
    tenant_id = None
    restaurant_id = None
    is_super_admin = False
    if isinstance(user, dict):
        user_id = user.get("id")
        username = user.get("username") or user.get("email")
        tenant_id = user.get("tenant_id")
        restaurant_id = user.get("restaurant_id")
        is_super_admin = (user.get("role") or "").lower() in ("super_admin", "superadmin")
    elif user is not None:
        user_id = getattr(user, "id", None)
        username = getattr(user, "username", None) or getattr(user, "email", None)
        tenant_id = getattr(user, "tenant_id", None)
        restaurant_id = getattr(user, "restaurant_id", None)
        is_super_admin = bool(getattr(user, "is_super_admin", False))

    ip_address = None
    if request is not None:
        forwarded = request.headers.get("x-forwarded-for")
        ip_address = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else None)

    logger.info(
        "AUDIT action=%s user=%s resource=%s resource_id=%s ip=%s details=%s",
        action,
        username or user_id or "anonymous",
        resource or "-",
        resource_id if resource_id is not None else "-",
        ip_address or "-",
        details or "",
    )

    if db is None:
        return
    try:
        bind = db.get_bind()
        with Session(bind=bind) as audit_db:
            from config.database import set_pg_auth_lookup, set_pg_tenant_context

            if user_id is not None and (is_super_admin or restaurant_id is not None):
                set_pg_tenant_context(
                    audit_db,
                    tenant_id=tenant_id or "default",
                    restaurant_id=restaurant_id,
                    is_super_admin=is_super_admin,
                    user_id=user_id,
                )
            else:
                set_pg_auth_lookup(audit_db)
            entry = AuditLog(
                tenant_id=tenant_id,
                user_id=user_id,
                username=username,
                action=action,
                resource=resource,
                resource_id=str(resource_id) if resource_id is not None else None,
                details=details,
                ip_address=ip_address,
            )
            audit_db.add(entry)
            audit_db.commit()
    except Exception as exc:
        logger.warning("Failed to persist audit log entry: %s", exc)
