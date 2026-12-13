"""Device & Peripheral management routes (tenant-isolated)."""
import json
import re
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role
from models.restaurant import Restaurant
from models.user import User
from utils.receipt import format_receipt_80, format_receipt_58

router = APIRouter(prefix="/devices", tags=["devices"])
templates = Jinja2Templates(directory="templates")
BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "device_config.json"


def _config_path_for(tenant_id: str) -> Path:
    if tenant_id == "default":
        return CONFIG_FILE
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", tenant_id)
    cfg_dir = BASE_DIR / "device_configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir / f"device_{safe}.json"


def _load_device_config(tenant_id: str = "default"):
    default_config = {
        "paper_width": "80mm",
        "default_printer": "browser",
        "auto_print": True,
        "drawer_kick": True,
        "bluetooth_paired": [],
    }
    path = _config_path_for(tenant_id)
    if not path.exists():
        return default_config
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        default_config.update(data)
        return default_config
    except Exception:
        return default_config


def _save_device_config(data: dict, tenant_id: str = "default"):
    path = _config_path_for(tenant_id)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


@router.get("/", response_class=HTMLResponse)
def devices_page(
    request: Request,
    user: User = Depends(require_login),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    cfg = _load_device_config(tid)
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    return templates.TemplateResponse(
        request=request,
        name="devices.html",
        context={
            "user": user,
            "restaurant": restaurant,
            "config": cfg,
            "active_tab": "devices",
        },
    )


@router.get("/api/config")
def get_config(user: User = Depends(require_login)):
    return _load_device_config(get_tenant_id(user))


@router.post("/api/config")
def update_config(payload: dict, user: User = Depends(require_role("admin", "manager", "owner"))):
    tid = get_tenant_id(user)
    cfg = _load_device_config(tid)
    if "paper_width" in payload:
        if payload["paper_width"] not in ("80mm", "58mm"):
            raise HTTPException(status_code=400, detail="paper_width must be 80mm or 58mm")
        cfg["paper_width"] = payload["paper_width"]
    if "default_printer" in payload:
        if payload["default_printer"] not in ("browser", "bluetooth", "local_server", "usb", "network", "print_server"):
            raise HTTPException(status_code=400, detail="Invalid default_printer value")
        cfg["default_printer"] = payload["default_printer"]
    for key in ("auto_print", "drawer_kick"):
        if key in payload:
            cfg[key] = bool(payload[key])
    _save_device_config(cfg, tid)
    return {"status": "success", "config": cfg}


@router.post("/api/test-print")
def test_print(payload: dict, user: User = Depends(require_login), db: Session = Depends(get_db)):
    tid = get_tenant_id(user)
    width = payload.get("paper_width") or _load_device_config(tid).get("paper_width", "80mm")
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()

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
