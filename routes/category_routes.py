from pathlib import Path
from fastapi import APIRouter, Depends, Request, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import category_service
from schemas.category import CategoryCreate

router = APIRouter(prefix="/categories", tags=["categories"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def categories_page(request: Request, db: Session = Depends(get_db),
                    user: dict = Depends(require_login)):
    cats = category_service.list_categories(db)
    return templates.TemplateResponse(
        request=request,
        name="categories.html",
        context={"categories": cats, "user": user},
    )


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    cats = category_service.list_categories(db)
    return [
        {
            "id": c.id,
            "name": c.name,
            "description": c.description,
            "item_count": len(c.items) if hasattr(c, "items") and c.items else 0,
        }
        for c in cats
    ]


@router.post("/api", dependencies=[Depends(require_role("admin", "manager"))])
def api_create(payload: CategoryCreate, db: Session = Depends(get_db)):
    return category_service.create_category(db, payload.name, payload.description or "")


@router.put("/api/{cat_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(cat_id: int, payload: CategoryCreate, db: Session = Depends(get_db)):
    cat = category_service.update_category(db, cat_id, payload.model_dump())
    if not cat:
        raise HTTPException(404, "Category not found")
    return cat


@router.delete("/api/{cat_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_delete(cat_id: int, db: Session = Depends(get_db)):
    category_service.delete_category(db, cat_id)
    return {"ok": True}


# ============================================================
# Image upload for categories
# ============================================================
_UPLOADS_DIR = Path("static/uploads/categories")
_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
_ALLOWED_IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_MAX_IMG_BYTES = 3 * 1024 * 1024   # 3 MB


@router.post("/api/upload-image")
async def upload_categories_image(file: UploadFile = File(...)):
    ext = (Path(file.filename or "").suffix or "").lower()
    if ext not in _ALLOWED_IMG_EXT:
        return JSONResponse(
            {"detail": f"Unsupported file type {ext!r}. Allowed: {sorted(_ALLOWED_IMG_EXT)}"},
            status_code=400,
        )
    data = await file.read()
    if len(data) > _MAX_IMG_BYTES:
        return JSONResponse(
            {"detail": f"Image too large. Max {_MAX_IMG_BYTES//1024//1024} MB."},
            status_code=400,
        )
    import secrets
    name = f"{secrets.token_hex(6)}{ext}"
    dest = _UPLOADS_DIR / name
    dest.write_bytes(data)
    return {"image_url": f"/static/uploads/categories/{name}"}
