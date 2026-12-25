import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.user import User
from schemas.category import CategoryCreate
from services import category_service
from utils.audit import log_audit
from utils.uploads import validate_image_upload

router = APIRouter(prefix="/categories", tags=["categories"])
templates = Jinja2Templates(directory="templates")
BASE_DIR = Path(__file__).resolve().parent.parent


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def categories_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    cats = category_service.list_categories(db, tenant_id=tid)
    return templates.TemplateResponse(
        request=request,
        name="categories.html",
        context={"categories": cats, "cats": cats, "user": user},
    )


@router.get("/api")
def api_list(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    return category_service.list_categories(db, tenant_id=get_tenant_id(user))


@router.post("/api/upload-image")
async def upload_category_image(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(require_role("admin", "manager", "owner")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    content, ext = await validate_image_upload(file)
    upload_dir = BASE_DIR / "static" / "uploads" / "categories" / tid
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = f"cat_{uuid.uuid4().hex[:12]}{ext}"
    dest = upload_dir / filename
    dest.write_bytes(content)
    log_audit(db, "CATEGORY_IMAGE_UPLOADED", user=user, resource="category", details=filename, request=request)
    return {"image_url": f"/static/uploads/categories/{tid}/{filename}"}


@router.get("/api/{cat_id}")
def api_get(cat_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    cat = category_service.get_category(db, cat_id, tenant_id=get_tenant_id(user))
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    return cat


@router.post("/api")
def api_create(
    payload: CategoryCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    try:
        cat = category_service.create_category(
            db,
            payload.name,
            payload.description or "",
            image_url=getattr(payload, "image_url", None),
            tenant_id=tid,
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category already exists")
    log_audit(db, "CATEGORY_CREATED", user=user, resource="category", resource_id=cat.id, details=cat.name, request=request)
    return cat


@router.put("/api/{cat_id}")
def api_update(
    cat_id: int,
    payload: CategoryCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    data = {"name": payload.name, "description": payload.description or ""}
    if getattr(payload, "image_url", None) is not None:
        data["image_url"] = payload.image_url
    try:
        cat = category_service.update_category(db, cat_id, data, tenant_id=tid)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category name already exists")
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    log_audit(db, "CATEGORY_UPDATED", user=user, resource="category", resource_id=cat.id, details=cat.name, request=request)
    return cat


@router.delete("/api/{cat_id}")
def api_delete(
    cat_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    ok = category_service.delete_category(db, cat_id, tenant_id=tid)
    if not ok:
        raise HTTPException(status_code=404, detail="Category not found")
    log_audit(db, "CATEGORY_DELETED", user=user, resource="category", resource_id=cat_id, request=request)
    return {"ok": True}
