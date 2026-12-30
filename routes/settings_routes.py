import logging
import re
from decimal import Decimal
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.restaurant import Restaurant
from models.user import User
from schemas.settings import RestaurantSettings
from utils.audit import log_audit
from utils.branding import restaurant_display_name
from utils.uploads import validate_image_upload

logger = logging.getLogger("snack_city.settings")
router = APIRouter(prefix="/settings", tags=["settings"])
templates = Jinja2Templates(directory="templates")
_UPI_RE = re.compile(r"^[A-Za-z0-9.\-_]{2,64}@[A-Za-z0-9]{2,32}$")
BASE_DIR = Path(__file__).resolve().parent.parent


def _get_or_create_restaurant(db: Session, tenant_id: str) -> Restaurant:
    r = db.query(Restaurant).filter(Restaurant.tenant_id == tenant_id).first()
    if not r:
        r = Restaurant(tenant_id=tenant_id, name="Bizflow", tax_percent=5.0)
        db.add(r)
        db.flush()
    return r


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def settings_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    staff_members = db.query(User).filter(User.tenant_id == tid).order_by(User.id.asc()).all()
    saved = request.query_params.get("saved") == "1"
    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={
            "restaurant": restaurant,
            "restaurant_name": restaurant_display_name(restaurant.name if restaurant else None),
            "staff_members": staff_members,
            "user": user,
            "saved": saved,
        },
    )


@router.post("/", include_in_schema=False)
def update_settings_form(
    name: str = Form(...),
    phone: str = Form(""),
    address: str = Form(""),
    gst_number: str = Form(""),
    tax_percent: Decimal = Form(Decimal("5.0000")),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
    request: Request = None,
):
    clean_name = name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Restaurant name is required")
    if tax_percent < 0 or tax_percent > 100:
        raise HTTPException(status_code=400, detail="Tax percent must be between 0 and 100")

    tid = get_tenant_id(user)
    r = _get_or_create_restaurant(db, tid)
    r.name = clean_name
    r.phone = phone.strip()
    r.address = address.strip()
    r.gst_number = gst_number.strip()
    r.tax_percent = tax_percent
    db.commit()
    db.refresh(r)
    log_audit(db, "SETTINGS_UPDATED", user=user, resource="restaurant", resource_id=r.id, details=f"name={r.name} tax={r.tax_percent}", request=request)
    return RedirectResponse(url="/settings/?saved=1", status_code=303)


