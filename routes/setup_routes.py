from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_role
from models.category import Category
from models.inventory import InventoryItem
from models.menu_item import MenuItem
from models.restaurant import Restaurant
from models.table import DiningTable
from models.user import User
from utils.audit import log_audit
from utils.branding import restaurant_display_name

router = APIRouter(tags=["setup-wizard"])
templates = Jinja2Templates(directory="templates")


class SetupStepUpdate(BaseModel):
    step: int = Field(..., ge=1, le=10)


def _get_tenant_restaurant(db: Session, tid: str) -> Restaurant:
    rest = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    if not rest:
        raise HTTPException(status_code=404, detail="Restaurant profile not found")
    return rest


def _setup_summary(db: Session, rest: Restaurant, tid: str) -> dict:
    return {
        "restaurant_id": rest.id,
        "tenant_id": tid,
        "setup_completed": bool(getattr(rest, "setup_completed", False)),
        "setup_step": int(getattr(rest, "setup_step", 1) or 1),
        "restaurant": {
            "name": restaurant_display_name(rest.name),
            "tagline": rest.tagline,
            "address": rest.address,
            "phone": rest.phone,
            "email": rest.email,
            "gst_number": rest.gst_number,
            "fssai_number": rest.fssai_number,
            "tax_percent": rest.tax_percent,
            "service_charge_percent": rest.service_charge_percent,
            "parcel_charge_default": rest.parcel_charge_default,
            "upi_id": rest.upi_id,
            "currency_symbol": rest.currency_symbol,
            "receipt_footer": rest.receipt_footer,
            "is_open": bool(rest.is_open),
        },
        "counts": {
            "categories": db.query(Category).filter(Category.tenant_id == tid).count(),
            "menu_items": db.query(MenuItem).filter(MenuItem.tenant_id == tid).count(),
            "tables": db.query(DiningTable).filter(DiningTable.tenant_id == tid).count(),
            "inventory_items": db.query(InventoryItem).filter(InventoryItem.tenant_id == tid).count(),
            "staff_accounts": db.query(User).filter(User.tenant_id == tid, User.role != "owner").count(),
        },
    }


@router.get("/setup", response_class=HTMLResponse, include_in_schema=False)
def setup_wizard_page(
    request: Request,
    step: Optional[int] = None,
    user: User = Depends(require_role("owner", "admin")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    rest = _get_tenant_restaurant(db, tid)
    active_step = step if (step and 1 <= step <= 10) else (getattr(rest, "setup_step", 1) or 1)
    summary = _setup_summary(db, rest, tid)
    categories = db.query(Category).filter(Category.tenant_id == tid).order_by(Category.id.asc()).all()
    staff = db.query(User).filter(User.tenant_id == tid, User.role != "owner").order_by(User.id.asc()).all()
    return templates.TemplateResponse(
        request=request,
        name="setup_wizard.html",
        context={
            "user": user,
            "summary": summary,
            "active_step": active_step,
            "categories": categories,
            "staff_list": staff,
        },
    )


@router.get("/setup/api/status")
def api_setup_status(
    user: User = Depends(require_role("owner", "admin")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    rest = _get_tenant_restaurant(db, tid)
    return _setup_summary(db, rest, tid)


@router.post("/setup/api/step")
def api_setup_advance_step(
    payload: SetupStepUpdate,
    user: User = Depends(require_role("owner", "admin")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    rest = _get_tenant_restaurant(db, tid)
    rest.setup_step = payload.step
    rest.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return {"status": "success", "setup_step": rest.setup_step, "setup_completed": bool(rest.setup_completed)}


@router.post("/setup/api/complete")
def api_setup_complete(
    request: Request,
    user: User = Depends(require_role("owner", "admin")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    rest = _get_tenant_restaurant(db, tid)
    rest.setup_completed = True
    rest.setup_step = 10
    rest.status = "active"
    rest.is_open = True
    rest.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    log_audit(db, "RESTAURANT_SETUP_COMPLETED", user=user, resource="restaurant", resource_id=rest.id, request=request)
    return {"status": "success", "setup_completed": True, "redirect_url": "/dashboard"}
