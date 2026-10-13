from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login
from services import order_service, menu_service, category_service, table_service
from models.restaurant import Restaurant
from schemas.order import OrderCreate, OrderUpdateStatus
from utils.timezone import format_local_datetime, to_local_datetime

router = APIRouter(prefix="/orders", tags=["orders"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def orders_page(request: Request, db: Session = Depends(get_db),
                user: dict = Depends(require_login)):
    orders = order_service.list_orders(db)
    for order in orders:
        order.created_at = to_local_datetime(order.created_at)
    return templates.TemplateResponse(
        request=request,
        name="orders.html",
        context={"orders": orders, "user": user},
    )


@router.get("/pos", response_class=HTMLResponse)
def pos_page(request: Request, db: Session = Depends(get_db),
             user: dict = Depends(require_login)):
    items = menu_service.list_items(db)
    cats = category_service.list_categories(db)
    tables = table_service.list_tables(db)
    restaurant = db.query(Restaurant).first()
    return templates.TemplateResponse(
        request=request,
        name="pos.html",
        context={
            "items": items,
            "categories": cats,
            "tables": tables,
            "user": user,
            "tax_percent": restaurant.tax_percent if restaurant else 5.0,
            "item_images": {item.id: menu_service.image_for_item(item) for item in items},
        },
    )


@router.get("/api")
def api_list(status: str | None = None, db: Session = Depends(get_db)):
    return order_service.list_orders(db, status=status)

@router.get("/api/recent")
def api_recent(db: Session = Depends(get_db), limit: int = 10):
    """Returns the most recent N orders as JSON for the dashboard widget."""
    orders = order_service.list_orders(db, limit=limit)
    return [
        {
            "id": o.id,
            "order_number": getattr(o, "order_number", f"ORD-{o.id}"),
            "customer_name": o.customer.name if o.customer else "Walk-in",
            "table": o.table.table_number if o.table else None,
            "status": o.status,
            "total_amount": o.total_amount,
            "created_at": format_local_datetime(o.created_at, "%d %b %Y, %I:%M %p") if o.created_at else "",
        }
        for o in orders
    ]



@router.post("/api")
def api_create(payload: OrderCreate, db: Session = Depends(get_db),
               user: dict = Depends(require_login)):
    items = [it.model_dump() for it in payload.items]
    try:
        order = order_service.create_order(
            db,
            customer_id=payload.customer_id,
            items=items,
            table_id=payload.table_id,
            order_type=payload.order_type,
            created_by=user.get("id"),
            notes=payload.notes,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
        )
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    return {
        "id": order.id,
        "order_number": order.order_number,
        "total_amount": order.total_amount,
        "status": order.status,
        "order_type": order.order_type,
    }


@router.get("/api/{order_id}")
def api_get(order_id: int, db: Session = Depends(get_db)):
    o = order_service.get_order(db, order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    return {
        "id": o.id,
        "order_number": o.order_number,
        "customer_id": o.customer_id,
        "customer_name": o.customer.name if o.customer else "Walk-in",
        "table_id": o.table_id,
        "table_number": o.table.table_number if o.table else None,
        "order_type": o.order_type,
        "status": o.status,
        "subtotal": o.subtotal,
        "tax_amount": o.tax_amount,
        "discount": o.discount,
        "total_amount": o.total_amount,
        "notes": o.notes,
        "is_paid": o.is_paid,
        "created_at": format_local_datetime(o.created_at, "%Y-%m-%d %H:%M:%S") if o.created_at else "",
        "items": [
            {
                "id": it.id,
                "item_name": it.item_name,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "subtotal": it.subtotal,
            }
            for it in o.items
        ],
    }


@router.patch("/api/{order_id}/status")
def api_update_status(order_id: int, payload: OrderUpdateStatus, db: Session = Depends(get_db)):
    o = order_service.update_status(db, order_id, payload.status)
    if not o:
        raise HTTPException(404, "Order not found")
    return {"id": o.id, "status": o.status}


@router.get("/api/{order_id}/kot")
def api_kot(order_id: int, db: Session = Depends(get_db)):
    kot = order_service.get_kot_data(db, order_id)
    if not kot:
        raise HTTPException(404, "Order not found")
    return kot


@router.get("/kot-html/{order_id}", response_class=HTMLResponse)
def kot_html(order_id: int, request: Request, db: Session = Depends(get_db)):
    kot = order_service.get_kot_data(db, order_id)
    if not kot:
        raise HTTPException(404, "Order not found")
    items_html = "".join(
        f"<tr><td style='padding:6px 0;font-weight:bold;font-size:16px;'>{it['item_name']}</td>"
        f"<td style='padding:6px 0;text-align:right;font-size:18px;font-weight:bold;'>x{it['quantity']}</td></tr>"
        for it in kot["items"]
    )
    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>KOT - #{kot['order_number']}</title>
<style>
body {{ font-family: monospace; width: 280px; margin: 0 auto; padding: 10px; color: #000; }}
h2, h3, p {{ text-align: center; margin: 4px 0; }}
.divider {{ border-top: 1px dashed #000; margin: 8px 0; }}
table {{ width: 100%; border-collapse: collapse; }}
@media print {{ @page {{ margin: 0; }} body {{ width: 100%; }} }}
</style></head>
<body onload="window.print()">
<h2>** KITCHEN TICKET **</h2>
<p><b>Order:</b> {kot['order_number']}</p>
<p><b>Type:</b> {kot['order_type'].upper()} | <b>Table:</b> {kot['table']}</p>
<p><b>Time:</b> {format_local_datetime(kot.get('created_at_dt'), '%d-%b-%Y %I:%M %p') if kot.get('created_at_dt') else kot.get('created_at', '')}</p>
{f"<p><b>Notes:</b> {kot['notes']}</p>" if kot.get('notes') else ""}
<div class="divider"></div>
<table><tbody>{items_html}</tbody></table>
<div class="divider"></div>
<p style="font-size:12px;">UH Billing System</p>
</body></html>"""
    return HTMLResponse(content=html)

@router.delete("/api/{order_id}")
def api_delete_order(order_id: int, db: Session = Depends(get_db), user: dict = Depends(require_login)):
    success = order_service.delete_order(db, order_id)
    if not success:
        raise HTTPException(404, "Order not found")
    return {"success": True, "message": "Order deleted successfully"}

@router.delete("/api")
def api_clear_orders(db: Session = Depends(get_db), user: dict = Depends(require_login)):
    # For extra safety, you could check if user is admin here
    success = order_service.clear_orders(db)
    return {"success": True, "message": "All orders cleared"}

