"""Device & Peripheral management routes (tenant-isolated)."""

from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.restaurant import Restaurant
from models.user import User
from utils.receipt import format_receipt_80, format_receipt_58

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "device_config.json"

router = APIRouter(prefix="/devices", tags=["devices"])
templates = Jinja2Templates(directory="templates")
DEFAULT_DEVICE_CONFIG = {
    "paper_width": "80mm",
    "default_printer": "browser",
    "auto_print": True,
    "drawer_kick": True,
    "bluetooth_paired": [],
}


def _load_device_config(db: Session, tenant_id: str):
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tenant_id).first()
    stored_config = restaurant.device_config if restaurant else None
    if not isinstance(stored_config, dict):
        stored_config = {}
    return {**DEFAULT_DEVICE_CONFIG, **stored_config}


def _save_device_config(db: Session, tenant_id: str, data: dict):
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tenant_id).first()
    if restaurant is None:
        restaurant = Restaurant(tenant_id=tenant_id, name="Bizflow")
        db.add(restaurant)
    restaurant.device_config = data
    db.commit()


@router.get("/", response_class=HTMLResponse)
def devices_page(
    request: Request,
    user: User = Depends(require_work_role("manager", "owner", "admin")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    config = _load_device_config(db, tid)
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    return templates.TemplateResponse(
        request=request,
        name="devices.html",
        context={
            "user": user,
            "restaurant": restaurant,
            "config": config,
            "active_tab": "devices",
        },
    )


@router.get("/api/config")
def get_config(
    user: User = Depends(require_work_role("manager", "owner", "admin")),
    db: Session = Depends(get_db),
):
    return _load_device_config(db, get_tenant_id(user))


@router.post("/api/config")
def update_config(
    payload: dict,
    user: User = Depends(require_role("admin", "manager", "owner")),
    db: Session = Depends(get_db),
):
    tenant_id = get_tenant_id(user)
    config = _load_device_config(db, tenant_id)
    if "paper_width" in payload:
        if payload["paper_width"] not in ("80mm", "58mm"):
            raise HTTPException(status_code=400, detail="paper_width must be 80mm or 58mm")
        config["paper_width"] = payload["paper_width"]
    if "default_printer" in payload:
        if payload["default_printer"] not in (
            "browser", "bluetooth", "local_server", "usb", "network", "print_server"
        ):
            raise HTTPException(status_code=400, detail="Invalid default_printer value")
        config["default_printer"] = payload["default_printer"]
    for key in ("auto_print", "drawer_kick"):
        if key in payload:
            config[key] = bool(payload[key])
    _save_device_config(db, tenant_id, config)
    return {"status": "success", "config": config}


@router.post("/api/test-print")
def test_print(
    payload: dict,
    user: User = Depends(require_work_role("manager", "owner", "admin")),
    db: Session = Depends(get_db),
):
    tenant_id = get_tenant_id(user)
    width = payload.get("paper_width") or _load_device_config(db, tenant_id).get("paper_width", "80mm")
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tenant_id).first()

    class MockItem:
        item_name = "Test Crispy Chicken 4pc"
        quantity = 2
        subtotal = 198.0

    class MockOrder:
        id = 999
        order_number = "TEST-001"
        order_type = "dine-in"
        total_amount = 198.0
        items = [MockItem()]

    class MockBill:
        bill_number = "TEST-REC-01"
        payment_method = "cash"
        total = 198.0

    if width == "58mm":
        slip = format_receipt_58(MockOrder(), MockBill(), restaurant)
    else:
        slip = format_receipt_80(MockOrder(), MockBill(), restaurant)

    return {
        "status": "success",
        "paper_width": width,
        "preview": slip,
        "escpos_bytes_sample": [27, 64, 27, 97, 1, 29, 86, 0],
    }

