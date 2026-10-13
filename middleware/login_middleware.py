from urllib.parse import quote

from fastapi import Request, status
from fastapi.responses import RedirectResponse, JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from utils.security import decode_token


PUBLIC_PATHS = {
    "/", "/login", "/register", "/logout", "/sw.js", "/favicon.ico",
    "/api/auth/login", "/api/auth/register",
    "/forgot-password", "/reset-password",
    "/api/auth/forgot-password", "/api/auth/reset-password",
    "/docs", "/redoc", "/openapi.json", "/health", "/version",
}
PUBLIC_PREFIXES = ("/static/",)


class LoginMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
            return await call_next(request)

        token = request.cookies.get("access_token")
        if not token:
            auth_header = request.headers.get("authorization")
            if auth_header and auth_header.lower().startswith("bearer "):
                token = auth_header.split(" ", 1)[1].strip()

        payload = decode_token(token) if token else None

        if payload is None:
            is_api = (
                path.startswith("/api/")
                or "/api" in path
                or request.headers.get("accept", "").startswith("application/json")
            )
            if is_api:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": "Not authenticated"},
                )
            next_url = quote(str(request.url.path), safe="")
            return RedirectResponse(
                url=f"/login?next={next_url}",
                status_code=302,
            )

        request.state.user = {
            "id": payload.get("uid") if payload.get("uid") is not None else payload.get("sub"),
            "username": payload.get("email") or payload.get("sub"),
            "role": payload.get("role") or "staff",
        }
        return await call_next(request)
