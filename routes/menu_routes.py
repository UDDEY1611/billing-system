import logging
import uuid
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.user import User
from models.menu_image import MenuImage
from schemas.menu import MenuItemCreate
from services import category_service, menu_service
from utils.audit import log_audit
from utils.uploads import validate_image_upload

logger = logging.getLogger("snack_city.menu")
router = APIRouter(prefix="/menu", tags=["menu"])
templates = Jinja2Templates(directory="templates")
BASE_DIR = Path(__file__).resolve().parent.parent


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def menu_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    items = menu_service.list_items(db, tenant_id=tid)
    cats = category_service.list_categories(db, tenant_id=tid)
    user_role = (getattr(user, "role", "") or "staff").lower()
    can_manage = getattr(user, "is_admin", False) or user_role in ("admin", "owner", "manager")
    item_images_dict = {item.id: item.image_url for item in items if getattr(item, "image_url", None)}

    return templates.TemplateResponse(
        request=request,
        name="menu.html",
        context={
            "menu_items": items,
            "items": items,
            "categories": cats,
            "cats": cats,
            "menu_categories": cats,
            "user": user,
            "can_manage_menu": can_manage,
            "item_images": item_images_dict,
        },
    )


@router.get("/api")
def api_list(
    category_id: Optional[int] = None,
    available_only: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin", "cashier", "staff", "kitchen")),
):
    tid = get_tenant_id(user)
    items = menu_service.list_items(db, category_id=category_id, available_only=available_only, tenant_id=tid)
    is_mgr = getattr(user, "is_admin", False) or (getattr(user, "role", "") or "").lower() in ("admin", "owner", "manager")
    return [
        {
            "id": i.id,
            "name": i.name,
            "description": i.description,
            "sku": i.sku,
            "price": i.price,
            "cost_price": getattr(i, "cost_price", 0.0) if is_mgr else None,
            "category_id": i.category_id,
            "category_name": i.category.name if i.category else None,
            "is_available": i.is_available,
            "is_veg": getattr(i, "is_veg", False),
            "image_url": getattr(i, "image_url", None),
            "preparation_time": getattr(i, "preparation_time", 15),
        }
        for i in items
    ]


@router.post("/api/upload-image")
async def upload_menu_image(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(require_role("admin", "manager", "owner")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    content, ext = await validate_image_upload(file)
    content_type = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                    ".webp": "image/webp", ".gif": "image/gif"}[ext]
    image = MenuImage(tenant_id=tid, restaurant_id=user.restaurant_id,
                      content_type=content_type, content=content, created_by=user.id)
    db.add(image)
    db.commit()
    db.refresh(image)
    image_url = f"/menu/api/images/{image.id}"
    log_audit(db, "MENU_IMAGE_UPLOADED", user=user, resource="menu", resource_id=image.id, request=request)
    return {"image_url": image_url}


@router.get("/api/images/{image_id}")
def get_menu_image(image_id: int, db: Session = Depends(get_db),
                   user: User = Depends(require_login)):
    tid = get_tenant_id(user)
    image = db.query(MenuImage).filter(MenuImage.id == image_id, MenuImage.tenant_id == tid).first()
    if not image:
        raise HTTPException(status_code=404, detail="Menu image not found")
    return Response(content=image.content, media_type=image.content_type,
                    headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@router.get("/api/{item_id}")
def api_get_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin", "cashier", "staff", "kitchen"))):
    tid = get_tenant_id(user)
    item = menu_service.get_item(db, item_id, tenant_id=tid)
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    is_mgr = getattr(user, "is_admin", False) or (getattr(user, "role", "") or "").lower() in ("admin", "owner", "manager")
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "sku": item.sku,
        "price": item.price,
        "cost_price": getattr(item, "cost_price", 0.0) if is_mgr else None,
        "category_id": item.category_id,
        "category_name": item.category.name if item.category else None,
        "is_available": item.is_available,
        "is_veg": getattr(item, "is_veg", False),
        "image_url": getattr(item, "image_url", None),
        "preparation_time": getattr(item, "preparation_time", 15),
    }


@router.post("/api")
def api_create(
    payload: MenuItemCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    try:
        data = payload.model_dump()
        created = menu_service.create_item(db, data, tenant_id=tid)
        log_audit(
            db,
            "MENU_ITEM_CREATED",
            user=user,
            resource="menu_item",
            resource_id=created.id,
            details=f"name={created.name} price={created.price}",
            request=request,
        )
        return created
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Menu item SKU or name already exists")
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Could not create menu item")


@router.put("/api/{item_id}")
def api_update(
    item_id: int,
    payload: MenuItemCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
    request: Request = None,
):
    tid = get_tenant_id(user)
    try:
        data = payload.model_dump(exclude_unset=True)
        item = menu_service.update_item(db, item_id, data, tenant_id=tid)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Menu item SKU or name conflict")
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    log_audit(
        db,
        "MENU_ITEM_UPDATED",
        user=user,
        resource="menu_item",
        resource_id=item.id,
        details=f"name={item.name} price={item.price}",
        request=request,
    )
    return item


@router.patch("/api/{item_id}/toggle")
def api_toggle(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    item = menu_service.toggle_availability(db, item_id, tenant_id=tid)
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    log_audit(
        db,
        "MENU_ITEM_TOGGLED",
        user=user,
        resource="menu_item",
        resource_id=item.id,
        details=f"is_available={item.is_available}",
        request=request,
    )
    return {"id": item.id, "is_available": item.is_available}


@router.delete("/api/{item_id}")
def api_delete(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "owner")),
):
    tid = get_tenant_id(user)
    result = menu_service.delete_item(db, item_id, tenant_id=tid)
    if not result:
        raise HTTPException(status_code=404, detail="Menu item not found")
    archived = False
    if isinstance(result, tuple):
        item, archived = result
        if item is None:
            raise HTTPException(status_code=404, detail="Menu item not found")
    log_audit(
        db,
        "MENU_ITEM_DELETED",
        user=user,
        resource="menu_item",
        resource_id=item_id,
        details=f"archived={archived}",
        request=request,
    )
    return {"ok": True, "archived": archived}
