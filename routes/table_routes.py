from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.user import User
from services import table_service
from schemas.table import DiningTableCreate, DiningTableUpdate, TableStatusUpdate

router = APIRouter(prefix="/tables", tags=["tables"])
templates = Jinja2Templates(directory="templates")


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def tables_page(request: Request, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tables = table_service.list_tables(db, tenant_id=get_tenant_id(user))
    return templates.TemplateResponse(request, "tables.html", {"tables": tables, "user": user})


@router.get("/api")
def api_list(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    return table_service.list_tables(db, tenant_id=get_tenant_id(user))


@router.get("/api/available")
def api_available(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    return table_service.list_available(db, tenant_id=get_tenant_id(user))


@router.post("/api")
def api_create(
    payload: DiningTableCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    try:
        return table_service.create_table(db, payload.model_dump(), tenant_id=get_tenant_id(user))
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Table number already exists in this restaurant")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.put("/api/{table_id}")
def api_update(
    table_id: int,
    payload: DiningTableUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    try:
        t = table_service.update_table(db, table_id, payload.model_dump(exclude_unset=True), tenant_id=get_tenant_id(user))
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Table number conflict")
    if not t:
        raise HTTPException(404, "Table not found")
    return t


@router.patch("/api/{table_id}/status")
def api_set_status(
    table_id: int,
    payload: TableStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    try:
        t = table_service.set_status(db, table_id, payload.status, tenant_id=get_tenant_id(user))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not t:
        raise HTTPException(404, "Table not found")
    return t


@router.delete("/api/{table_id}")
def api_delete(
    table_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "owner")),
):
    t = table_service.delete_table(db, table_id, tenant_id=get_tenant_id(user))
    if not t:
        raise HTTPException(404, "Table not found")
    return {"ok": True}
