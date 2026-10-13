"""
Auth dependencies for protecting routes.
"""

from fastapi import Request, HTTPException, status


def get_current_user(request: Request) -> dict | None:
    """Read the current user from request.state (set by LoginMiddleware)."""
    return getattr(request.state, "user", None)


def require_login(request: Request) -> dict:
    """Raise 401 if the user is not authenticated."""
    user = get_current_user(request)
    if not user or not user.get("username"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    return user


def require_role(*allowed_roles: str):
    """Dependency factory: require the user to have one of the given roles."""
    def _checker(request: Request) -> dict:
        user = require_login(request)
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role: {', '.join(allowed_roles)}",
            )
        return user
    return _checker
