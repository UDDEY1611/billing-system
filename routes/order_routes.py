import html as _html
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.order import Order
from models.restaurant import Restaurant
from models.user import User
from schemas.order import OrderCreate, OrderUpdateStatus
from services import category_service, menu_service, order_service, table_service
from utils.audit import log_audit
from utils.timezone import format_local_datetime, to_local_datetime

router = APIRouter(prefix="/orders", tags=["orders"])
templates = Jinja2Templates(directory="templates")


def _serialize_order_summary(o) -> dict:
    return {
        "id": o.id,
        "order_number": o.order_number,
        "kot_number": getattr(o, "kot_number", None),
        "order_type": o.order_type,
        "status": o.status,
        "subtotal": o.subtotal,
        "total_amount": o.total_amount,
        "customer_id": o.customer_id,
        "customer_name": o.customer.name if getattr(o, "customer", None) else "Walk-in",
        "table_id": o.table_id,
        "table_number": o.table.table_number if getattr(o, "table", None) else None,
        "is_paid": o.is_paid,
        "bill_id": o.bill_id,
        "notes": o.notes,
        "created_at": format_local_datetime(o.created_at, "%d %b %Y, %I:%M %p") if o.created_at else "",
    }


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def orders_page(request: Request, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    orders = order_service.list_orders(db, tenant_id=tid)
    for o in orders:
        o.created_at = to_local_datetime(o.created_at)
    return templates.TemplateResponse(request, "orders.html", {"orders": orders, "user": user})


@router.get("/pos", response_class=HTMLResponse)
def pos_page(request: Request, db: Session = Depends(get_db), user: User = Depends(require_work_role("cashier", "staff", "manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    role = (user.role or "staff").lower()
    items = menu_service.list_items(db, tenant_id=tid)
    cats = category_service.list_categories(db, tenant_id=tid)
    tables = table_service.list_tables(db, tenant_id=tid)
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    tax_percent = float(restaurant.tax_percent) if restaurant and restaurant.tax_percent is not None else 5.0

    item_images_dict = {item.id: item.image_url for item in items if item.image_url}
    open_order = None
    requested_order_id = request.query_params.get("existing_order_id")
    if requested_order_id:
        if role not in ("cashier", "manager", "owner", "admin"):
            raise HTTPException(status_code=403, detail="Only cashiers and managers can bill an existing table order")
        try:
            existing_order = order_service.get_order(db, int(requested_order_id), tenant_id=tid)
        except (TypeError, ValueError):
            existing_order = None
        if not existing_order or existing_order.order_type != "dine-in" or existing_order.is_paid or existing_order.bill_id or existing_order.status == "cancelled":
            raise HTTPException(status_code=404, detail="Open dine-in order not found")
        open_order = {
            "id": existing_order.id,
            "order_number": existing_order.order_number,
            "kot_number": existing_order.kot_number,
            "table_id": existing_order.table_id,
            "table_number": existing_order.table.table_number if existing_order.table else None,
            "customer_name": existing_order.customer.name if existing_order.customer else "",
            "customer_phone": existing_order.customer.phone if existing_order.customer else "",
            "items": [
                {"id": line.menu_item_id, "name": line.item_name, "price": float(line.unit_price), "qty": line.quantity}
                for line in existing_order.items
            ],
        }

    return templates.TemplateResponse(request, "pos.html", {
        "menu_items": items,
        "items": items,
        "categories": cats,
        "cats": cats,
        "menu_categories": cats,
        "tables": tables,
        "tax_percent": tax_percent,
        "user": user,
        "item_images": item_images_dict,
        "is_staff_role": role == "staff",
        "open_order": open_order,
    })


@router.get("/running", response_class=HTMLResponse)
def running_orders_page(
    request: Request,
    user: User = Depends(require_work_role("staff", "cashier", "manager", "owner", "admin")),
):
    role = (user.role or "staff").lower()
    return templates.TemplateResponse(
        request=request,
        name="order_status.html",
        context={"user": user, "is_staff_view": role == "staff", "can_bill_orders": role != "staff"},
    )


@router.get("/api/running")
def api_running_orders(
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("staff", "cashier", "manager", "owner", "admin")),
):
    role = (user.role or "staff").lower()
    query = db.query(Order).filter(
        Order.tenant_id == get_tenant_id(user),
        Order.order_type == "dine-in",
        Order.is_paid.is_(False),
        Order.status != "cancelled",
    )
    if role == "staff":
        query = query.filter(Order.created_by == user.id)
    orders = query.order_by(Order.created_at.asc(), Order.id.asc()).limit(200).all()
    return [
        {
            "id": order.id,
            "order_number": order.order_number,
            "kot_number": order.kot_number,
            "status": order.status,
            "table_number": order.table.table_number if order.table else None,
            "created_at": format_local_datetime(order.created_at, "%d %b %Y, %I:%M %p") if order.created_at else "",
            "customer_name": order.customer.name if order.customer else "",
            "items": [{"name": item.item_name, "quantity": item.quantity} for item in order.items],
        }
        for order in orders
    ]


@router.get("/api")
def api_list(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    orders = order_service.list_orders(db, tenant_id=get_tenant_id(user))
    return [_serialize_order_summary(o) for o in orders]


@router.get("/kitchen", response_class=HTMLResponse)
def kitchen_page(
    request: Request,
    user: User = Depends(require_work_role("kitchen", "manager", "owner", "admin")),
):
    return templates.TemplateResponse(
        request=request,
        name="kitchen.html",
        context={"user": user},
    )


@router.get("/api/kitchen")
def api_kitchen_orders(
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("kitchen", "manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    orders = (
        db.query(Order)
        .filter(
            Order.tenant_id == tid,
            Order.status.in_(("pending", "preparing", "ready")),
        )
        .order_by(Order.created_at.asc(), Order.id.asc())
        .all()
    )
    return [
        {
            "id": order.id,
            "order_number": order.order_number,
            "kot_number": order.kot_number,
            "order_type": order.order_type,
            "status": order.status,
            "bill_id": order.bill_id,
            "table_number": order.table.table_number if order.table else None,
            "notes": order.notes,
            "created_at": format_local_datetime(order.created_at, "%d %b %Y, %I:%M %p") if order.created_at else "",
            "items": [
                {"name": item.item_name, "quantity": item.quantity}
                for item in order.items
            ],
        }
        for order in orders
    ]


@router.post("/api")
def api_create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("cashier", "staff", "manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    if (user.role or "").lower() == "staff":
        if payload.order_type != "dine-in":
            raise HTTPException(status_code=403, detail="Staff accounts can create dine-in KOT orders only")
        if not payload.table_id:
            raise HTTPException(status_code=400, detail="Select a table before sending a KOT")
    items_payload = [
        {"menu_item_id": item.menu_item_id, "quantity": item.quantity}
        for item in payload.items
    ]
    try:
        order = order_service.create_order(
            db=db,
            customer_id=payload.customer_id,
            items=items_payload,
            table_id=payload.table_id,
            order_type=payload.order_type,
            notes=payload.notes,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            created_by=user.id if hasattr(user, "id") else None,
            tenant_id=tid,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "id": order.id,
        "order_number": order.order_number,
        "kot_number": getattr(order, "kot_number", None),
        "total_amount": order.total_amount,
        "status": order.status,
    }


@router.delete("/api/clear-all")
def api_clear_all_orders(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "owner")),
):
    """Delete all orders and child rows belonging strictly to the caller's restaurant."""
    from models.order import Order
    from models.order_item import OrderItem
    from models.payment import Payment
    from models.bill import Bill

    tid = get_tenant_id(user)
    try:
        db.query(Payment).filter(Payment.tenant_id == tid).delete(synchronize_session=False)
        db.query(Bill).filter(Bill.tenant_id == tid).delete(synchronize_session=False)
        db.query(OrderItem).filter(OrderItem.tenant_id == tid).delete(synchronize_session=False)
        count = db.query(Order).filter(Order.tenant_id == tid).delete(synchronize_session=False)
        db.commit()
        log_audit(db, "ORDERS_CLEAR_ALL", user=user, resource="order", details=f"deleted_count={count}", request=request)
        return {"status": "success", "message": f"Cleared {count} orders"}
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to clear orders")


@router.patch("/api/{order_id}/status")
def api_patch_order_status(
    order_id: int,
    payload: OrderUpdateStatus,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("kitchen", "manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    try:
        o = order_service.update_status(db, order_id, payload.status, tenant_id=tid)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if not o:
        raise HTTPException(status_code=404, detail="Order not found")
    log_audit(db, "ORDER_STATUS_UPDATED", user=user, resource="order", resource_id=o.id, details=o.status, request=request)
    return {"id": o.id, "status": o.status}


@router.get("/api/recent")
def api_recent_orders(limit: int = 5, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    safe_limit = max(1, min(limit, 50))
    orders = order_service.list_orders(db, limit=safe_limit, tenant_id=get_tenant_id(user))
    return [_serialize_order_summary(o) for o in orders]


@router.get("/api/{order_id}")
def api_get(order_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    o = order_service.get_order(db, order_id, tenant_id=get_tenant_id(user))
    if not o:
        raise HTTPException(404, "Order not found")
    return {
        "id": o.id,
        "order_number": o.order_number,
        "kot_number": getattr(o, "kot_number", None),
        "order_type": o.order_type,
        "status": o.status,
        "subtotal": o.subtotal,
        "total_amount": o.total_amount,
        "customer_id": o.customer_id,
        "customer_name": o.customer.name if getattr(o, "customer", None) else "Walk-in",
        "table_id": o.table_id,
        "table_number": o.table.table_number if getattr(o, "table", None) else None,
        "is_paid": o.is_paid,
        "bill_id": o.bill_id,
        "notes": o.notes,
        "created_at": format_local_datetime(o.created_at, "%d %b %Y, %I:%M %p") if o.created_at else None,
        "items": [
            {
                "id": it.id,
                "order_id": it.order_id,
                "menu_item_id": it.menu_item_id,
                "item_name": it.item_name,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "subtotal": it.subtotal,
                "status": getattr(it, "status", "pending"),
            }
            for it in (o.items or [])
        ],
    }


@router.get("/api/{order_id}/kot")
def api_get_kot(order_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("kitchen", "cashier", "staff", "manager", "owner", "admin"))):
    o = order_service.get_order(db, order_id, tenant_id=get_tenant_id(user))
    if not o:
        raise HTTPException(404, "Order not found")
    return {
        "order_id": o.id,
        "order_number": o.order_number,
        "kot_number": getattr(o, "kot_number", None),
        "order_type": o.order_type,
        "table_number": getattr(o.table, "table_number", None) if o.table else None,
        "created_at": o.created_at.isoformat() if o.created_at else None,
        "items": [
            {
                "item_name": it.item_name,
                "quantity": it.quantity,
                "notes": getattr(it, "notes", ""),
            }
            for it in (o.items or [])
        ],
    }


@router.get("/kot-html/{order_id}", response_class=HTMLResponse)
def kot_page_html(
    order_id: int,
    request: Request,
    width: int = Query(80),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("kitchen", "cashier", "staff", "manager", "owner", "admin")),
):
    """Render 80mm/58mm thermal Kitchen Order Ticket (KOT) for the tenant."""
    tid = get_tenant_id(user)
    o = order_service.get_order(db, order_id, tenant_id=tid)
    if not o:
        raise HTTPException(status_code=404, detail="Order not found")
    if width not in (58, 80):
        raise HTTPException(status_code=400, detail="Paper width must be 58 or 80 mm")

    esc = _html.escape
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    rest_name = esc(restaurant.name if restaurant and restaurant.name else "UH Billing System")
    table_num = esc(str(getattr(o.table, "table_number", "") or "")) if o.table else ""
    created_time = esc(format_local_datetime(o.created_at, "%d-%b-%Y %I:%M %p") if o.created_at else "")
    safe_order_num = esc(str(o.order_number or f"#{o.id}"))
    safe_order_type = esc((o.order_type or "DINE-IN").upper())
    safe_notes = esc(str(o.notes)) if o.notes else ""

    items_html = "".join([
        f"""
        <tr>
            <td style="padding: 4px 0; font-size: 14px; font-weight: 700;">{esc(str(it.item_name))}</td>
            <td style="padding: 4px 0; text-align: center; font-size: 15px; font-weight: 800;">{int(it.quantity)}</td>
        </tr>
        """ + (f'<tr><td colspan="2" style="padding-bottom: 4px; font-size: 11px; color: #555;">Note: {esc(str(getattr(it, "notes", "")))}</td></tr>' if getattr(it, "notes", "") else '')
        for it in (o.items or [])
    ])

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>KOT #{safe_order_num}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'Courier New', Courier, monospace;
      background: #0f172a;
      color: #000;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 24px 12px;
    }}
    .kot-card {{
      background: #fff;
      width: 100%;
      max-width: {width}mm;
      padding: 4mm;
      border-radius: 8px;
    }}
    .no-print {{ display: flex; gap: 8px; margin-bottom: 12px; width: 100%; max-width: {width}mm; }}
    .btn {{ flex: 1; padding: 8px; font-weight: bold; cursor: pointer; border: none; border-radius: 6px; }}
    .btn-print {{ background: #ea580c; color: #fff; }}
    .btn-close {{ background: #334155; color: #fff; }}
    .header {{ text-align: center; border-bottom: 2px dashed #000; padding-bottom: 8px; }}
    .title {{ font-size: 18px; font-weight: 900; text-transform: uppercase; }}
    .meta {{ font-size: 13px; margin: 8px 0; line-height: 1.5; border-bottom: 1px dashed #000; padding-bottom: 8px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
    th {{ border-bottom: 1px solid #000; text-align: left; padding: 4px 0; font-size: 12px; }}
    @media print {{
      body {{ background: #fff !important; padding: 0 !important; }}
      .no-print {{ display: none !important; }}
      .kot-card {{ width: {width}mm !important; max-width: {width}mm !important; padding: 2mm !important; }}
      @page {{ size: {width}mm auto; margin: 0; }}
    }}
  </style>
</head>
<body>
  <div class="no-print">
    <button class="btn btn-print" onclick="window.print()">Print KOT</button>
    <button class="btn btn-close" onclick="window.close()">Close</button>
  </div>
  <div class="kot-card">
    <div class="header">
      <div class="title">KITCHEN ORDER TICKET</div>
      <div style="font-size: 12px; margin-top: 2px;">{rest_name}</div>
    </div>
    <div class="meta">
      <div><strong>Order:</strong> {safe_order_num}</div>
      <div><strong>Type:</strong> {safe_order_type} {f'(Table: {table_num})' if table_num else ''}</div>
      <div><strong>Time:</strong> {created_time}</div>
      {f'<div><strong>Order Notes:</strong> {safe_notes}</div>' if safe_notes else ''}
    </div>
    <table>
      <thead>
        <tr><th style="width: 80%;">ITEM</th><th style="width: 20%; text-align: center;">QTY</th></tr>
      </thead>
      <tbody>
        {items_html}
      </tbody>
    </table>
  </div>
  <script>
    if (new URLSearchParams(window.location.search).get('autoprint') === '1') {{
      window.addEventListener('load', function() {{ window.print(); }});
    }}
  </script>
</body>
</html>"""
    return HTMLResponse(content=html)


@router.delete("/api/{order_id}")
def api_delete_order(
    order_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "owner")),
):
    tid = get_tenant_id(user)
    o = order_service.get_order(db, order_id, tenant_id=tid)
    if not o:
        raise HTTPException(404, "Order not found")

    from models.payment import Payment
    from models.bill import Bill
    from models.order_item import OrderItem
    try:
        db.query(Payment).filter(Payment.order_id == order_id, Payment.tenant_id == tid).delete(synchronize_session=False)
        db.query(Bill).filter(Bill.order_id == order_id, Bill.tenant_id == tid).delete(synchronize_session=False)
        db.query(OrderItem).filter(OrderItem.order_id == order_id, OrderItem.tenant_id == tid).delete(synchronize_session=False)
        db.delete(o)
        db.commit()
        log_audit(db, "ORDER_DELETED", user=user, resource="order", resource_id=order_id, request=request)
        return {"status": "success", "message": f"Order {order_id} deleted successfully"}
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to delete order")