@router.get("/api")
def api_get(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    r = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    if not r:
        return {
            "tenant_id": tid,
            "name": "Bizflow",
            "phone": "",
            "address": "",
            "gst_number": "",
            "tax_percent": 5.0,
            "parcel_charge_default": 0.0,
        }
    return {
        "id": r.id,
        "tenant_id": r.tenant_id,
        "name": restaurant_display_name(r.name),
        "phone": r.phone,
        "address": r.address,
        "gst_number": r.gst_number,
        "tax_percent": r.tax_percent,
        "tagline": getattr(r, "tagline", None),
        "email": getattr(r, "email", None),
        "service_charge_percent": getattr(r, "service_charge_percent", 0.0),
        "parcel_charge_default": getattr(r, "parcel_charge_default", 0.0),
        "receipt_footer": getattr(r, "receipt_footer", None),
        "upi_id": getattr(r, "upi_id", None),
        "upi_qr_url": getattr(r, "upi_qr_url", None),
    }


@router.put("/api")
def api_update(
    payload: RestaurantSettings,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    if payload.tax_percent is not None and (payload.tax_percent < 0 or payload.tax_percent > 100):
        raise HTTPException(status_code=400, detail="Tax percent must be between 0 and 100")
    tid = get_tenant_id(user)
    r = _get_or_create_restaurant(db, tid)
    for k, v in payload.model_dump(exclude_unset=True).items():
        if k not in ("tenant_id", "owner_id"):
            setattr(r, k, v)
    db.commit()
    db.refresh(r)
    log_audit(db, "SETTINGS_UPDATED", user=user, resource="restaurant", resource_id=r.id, details=f"name={r.name} tax={r.tax_percent}", request=request)
    return r


@router.post("/api/logo")
async def api_upload_logo(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(require_role("admin", "manager", "owner")),
    db: Session = Depends(get_db),
):
    content, ext = await validate_image_upload(file)
    tid = get_tenant_id(user)
    logo_dir = BASE_DIR / "static" / "uploads" / "logos" / tid
    logo_dir.mkdir(parents=True, exist_ok=True)
    logo_path = logo_dir / f"logo{ext}"
    logo_path.write_bytes(content)
    logo_url = f"/static/uploads/logos/{tid}/logo{ext}"
    restaurant = _get_or_create_restaurant(db, tid)
    restaurant.logo_url = logo_url
    db.commit()
    log_audit(db, "RESTAURANT_LOGO_UPLOADED", user=user, resource="restaurant", resource_id=restaurant.id, request=request)
    return {"status": "success", "logo_url": logo_url}


@router.delete("/api/logo")
def api_delete_logo(
    request: Request,
    user: User = Depends(require_role("admin", "manager", "owner")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    if restaurant and restaurant.logo_url:
        disk_path = BASE_DIR / restaurant.logo_url.lstrip("/")
        if disk_path.exists():
            disk_path.unlink()
        restaurant.logo_url = None
        db.commit()
    if restaurant:
        log_audit(db, "RESTAURANT_LOGO_REMOVED", user=user, resource="restaurant", resource_id=restaurant.id, request=request)
    return {"status": "success", "logo_url": None}


@router.get("/api/upi-info")
def api_upi_info(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin", "cashier", "staff"))):
    tid = get_tenant_id(user)
    r = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    name = restaurant_display_name(r.name if r else None)
    upi_id = (getattr(r, "upi_id", None) or "") if r else ""
    qr_url = (getattr(r, "upi_qr_url", None) or "") if r else ""
    if qr_url:
        qr_disk = BASE_DIR / qr_url.lstrip("/")
        if not qr_disk.exists():
            qr_url = ""
    return {
        "upi_id": upi_id,
        "upi_name": name,
        "upi_qr_url": qr_url,
        "is_enabled": bool(upi_id or qr_url),
    }


@router.post("/api/upi-qr")
async def api_upload_upi_qr(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(require_role("admin", "manager", "owner")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    content, ext = await validate_image_upload(file)
    upi_dir = BASE_DIR / "static" / "uploads" / "upi" / tid
    upi_dir.mkdir(parents=True, exist_ok=True)
    qr_file = upi_dir / f"upi_qr{ext}"
    qr_file.write_bytes(content)

    qr_url = f"/static/uploads/upi/{tid}/upi_qr{ext}"
    r = _get_or_create_restaurant(db, tid)
    r.upi_qr_url = qr_url
    db.commit()
    log_audit(db, "UPI_QR_UPLOADED", user=user, resource="settings", request=request)
    return {"status": "success", "upi_qr_url": qr_url}


@router.delete("/api/upi-qr")
def api_delete_upi_qr(
    request: Request,
    user: User = Depends(require_role("admin", "manager", "owner")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    r = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    if r and r.upi_qr_url:
        disk_path = BASE_DIR / r.upi_qr_url.lstrip("/")
        if disk_path.exists():
            try:
                disk_path.unlink()
            except Exception:
                pass
        r.upi_qr_url = None
        db.commit()
    log_audit(db, "UPI_QR_DELETED", user=user, resource="settings", request=request)
    return {"status": "success", "message": "UPI QR removed"}


@router.post("/api/upi-id")
def api_save_upi_id(
    payload: dict,
    request: Request,
    user: User = Depends(require_role("admin", "manager", "owner")),
    db: Session = Depends(get_db),
):
    upi_id = str(payload.get("upi_id", "")).strip()
    if upi_id and not _UPI_RE.match(upi_id):
        raise HTTPException(status_code=400, detail="Invalid UPI ID format (expected handle@bank)")
    tid = get_tenant_id(user)
    r = _get_or_create_restaurant(db, tid)
    r.upi_id = upi_id or None
    db.commit()
    log_audit(db, "UPI_ID_UPDATED", user=user, resource="settings", details=upi_id, request=request)
    return {"status": "success", "upi_id": upi_id}
