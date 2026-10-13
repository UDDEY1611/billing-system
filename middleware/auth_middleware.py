"""Redirect unauthenticated browsers to /login."""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import RedirectResponse

from utils.security import decode_token

# Paths that don't require auth
PUBLIC_PREFIXES = (
    "/login",
    "/register",
    "/logout",
    "/static",
    "/health",
    "/version",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/api/auth",
    "/favicon.ico",
)


class LoginMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # Allow public paths
        if any(path == p or path.startswith(p + "/") or path == p
               for p in PUBLIC_PREFIXES):
            return await call_next(request)
        if path == "/":
            return await call_next(request)

        token = request.cookies.get("access_token")
        user = decode_token(token) if token else None

        if not user:
            # API clients get 401 JSON, browsers get redirect
            if path.startswith("/api/"):
                from starlette.responses import JSONResponse
                return JSONResponse({"detail": "Not authenticated"}, status_code=401)
            return RedirectResponse("/login", status_code=302)

        # Make user available to handlers
        request.state.user = {
            "id": user.get("uid") if isinstance(user, dict) and user.get("uid") is not None else user.get("sub") if isinstance(user, dict) else None,
            "username": user.get("email") or user.get("sub") if isinstance(user, dict) else None,
            "role": user.get("role") if isinstance(user, dict) else None,
        }
        return await call_next(request)