import html
import logging
from logging.handlers import RotatingFileHandler
import os
import sys
import json
import traceback
from datetime import datetime, timezone
from pathlib import Path
from contextlib import asynccontextmanager

# Ensure current directory is on sys.path for direct execution and nested imports
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Configure structured application logging (console + rotating file)
_logs_dir = BASE_DIR / "logs"
_logs_dir.mkdir(parents=True, exist_ok=True)
_log_formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
_root_logger = logging.getLogger("snack_city")
if not _root_logger.handlers:
    _root_logger.setLevel(logging.INFO)
    _file_handler = RotatingFileHandler(
        _logs_dir / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    _file_handler.setFormatter(_log_formatter)
    _stream_handler = logging.StreamHandler()
    _stream_handler.setFormatter(_log_formatter)
    _root_logger.addHandler(_file_handler)
    _root_logger.addHandler(_stream_handler)

try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except Exception:
    pass

from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse, HTMLResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from config.database import (
    Base,
    engine,
    get_db,
    init_db,
    SessionLocal,
    is_sqlite,
    set_pg_auth_lookup,
    set_pg_tenant_context,
)
from config.settings import settings
from dependencies.auth import resolve_authorized_membership
from middleware.logging_middleware import RequestLoggingMiddleware
from middleware.security_headers import SecurityHeadersMiddleware
from middleware.manager_approval import manager_approval_gate
from utils.rate_limit import rate_limiter
from utils.security import decode_token, is_token_revoked

# Import ALL models BEFORE create_all so SQLAlchemy registers every mapper
from models import (
    user, category, menu_item,
    customer, restaurant, subscription, table,
    order, order_item, payment, bill,
    tax, inventory, admin_chat,
    staff_workflow, menu_image, approval,
)

from routes import (
    approval_routes,
    auth_routes, menu_routes, category_routes,
    customer_routes, order_routes, bill_routes,
    inventory_routes, table_routes, payment_routes,
    dashboard_routes, report_routes, settings_routes,
    printer_routes, bluetooth_routes, device_routes,
    setup_routes, platform_admin_routes, ai_routes,
    admin_assistant_routes, chatbot_routes,
)

# Create schema tables cleanly (no demo/sample data auto-seeding)
if is_sqlite:
    init_db()


# Real-time WebSocket connection manager with strict tenant room isolation
class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[WebSocket, str] = {}

    async def connect(self, websocket: WebSocket, tenant_id: str = "default"):
        await websocket.accept()
        self.active_connections[websocket] = tenant_id

    def disconnect(self, websocket: WebSocket):
        self.active_connections.pop(websocket, None)

    async def disconnect_all(self):
        for connection in list(self.active_connections.keys()):
            try:
                await connection.close(code=1000)
            except Exception:
                pass
        self.active_connections.clear()

    async def broadcast(self, message: str | dict, tenant_id: str | None = None):
        if isinstance(message, dict):
            message = json.dumps(message)
        dead_connections = []
        for connection, conn_tenant in list(self.active_connections.items()):
            if tenant_id is not None and conn_tenant != tenant_id:
                continue
            try:
                await connection.send_text(message)
            except Exception:
                dead_connections.append(connection)
        for dead in dead_connections:
            self.disconnect(dead)

    async def send_personal(self, message: str | dict, websocket: WebSocket):
        if isinstance(message, dict):
            message = json.dumps(message)
        try:
            await websocket.send_text(message)
        except Exception:
            self.disconnect(websocket)

manager = ConnectionManager()


async def broadcast_pos_event(event_type: str, data: dict, tenant_id: str = "default"):
    """Helper to broadcast real-time events strictly within a restaurant tenant's POS terminals."""
    payload = {
        "event": event_type,
        "data": data,
        "tenant_id": tenant_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await manager.broadcast(payload, tenant_id=tenant_id)


def get_local_ip() -> str:
    """Resolve local LAN IP address for multi-device/tablet access."""
    try:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.2)
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure SQLite DB ready
    if is_sqlite:
        init_db()

    port = int(os.environ.get("PORT", 8080))
    lan_ip = get_local_ip()

    try:
        if sys.stdout and hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    banner = f"""
======================================================================
  [+] RESTAURANT BILLING & POS SYSTEM -- ONLINE & READY
======================================================================
  [*] STATUS:       SERVER IS ACTIVE & RUNNING
  [*] PRIMARY URL:  http://localhost:{port}
  [*] DIRECT URL:   http://127.0.0.1:{port}
"""
    if lan_ip and lan_ip != "127.0.0.1" and not settings.is_production:
        banner += f"  [*] MOBILE / LAN: http://{lan_ip}:{port}\n"
    if not settings.is_production:
        banner += f"  [*] SWAGGER DOCS: http://localhost:{port}/docs\n"
    banner += f"""======================================================================
  [HOW TO ACCESS]
  1. Keep this window open while using the application.
  2. Open your web browser and navigate to: http://localhost:{port}
  3. To stop the server at any time, press CTRL + C in this window.
======================================================================
"""
    try:
        print(banner, flush=True)
    except Exception:
        # Fallback in case of strict encoding constraints
        print(f"\n[+] SERVER RUNNING on http://localhost:{port}\n", flush=True)

    yield
    # Shutdown: cleanly close open WebSockets
    await manager.disconnect_all()


# Initialize FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    lifespan=lifespan,
)

