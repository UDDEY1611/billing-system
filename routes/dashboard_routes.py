from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login
from services import dashboard_service

router = APIRouter(tags=["dashboard"])
templates = Jinja2Templates(directory="templates")


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request, db: Session = Depends(get_db),
                   user: dict = Depends(require_login)):
    stats = dashboard_service.get_stats(db)
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"stats": stats, "user": user},
    )


@router.get("/api/dashboard/stats")
def api_stats(db: Session = Depends(get_db)):
    return dashboard_service.get_stats(db)


@router.get("/api/dashboard/sales/{period}")
def api_sales_details(period: str, db: Session = Depends(get_db)):
    if period not in {"all", "today", "yesterday"}:
        raise HTTPException(400, "Unsupported sales period")
    return dashboard_service.get_sales_details(db, period)
