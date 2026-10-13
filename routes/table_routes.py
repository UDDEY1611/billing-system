from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import table_service
from schemas.table import DiningTableCreate, DiningTableUpdate, TableStatusUpdate

router = APIRouter(prefix="/tables", tags=["tables"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def tables_page(request: Request, db: Session = Depends(get_db),
                user: dict = Depends(require_login)):
    tables = table_service.list_tables(db)
    return templates.TemplateResponse(
        request=request,
        name="tables.html",
        context={"tables": tables, "user": user},
    )


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    return table_service.list_tables(db)


@router.get("/api/available")
def api_available(db: Session = Depends(get_db)):
    return table_service.list_available(db)


@router.post("/api", dependencies=[Depends(require_role("admin", "manager"))])
def api_create(payload: DiningTableCreate, db: Session = Depends(get_db)):
    try:
        return table_service.create_table(db, payload.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.put("/api/{table_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(table_id: int, payload: DiningTableUpdate, db: Session = Depends(get_db)):
    t = table_service.update_table(db, table_id, payload.model_dump(exclude_unset=True))
    if not t:
        raise HTTPException(404, "Table not found")
    return t


@router.patch("/api/{table_id}/status",
              dependencies=[Depends(require_role("admin", "manager", "cashier"))])
def api_set_status(table_id: int, payload: TableStatusUpdate, db: Session = Depends(get_db)):
    try:
        t = table_service.set_status(db, table_id, payload.status)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not t:
        raise HTTPException(404, "Table not found")
    return t


@router.delete("/api/{table_id}", dependencies=[Depends(require_role("admin"))])
def api_delete(table_id: int, db: Session = Depends(get_db)):
    table_service.delete_table(db, table_id)
    return {"ok": True}
