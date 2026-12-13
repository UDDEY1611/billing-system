from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ai.forecasting import daily_revenue_forecast
from ai.inventory import low_stock_and_reorder
from ai.reports import ai_sales_report
from ai.sales_assistant import sales_assistant
from config.database import get_db
from dependencies.auth import get_tenant_id, require_login
from models.user import User

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/sales-assistant")
def sales_assistant_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(require_login),
):
    return sales_assistant(db, get_tenant_id(user))


@router.get("/forecast")
def forecast_endpoint(
    days: int = Query(default=14, ge=7, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(require_login),
):
    return daily_revenue_forecast(db, get_tenant_id(user), days)


@router.get("/inventory-demand")
def inventory_demand_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(require_login),
):
    return low_stock_and_reorder(db, get_tenant_id(user))


@router.get("/sales-report")
def sales_report_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(require_login),
):
    return ai_sales_report(db, get_tenant_id(user))