app.middleware("http")(manager_approval_gate)

# Middleware stack
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Idempotency-Key"],
)

# Static files & Templates with robust absolute paths
static_dir = BASE_DIR / "static"
if not static_dir.exists():
    static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

templates_dir = BASE_DIR / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

# Include all core routers
app.include_router(approval_routes.router)
app.include_router(auth_routes.router)
app.include_router(menu_routes.router)
app.include_router(category_routes.router)
app.include_router(customer_routes.router)
app.include_router(order_routes.router)
app.include_router(bill_routes.router)
app.include_router(inventory_routes.router)
app.include_router(table_routes.router)
app.include_router(payment_routes.router)
app.include_router(dashboard_routes.router)
app.include_router(report_routes.router)
app.include_router(settings_routes.router)
app.include_router(printer_routes.router)
app.include_router(bluetooth_routes.router)
app.include_router(device_routes.router)
app.include_router(setup_routes.router)
app.include_router(platform_admin_routes.router)
app.include_router(ai_routes.router)
app.include_router(admin_assistant_routes.router)
app.include_router(chatbot_routes.router)


# Root navigation: Serve landing page if available, or redirect to login/dashboard
@app.get("/")
def root(request: Request):
    token = request.cookies.get("access_token")
    if token:
        payload = decode_token(token)
        if payload and payload.get("type", "access") == "access" and payload.get("scope") != "pwd_reset":
            db = SessionLocal()
            try:
                if not is_token_revoked(db, payload.get("jti")):
                    return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)
            finally:
                db.close()
    landing_template = templates_dir / "landing.html"
    if landing_template.exists():
        return templates.TemplateResponse(request=request, name="landing.html")
    return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)


@app.get("/landing", response_class=HTMLResponse)
def landing_page(request: Request):
    landing_template = templates_dir / "landing.html"
    if landing_template.exists():
        return templates.TemplateResponse(request=request, name="landing.html")
    return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)


# Health & readiness probes for Render / Kubernetes / Docker
@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
async def readyz():
    try:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
        finally:
            db.close()
    except Exception:
        raise HTTPException(status_code=503, detail="Database not ready")
    return {"status": "ready", "database": "connected", "rate_limiter": rate_limiter.backend_name}


