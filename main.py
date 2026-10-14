# pyrefly: ignore [missing-import]
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from pathlib import Path

from config.database import Base, engine
from config.settings import settings
from middleware.login_middleware import LoginMiddleware
from middleware.logging_middleware import RequestLoggingMiddleware

# Import ALL models BEFORE create_all so SQLAlchemy registers every mapper
from models import (
    user, category, menu_item,
    customer, restaurant, table,
    order, order_item, payment, bill,
    tax, inventory,
)

from routes import (
    auth_routes, menu_routes, category_routes,
    customer_routes, order_routes, bill_routes,
    inventory_routes, table_routes, payment_routes,
    dashboard_routes, report_routes, settings_routes, printer_routes, bluetooth_routes
)

# Create tables AFTER models are imported, and upgrade older SQLite schemas.
from config.database import init_db, SessionLocal
init_db()

# If the DB is fresh (e.g. after a Render restart), load the menu
try:
    from scripts.seed_menu import seed_if_empty
    _db = SessionLocal()
    try:
        seed_if_empty(_db)
    finally:
        _db.close()
except Exception as _e:
    print(f"[warn] auto-seed failed: {_e}")

app = FastAPI(title=settings.APP_NAME)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(LoginMiddleware)

# Static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Templates
templates = Jinja2Templates(directory="templates")

# Include routers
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


@app.get("/")
def root():
    return RedirectResponse(url="/login")


# WebSocket Manager for Real-Time Features
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            # Handle incoming messages or trigger analyses here
            await manager.broadcast(f"Message processed: {data}")
    except WebSocketDisconnect:
        manager.disconnect(websocket)


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    worker_path = Path(__file__).resolve().parent / "static" / "sw.js"
    return FileResponse(
        worker_path,
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )
    

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse("static/favicon.ico")


# Global error handler — shows real errors in browser instead of a blank 500
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    import traceback
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={"error": str(exc), "type": type(exc).__name__},
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)