from typing import Optional
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from config.database import get_db, set_pg_auth_lookup, set_pg_tenant_context
from models.restaurant import Restaurant
from models.restaurant import RestaurantMembership
from models.user import User
from utils.security import decode_token, is_token_revoked


def _extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token:
            return token
    return request.cookies.get("access_token")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    token = _extract_token(request)
    if not token:
        return None

    payload = decode_token(token)
    if not payload:
        return None

    # Reject non-access tokens (e.g., password reset tokens)
    if payload.get("scope") == "pwd_reset" or payload.get("type", "access") != "access":
        return None

    set_pg_auth_lookup(db)
    if is_token_revoked(db, payload.get("jti")):
        return None

    sub = payload.get("sub") or payload.get("uid") or payload.get("email") or payload.get("username")
    if not sub:
        return None

    token_tenant_id = str(payload.get("tid") or "default")
    token_user_id = payload.get("uid")
    if token_user_id is None and (isinstance(sub, int) or (isinstance(sub, str) and sub.isdigit())):
        token_user_id = int(sub)
    if isinstance(token_user_id, str) and token_user_id.isdigit():
        token_user_id = int(token_user_id)
    if not isinstance(token_user_id, int) or token_user_id <= 0:
        return None

    user = db.query(User).filter(
        User.id == token_user_id,
        User.tenant_id == token_tenant_id,
    ).first()

    if not user or not getattr(user, "is_active", True):
        return None
    if get_tenant_id(user) != token_tenant_id:
        return None

    # Enforce session invalidation after password reset / password change
    token_tv = payload.get("tv")
    user_tv = getattr(user, "token_version", 1)
    if token_tv is not None and token_tv != user_tv:
        return None

    requested_restaurant_id = payload.get("restaurant_id")
    is_super_admin = bool(getattr(user, "is_super_admin", False))

    if is_super_admin:
        authorized_restaurant_id = requested_restaurant_id if requested_restaurant_id is not None else get_restaurant_id(user)
    else:
        memberships = (
            db.query(RestaurantMembership)
            .filter(
                RestaurantMembership.user_id == user.id,
                RestaurantMembership.is_active.is_(True),
            )
            .all()
        )

        selected = None
        if requested_restaurant_id is not None:
            selected = next(
                (
                    membership
                    for membership in memberships
                    if membership.restaurant_id == int(requested_restaurant_id)
                    and membership.tenant_id == token_tenant_id
                ),
                None,
            )
        if selected is None:
            selected = next(
                (
                    membership
                    for membership in memberships
                    if membership.restaurant_id == get_restaurant_id(user)
                    and membership.tenant_id == token_tenant_id
                ),
                None,
            )
        if selected is None and len(memberships) == 1:
            selected = memberships[0]
        if selected is None:
            return None
        authorized_restaurant_id = selected.restaurant_id

    if authorized_restaurant_id is None and not is_super_admin:
        return None

    # Context is derived by server-side membership validation, never by the browser alone.
    user.restaurant_id = authorized_restaurant_id
    set_pg_tenant_context(
        db,
        tenant_id=get_tenant_id(user),
        restaurant_id=authorized_restaurant_id,
        is_super_admin=is_super_admin,
        user_id=user.id,
    )

    return user


def _is_api_request(request: Request) -> bool:
    return (
        request.url.path.startswith("/api")
        or "/api/" in request.url.path
        or request.url.path.endswith("/api")
        or "application/json" in request.headers.get("accept", "")
    )


def require_login(
    request: Request,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    if not user:
        if not _is_api_request(request) and request.method == "GET":
            raise HTTPException(
                status_code=status.HTTP_307_TEMPORARY_REDIRECT,
                headers={"Location": "/login"},
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Enforce restaurant suspension status for non-super-admin accounts
    if not getattr(user, "is_super_admin", False):
        tid = get_tenant_id(user)
        rest = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
        if rest and (getattr(rest, "status", "active") or "active").lower() == "suspended":
            if not _is_api_request(request) and request.method == "GET":
                raise HTTPException(
                    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
                    headers={"Location": "/login?suspended=1"},
                )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Restaurant account is suspended. Please contact platform support.",
            )

    return user


def get_tenant_id(user) -> str:
    """Resolve the authoritative tenant_id for the authenticated user."""
    if isinstance(user, dict):
        return user.get("tenant_id") or "default"
    return getattr(user, "tenant_id", None) or "default"


def get_restaurant_id(user) -> Optional[int]:
    """Resolve the authoritative numeric restaurant_id for the authenticated user."""
    if isinstance(user, dict):
        return user.get("restaurant_id")
    return getattr(user, "restaurant_id", None)


def resolve_authorized_membership(
    db: Session,
    user: User,
    requested_tenant_id: Optional[str] = None,
    requested_restaurant_id: Optional[int] = None,
) -> Optional[RestaurantMembership]:
    """Resolve and validate a membership from server-side state."""
    if getattr(user, "is_super_admin", False):
        return None

    tenant_id = requested_tenant_id or get_tenant_id(user)
    memberships = (
        db.query(RestaurantMembership)
        .filter(
            RestaurantMembership.user_id == user.id,
            RestaurantMembership.tenant_id == tenant_id,
            RestaurantMembership.is_active.is_(True),
        )
        .all()
    )

    if requested_restaurant_id is not None:
        return next(
            (
                membership
                for membership in memberships
                if membership.restaurant_id == int(requested_restaurant_id)
            ),
            None,
        )
    if len(memberships) == 1:
        return memberships[0]
    return next(
        (
            membership
            for membership in memberships
            if membership.restaurant_id == get_restaurant_id(user)
        ),
        None,
    )


def require_super_admin(user: User = Depends(require_login)) -> User:
    """Strict guard for Platform Super Admin endpoints (owners & staff rejected)."""
    user_role = (getattr(user, "role", "") or "").lower()
    if user_role in ("super_admin", "superadmin"):
        return user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied. Platform Super Admin privileges required.",
    )


def require_admin(user: User = Depends(require_login)) -> User:
    """Strict guard for Admin-only endpoints (blocks staff, managers, cashiers, kitchen/KDS)."""
    user_role = (getattr(user, "role", "") or "").lower()
    if user_role in ("admin", "owner", "super_admin", "superadmin") and bool(getattr(user, "is_admin", False)):
        return user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied. Administrator privileges required.",
    )


def require_role(*roles):
    """Enforces restaurant-level RBAC. Owner / Admin always has full restaurant access."""
    def role_checker(user: User = Depends(require_login)) -> User:
        user_role = (getattr(user, "role", "") or "staff").lower()
        is_admin = getattr(user, "is_admin", False)

        if is_admin or user_role in ("admin", "owner", "super_admin", "superadmin"):
            return user

        normalized_roles = {r.lower() for r in roles}
        if user_role in normalized_roles:
            return user

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. Requires one of roles: {', '.join(roles)}",
        )
    return role_checker


def require_work_role(*roles):
    """Require an explicit work-area role; unlike require_role this is strict."""
    normalized_roles = {r.lower() for r in roles}

    def role_checker(user: User = Depends(require_login)) -> User:
        user_role = (getattr(user, "role", "") or "staff").lower()
        if getattr(user, "is_super_admin", False) or user_role in normalized_roles:
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account does not have access to this work area.",
        )

    return role_checker


def role_home(user: User) -> str:
    role = (getattr(user, "role", "") or "staff").lower()
    if role == "kitchen":
        return "/orders/kitchen"
    if role == "staff":
        return "/orders/running"
    if role == "cashier":
        return "/orders/pos"
    return "/dashboard"
