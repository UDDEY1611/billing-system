from pathlib import Path
from fastapi import APIRouter, Depends, Request, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import menu_service, category_service
from schemas.menu import MenuItemCreate

router = APIRouter(prefix="/menu", tags=["menu"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def menu_page(request: Request, db: Session = Depends(get_db),
              user: dict = Depends(require_login)):
    items = menu_service.list_items(db)
    cats = category_service.list_categories(db)
    return templates.TemplateResponse(
        request=request,
        name="menu.html",
        context={
            "items": items,
            "categories": cats,
            "user": user,
            "can_manage_menu": user.get("role") in {"admin", "manager"},
            "item_images": {item.id: menu_service.image_for_item(item) for item in items},
        },
    )


@router.get("/api")
def api_list(category_id: int | None = None, available_only: bool = False,
             db: Session = Depends(get_db)):
    items = menu_service.list_items(db, category_id=category_id, available_only=available_only)
    return [
        {
            "id": i.id,
            "name": i.name,
            "description": i.description,
            "sku": i.sku,
            "price": i.price,
            "cost_price": i.cost_price,
            "category_id": i.category_id,
            "category_name": i.category.name if i.category else None,
            "is_available": i.is_available,
            "is_veg": i.is_veg,
            "preparation_time": i.preparation_time,
        }
        for i in items
    ]


@router.get("/api/{item_id}")
def api_get_item(item_id: int, db: Session = Depends(get_db)):
    item = menu_service.get_item(db, item_id)
    if not item:
        raise HTTPException(404, "Menu item not found")
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "sku": item.sku,
        "price": item.price,
        "cost_price": item.cost_price,
        "category_id": item.category_id,
        "is_available": item.is_available,
        "is_veg": item.is_veg,
        "preparation_time": item.preparation_time,
    }


@router.post("/api", dependencies=[Depends(require_role("admin", "manager"))])
def api_create(payload: MenuItemCreate, db: Session = Depends(get_db)):
    try:
        return menu_service.create_item(db, payload.model_dump())
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "SKU already exists")


@router.put("/api/{item_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(item_id: int, payload: MenuItemCreate, db: Session = Depends(get_db)):
    try:
        item = menu_service.update_item(db, item_id, payload.model_dump())
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "SKU already exists")
    if not item:
        raise HTTPException(404, "Menu item not found")
    return item


@router.patch("/api/{item_id}/toggle", dependencies=[Depends(require_role("admin", "manager"))])
def api_toggle(item_id: int, db: Session = Depends(get_db)):
    item = menu_service.toggle_availability(db, item_id)
    if not item:
        raise HTTPException(404, "Menu item not found")
    return {"id": item.id, "is_available": item.is_available}


@router.delete("/api/{item_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_delete(item_id: int, db: Session = Depends(get_db)):
    try:
        item, archived = menu_service.delete_item(db, item_id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This menu item is still referenced by existing records")
    if not item:
        raise HTTPException(404, "Menu item not found")
    return {"ok": True, "archived": archived}


# ============================================================
# Image upload for menu items
# ============================================================
_UPLOADS_DIR = Path("static/uploads/menu")
_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
_ALLOWED_IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_MAX_IMG_BYTES = 3 * 1024 * 1024   # 3 MB


@router.post("/api/upload-image")
async def upload_menu_image(file: UploadFile = File(...)):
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
    return {"image_url": f"/static/uploads/menu/{name}"}
