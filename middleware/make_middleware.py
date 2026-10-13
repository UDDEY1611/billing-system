"""
make_middleware.py — deletes and recreates middleware/ cleanly.

Run from project root:
    python make_middleware.py
"""

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

MW = ROOT / "middleware"
UTILS = ROOT / "utils"

print("=" * 60)
print(f"Project root: {ROOT}")
print("=" * 60)

# ---------------------------------------------------------------------------
# 1. Show current state
# ---------------------------------------------------------------------------
print("\n[1/4] BEFORE — contents of middleware/ folder:")
if MW.exists():
    for f in sorted(MW.iterdir()):
        size = f.stat().st_size if f.is_file() else "<dir>"
        # Show with repr() so hidden chars / .txt are visible
        print(f"     {repr(f.name):<50} {size}")
else:
    print("     (middleware/ doesn't exist)")

# ---------------------------------------------------------------------------
# 2. Delete and recreate
# ---------------------------------------------------------------------------
print("\n[2/4] Recreating middleware/ folder...")
if MW.exists():
    shutil.rmtree(MW)
MW.mkdir(parents=True, exist_ok=True)
UTILS.mkdir(parents=True, exist_ok=True)
print("     Done.")

# ---------------------------------------------------------------------------
# 3. Write files
# ---------------------------------------------------------------------------
print("\n[3/4] Writing files...")

init_py = """from middleware.login_middleware import LoginMiddleware
from middleware.logging_middleware import RequestLoggingMiddleware

__all__ = ["LoginMiddleware", "RequestLoggingMiddleware"]
"""

login_py = '''"""
Login middleware.
"""

from urllib.parse import quote

from fastapi import Request, status
from fastapi.responses import RedirectResponse, JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from utils.security import decode_token


PUBLIC_PATHS = {"/", "/login", "/logout", "/favicon.ico",
                "/docs", "/redoc", "/openapi.json", "/health", "/version"}
PUBLIC_PREFIXES = ("/static/",)


class LoginMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
            return await call_next(request)

        token = request.cookies.get("access_token")
        payload = decode_token(token) if token else None

        if payload is None:
            if path.startswith("/api/"):
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": "Not authenticated"},
                )
            next_url = quote(str(request.url.path), safe="")
            return RedirectResponse(url=f"/login?next={next_url}", status_code=302)

        request.state.user = {
            "id": payload.get("uid"),
            "username": payload.get("sub"),
            "role": payload.get("role"),
        }
        return await call_next(request)
'''

logging_py = '''"""
Request logging middleware.
"""

import time
import uuid
import logging

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

logger = logging.getLogger("snack_city.requests")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())[:8]
        request.state.request_id = request_id
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            ms = (time.perf_counter() - start) * 1000
            logger.exception("[%s] %s %s -> EXCEPTION %.1fms: %s",
                             request_id, request.method, request.url.path, ms, exc)
            raise
        ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        logger.info("[%s] %s %s -> %s (%.1fms)",
                    request_id, request.method, request.url.path,
                    response.status_code, ms)
        return response
'''

security_py = '''"""
Security helpers — hashing + JWT.
"""

from datetime import datetime, timedelta
from jose import jwt, JWTError
from passlib.context import CryptContext
from config.settings import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(plain, hashed)
    except Exception:
        return False


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY,
                      algorithm=settings.ALGORITHM)


def decode_token(token: str):
    if not token:
        return None
    try:
        return jwt.decode(token, settings.SECRET_KEY,
                          algorithms=[settings.ALGORITHM])
    except JWTError:
        return None
'''

files = {
    MW / "__init__.py": init_py,
    MW / "login_middleware.py": login_py,
    MW / "logging_middleware.py": logging_py,
    UTILS / "__init__.py": "",
    UTILS / "security.py": security_py,
}

for path, content in files.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    print(f"     Wrote: {path.relative_to(ROOT)}  ({len(content)} bytes)")

# ---------------------------------------------------------------------------
# 4. Show state after + test imports
# ---------------------------------------------------------------------------
print("\n[4/4] AFTER — contents of middleware/ folder:")
for f in sorted(MW.iterdir()):
    print(f"     {repr(f.name):<50} {f.stat().st_size if f.is_file() else '<dir>'}")

print("\nTesting imports...")
# Clear import cache
for mod in list(sys.modules):
    if mod.startswith(("middleware", "utils.security")):
        del sys.modules[mod]

try:
    from middleware import LoginMiddleware, RequestLoggingMiddleware
    print("     OK  LoginMiddleware")
    print("     OK  RequestLoggingMiddleware")
except Exception as exc:
    print(f"     FAIL: {exc}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

try:
    from utils.security import decode_token, hash_password
    print("     OK  utils.security")
except Exception as exc:
    print(f"     FAIL utils.security: {exc}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\n" + "=" * 60)
print("SUCCESS — everything imported correctly.")
print("Now run: python main.py")
print("=" * 60)