# Real-time WebSocket endpoint (authenticated & tenant-isolated)
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, db=Depends(get_db)):
    token = websocket.cookies.get("access_token") or websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()
    payload = decode_token(token) if token else None
    if not payload or payload.get("type", "access") != "access" or payload.get("scope") == "pwd_reset":
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    if is_token_revoked(db, payload.get("jti")):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    raw_user_id = payload.get("uid") or payload.get("sub")
    if not raw_user_id or not str(raw_user_id).isdigit():
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    set_pg_auth_lookup(db)
    token_tenant_id = str(payload.get("tid") or "default")
    ws_user = (
        db.query(user.User)
        .filter(
            user.User.id == int(raw_user_id),
            user.User.tenant_id == token_tenant_id,
        )
        .first()
    )
    if not ws_user or not getattr(ws_user, "is_active", True):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    if payload.get("tv") is not None and payload.get("tv") != getattr(ws_user, "token_version", 1):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    is_super_admin = bool(getattr(ws_user, "is_super_admin", False))
    if is_super_admin:
        restaurant_id = payload.get("restaurant_id") or getattr(ws_user, "restaurant_id", None)
    else:
        membership = resolve_authorized_membership(
            db,
            ws_user,
            requested_tenant_id=token_tenant_id,
            requested_restaurant_id=payload.get("restaurant_id"),
        )
        if membership is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        restaurant_id = membership.restaurant_id

    tenant_id = getattr(ws_user, "tenant_id", None) or "default"
    set_pg_tenant_context(
        db,
        tenant_id=tenant_id,
        restaurant_id=restaurant_id,
        is_super_admin=is_super_admin,
        user_id=ws_user.id,
    )

    await manager.connect(websocket, tenant_id=tenant_id)
    try:
        while True:
            data = await websocket.receive_text()
            await manager.broadcast(f"Message processed: {data}", tenant_id=tenant_id)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)


# PWA Service Worker & Manifest
@app.get("/sw.js", include_in_schema=False)
def service_worker():
    worker_path = BASE_DIR / "static" / "sw.js"
    if worker_path.exists():
        return FileResponse(
            worker_path,
            media_type="application/javascript",
            headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
        )
    return JSONResponse(status_code=404, content={"error": "Service worker not found"})


@app.get("/manifest.webmanifest", include_in_schema=False)
@app.get("/manifest.json", include_in_schema=False)
def web_manifest():
    manifest_path = BASE_DIR / "static" / "manifest.webmanifest"
    if manifest_path.exists():
        return FileResponse(
            manifest_path,
            media_type="application/manifest+json",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    return JSONResponse(status_code=404, content={"error": "Manifest not found"})


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    fav_path = BASE_DIR / "static" / "favicon.ico"
    if fav_path.exists():
        return FileResponse(fav_path)
    placeholder = BASE_DIR / "static" / "images" / "placeholder.svg"
    if placeholder.exists():
        return FileResponse(placeholder, media_type="image/svg+xml")
    return JSONResponse(status_code=204, content={})


# Global error handler â€” graceful fallback for browser pages and JSON APIs
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    if not settings.is_production:
        traceback.print_exc()
    is_dev = not settings.is_production and settings.DEBUG

    # Check if this is an HTML browser request
    accept_header = request.headers.get("accept", "")
    is_html_request = "text/html" in accept_header and not request.url.path.startswith(("/api", "/ws"))

    if is_html_request:
        error_msg = str(exc) if is_dev else "An unexpected internal server error occurred."
        error_template = templates_dir / "error.html"
        if error_template.exists():
            return templates.TemplateResponse(
                request=request,
                name="error.html",
                context={"code": 500, "message": error_msg},
                status_code=500,
            )
        return HTMLResponse(
            content=f"<h1>500 Internal Server Error</h1><p>{html.escape(error_msg)}</p>",
            status_code=500,
        )

    if is_dev:
        body = {
            "error": str(exc),
            "type": type(exc).__name__,
            "path": request.url.path,
        }
    else:
        body = {"error": "Internal Server Error"}
    return JSONResponse(status_code=500, content=body)


if __name__ == "__main__":
    import uvicorn
    import webbrowser
    import threading
    import time

    host = os.environ.get("HOST", settings.HOST)
    port = int(os.environ.get("PORT", settings.PORT))
    is_dev = not settings.is_production

    # Automatically open POS in default browser when started directly via python main.py
    if os.environ.get("NO_BROWSER", "").lower() not in ("1", "true", "yes"):
        def _launch_browser():
            time.sleep(1.5)
            try:
                webbrowser.open_new(f"http://localhost:{port}")
            except Exception:
                pass
        threading.Thread(target=_launch_browser, daemon=True).start()

    print(f"\n[*] Starting {settings.APP_NAME} on http://localhost:{port} (dev_reload={is_dev})...\n", flush=True)
    if is_dev:
        uvicorn.run("main:app", host=host, port=port, reload=True, app_dir=str(BASE_DIR))
    else:
        uvicorn.run("main:app", host=host, port=port, reload=False)


