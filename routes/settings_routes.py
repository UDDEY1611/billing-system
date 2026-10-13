from pathlib import Path
from fastapi import APIRouter, Depends, Form, Request, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from models.restaurant import Restaurant
from schemas.settings import RestaurantSettings

router = APIRouter(prefix="/settings", tags=["settings"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def settings_page(request: Request, db: Session = Depends(get_db),
                  user: dict = Depends(require_login)):
    r = db.query(Restaurant).first()
    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={"restaurant": r, "user": user, "saved": request.query_params.get("saved") == "1"},
    )


@router.post("/", response_class=RedirectResponse)
def update_settings_form(
    name: str = Form(..., min_length=1, max_length=100),
    phone: str = Form("", max_length=20),
    address: str = Form(""),
    gst_number: str = Form("", max_length=30),
    tax_percent: float = Form(5.0, ge=0, le=100),
    db: Session = Depends(get_db),
    user: dict = Depends(require_role("admin", "manager")),
):
    restaurant = db.query(Restaurant).first()
    if not restaurant:
        restaurant = Restaurant()
        db.add(restaurant)
    restaurant.name = name.strip()
    restaurant.phone = phone.strip() or None
    restaurant.address = address.strip() or None
    restaurant.gst_number = gst_number.strip() or None
    restaurant.tax_percent = tax_percent
    db.commit()
    return RedirectResponse(url="/settings/?saved=1", status_code=303)


@router.get("/api")
def api_get(db: Session = Depends(get_db)):
    return db.query(Restaurant).first()


@router.put("/api", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(payload: RestaurantSettings, db: Session = Depends(get_db)):
    r = db.query(Restaurant).first()
    if not r:
        r = Restaurant()
        db.add(r)
    for k, v in payload.model_dump().items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return r


# ============================================================
# UPI QR upload / remove / info
# ============================================================
UPLOADS_DIR = Path("static/uploads")
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_QR_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_QR_BYTES = 2 * 1024 * 1024   # 2 MB


@router.get("/api/upi-info")
def get_upi_info(db: Session = Depends(get_db)):
    rest = db.query(Restaurant).first()
    return {
        "upi_id":    getattr(rest, "upi_id", None) if rest else None,
        "upi_qr_url": getattr(rest, "upi_qr_path", None) if rest else None,
    }


@router.post("/api/upi-qr")
async def upload_upi_qr(file: UploadFile = File(...),
                        db: Session = Depends(get_db)):
    ext = (Path(file.filename or "").suffix or "").lower()
    if ext not in ALLOWED_QR_EXT:
        return JSONResponse(
            {"detail": f"Unsupported file type {ext!r}. Allowed: {sorted(ALLOWED_QR_EXT)}"},
            status_code=400,
        )
    contents = await file.read()
    if len(contents) > MAX_QR_BYTES:
        return JSONResponse(
            {"detail": f"File too large. Max {MAX_QR_BYTES} bytes."},
            status_code=400,
        )
    for old in UPLOADS_DIR.glob("upi_qr.*"):
        try: old.unlink()
        except Exception: pass
    dest = UPLOADS_DIR / f"upi_qr{ext}"
    dest.write_bytes(contents)

    rest = db.query(Restaurant).first()
    if not rest:
        rest = Restaurant(name="Snack City", tax_percent=5.0)
        db.add(rest); db.flush()
    rest.upi_qr_path = f"/static/uploads/{dest.name}"
    db.commit(); db.refresh(rest)
    return {"message": "UPI QR saved", "upi_qr_url": rest.upi_qr_path}


@router.delete("/api/upi-qr")
def delete_upi_qr(db: Session = Depends(get_db)):
    for old in UPLOADS_DIR.glob("upi_qr.*"):
        try: old.unlink()
        except Exception: pass
    rest = db.query(Restaurant).first()
    if rest:
        rest.upi_qr_path = None
        db.commit()
    return {"message": "UPI QR removed"}


@router.post("/api/upi-id")
def set_upi_id(payload: dict, db: Session = Depends(get_db)):
    rest = db.query(Restaurant).first()
    if not rest:
        rest = Restaurant(name="Snack City", tax_percent=5.0)
        db.add(rest); db.flush()
    rest.upi_id = (payload.get("upi_id") or "").strip() or None
    db.commit()
    return {"message": "UPI ID saved", "upi_id": rest.upi_id}
