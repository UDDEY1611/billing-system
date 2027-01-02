import html as _html
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.order import Order
from models.restaurant import Restaurant
from models.user import User
from models.table import DiningTable
from models.menu_item import MenuItem
from models.order_item import OrderItem
from models.staff_workflow import TableAssignment, OrderActivity, StaffShift, CancellationRequest
from schemas.order import OrderCreate, OrderUpdateStatus
from services import category_service, menu_service, order_service, table_service
from utils.audit import log_audit
from utils.branding import restaurant_display_name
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
    if role == "staff":
        assigned_ids = [a.table_id for a in db.query(TableAssignment).filter(
            TableAssignment.tenant_id == tid, TableAssignment.staff_user_id == user.id,
            TableAssignment.released_at.is_(None)).all()]
        tables = [t for t in tables if (a := _assignment(db, tid, t.id)) is None or a.staff_user_id == user.id]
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
        if role == "cashier" and existing_order.handover_status != "cashier_queue":
            raise HTTPException(status_code=404, detail="Order is not waiting for cashier review")
        open_order = {
            "id": existing_order.id,
            "order_number": existing_order.order_number,
            "kot_number": existing_order.kot_number,
            "table_id": existing_order.table_id,
            "table_number": existing_order.table.table_number if existing_order.table else None,
            "customer_name": existing_order.customer.name if existing_order.customer else "",
            "customer_phone": existing_order.customer.phone if existing_order.customer else "",
            "items": [
                {"id": line.menu_item_id, "name": line.item_name, "price": float(line.unit_price), "qty": line.quantity, "notes": line.notes}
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
        "prefilled_table_id": request.query_params.get("table_id", ""),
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
        context={"user": user, "is_staff_view": role == "staff", "can_bill_orders": role != "staff", "is_manager_view": role in ("manager", "owner", "admin")},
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
        assigned_table_ids = [a.table_id for a in db.query(TableAssignment).filter(
            TableAssignment.tenant_id == get_tenant_id(user),
            TableAssignment.staff_user_id == user.id,
            TableAssignment.released_at.is_(None),
        ).all()]
        query = query.filter(
            Order.table_id.in_(assigned_table_ids + [t.id for t in db.query(DiningTable).filter(DiningTable.tenant_id == get_tenant_id(user), DiningTable.is_active.is_(True)).all() if _assignment(db, get_tenant_id(user), t.id) is None]),
            Order.handover_status.in_(("staff_working", "returned")),
        )
    elif role == "cashier":
        query = query.filter(Order.handover_status == "cashier_queue")
    orders = query.order_by(Order.created_at.asc(), Order.id.asc()).limit(200).all()
    actor_ids = {item.added_by for order in orders for item in order.items if item.added_by}
    actor_names = {u.id: (u.full_name or u.username) for u in db.query(User).filter(User.id.in_(actor_ids)).all()} if actor_ids else {}
    return [
        {
            "id": order.id,
            "order_number": order.order_number,
            "kot_number": order.kot_number,
            "status": order.status,
            "table_number": order.table.table_number if order.table else None,
            "created_at": format_local_datetime(order.created_at, "%d %b %Y, %I:%M %p") if order.created_at else "",
            "customer_name": order.customer.name if order.customer else "",
            "handover_status": order.handover_status,
            "return_reason": order.return_reason,
            "total_amount": float(order.total_amount),
            "handed_over_at": order.handed_over_at.isoformat() if order.handed_over_at else None,
            "items": [{"id": item.id, "name": item.item_name, "quantity": item.quantity, "status": item.status,
                       "notes": item.notes, "unit_price": float(item.unit_price),
                       "added_at": item.added_at.isoformat() if item.added_at else None,
                       "added_by": item.added_by,
                       "added_by_name": actor_names.get(item.added_by)} for item in order.items],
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
            Order.status.notin_(("cancelled", "completed")),
            Order.items.any(OrderItem.status.in_(("pending", "preparing"))),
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
                {"id": item.id, "name": item.item_name, "quantity": item.quantity, "status": item.status, "notes": item.notes}
                for item in order.items if item.status in ("pending", "preparing")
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
        table = db.query(DiningTable).filter(DiningTable.id == payload.table_id,
            DiningTable.tenant_id == tid, DiningTable.is_active.is_(True)).with_for_update().first()
        if not table:
            raise HTTPException(status_code=404, detail="Table not found")
        if not (lambda a: a is None or a.staff_user_id == user.id)(_assignment(db, tid, payload.table_id)):
            raise HTTPException(status_code=403, detail="This table is not assigned to you")
        handed_over = db.query(Order).filter(Order.tenant_id == tid, Order.table_id == payload.table_id,
            Order.is_paid.is_(False), Order.status != "cancelled", Order.handover_status == "cashier_queue").first()
        if handed_over:
            raise HTTPException(status_code=409, detail="This table order is already with the cashier")
        existing = db.query(Order).filter(Order.tenant_id == tid, Order.table_id == payload.table_id,
            Order.is_paid.is_(False), Order.status != "cancelled",
            Order.handover_status.in_(("staff_working", "returned"))).with_for_update().first()
        if existing:
            for entry in payload.items:
                menu = db.query(MenuItem).filter(MenuItem.id == entry.menu_item_id,
                    MenuItem.tenant_id == tid, MenuItem.is_available.is_(True)).first()
                if not menu: raise HTTPException(status_code=400, detail="Menu item is unavailable")
                line = OrderItem(tenant_id=tid, restaurant_id=existing.restaurant_id, order_id=existing.id,
                    menu_item_id=menu.id, item_name=menu.name, quantity=entry.quantity,
                    unit_price=menu.price, subtotal=Decimal(str(menu.price)) * entry.quantity,
                    notes=(entry.notes or payload.notes or "")[:500], status="pending", added_by=user.id)
                db.add(line); db.flush()
                _activity(db, tid, existing.id, user.id, "item_added", f"{menu.name} x{entry.quantity}; {line.notes}", line.id)
            existing.subtotal = sum((Decimal(str(i.subtotal)) for i in existing.items), Decimal("0.00"))
            existing.total_amount = existing.subtotal; existing.status = "pending"; existing.handover_status = "staff_working"
            existing.return_reason = None
            db.commit()
            return {"id": existing.id, "order_number": existing.order_number, "kot_number": existing.kot_number,
                    "total_amount": float(existing.total_amount), "status": existing.status, "additional_items": True}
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
            commit=(user.role or "").lower() != "staff",
        )
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    if (user.role or "").lower() == "staff":
        order.handover_status = "staff_working"
        for line, entry in zip(order.items, payload.items):
            line.added_by = user.id
            line.notes = (entry.notes or payload.notes or "")[:500]
        if order.table: order.table.status = "occupied"
        _activity(db, tid, order.id, user.id, "order_started", f"table={order.table.table_number if order.table else ''}")
        db.commit()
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
    if payload.status == "cancelled":
        raise HTTPException(status_code=409, detail="Order cancellation requires a reason and manager approval")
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
def api_recent_orders(limit: int = 5, db: Session = Depends(get_db), user: User = Depends(require_work_role("cashier", "manager", "owner", "admin"))):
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
                "notes": getattr(it, "notes", None),
            }
            for it in (o.items or [])
        ],
    }


@router.get("/api/{order_id}/kot")
def api_get_kot(order_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("kitchen", "cashier", "staff", "manager", "owner", "admin"))):
    o = order_service.get_order(db, order_id, tenant_id=get_tenant_id(user))
    if not o:
        raise HTTPException(404, "Order not found")
    if (user.role or "").lower() == "staff" and not _staff_has_table_access(db, get_tenant_id(user), o, user.id):
        raise HTTPException(403, "You cannot access this table order")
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
    if (user.role or "").lower() == "staff" and not _staff_has_table_access(db, tid, o, user.id):
        raise HTTPException(status_code=403, detail="You cannot access this table order")
    if width not in (58, 80):
        raise HTTPException(status_code=400, detail="Paper width must be 58 or 80 mm")

    esc = _html.escape
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    rest_name = esc(restaurant_display_name(restaurant.name if restaurant else None))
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


def _activity(db, tid, order_id, actor_id, action, details=None, item_id=None):
    db.add(OrderActivity(tenant_id=tid, order_id=order_id, actor_id=actor_id,
                         action=action, details=details, item_id=item_id))


def _assignment(db, tid, table_id, staff_id=None):
    q = db.query(TableAssignment).filter(TableAssignment.tenant_id == tid,
        TableAssignment.table_id == table_id, TableAssignment.released_at.is_(None))
    if staff_id is not None: q = q.filter(TableAssignment.staff_user_id == staff_id)
    return q.first()


def _staff_has_table_access(db, tid, order, staff_id):
    """Current table assignment controls access, including after a transfer."""
    return bool(order and order.table_id and ((a := _assignment(db, tid, order.table_id)) is None or a.staff_user_id == staff_id))


@router.get("/staff", response_class=HTMLResponse)
def staff_dashboard(request: Request, user: User = Depends(require_work_role("staff", "cashier", "manager", "owner", "admin"))):
    role = (user.role or "staff").lower()
    return templates.TemplateResponse(request, "order_status.html", {"user": user,
        "is_staff_view": role == "staff", "can_bill_orders": role != "staff", "is_manager_view": role in ("manager", "owner", "admin")})


@router.get("/api/staff/tables")
def staff_tables(db: Session = Depends(get_db), user: User = Depends(require_work_role("staff", "manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    q = db.query(DiningTable).filter(DiningTable.tenant_id == tid, DiningTable.is_active.is_(True))
    if (user.role or "").lower() == "staff":
        ids = [a.table_id for a in db.query(TableAssignment).filter(TableAssignment.tenant_id == tid,
            TableAssignment.staff_user_id == user.id, TableAssignment.released_at.is_(None)).all()]
        q = q.filter(DiningTable.id.notin_([a.table_id for a in db.query(TableAssignment).filter(TableAssignment.tenant_id == tid, TableAssignment.released_at.is_(None), TableAssignment.staff_user_id != user.id).all()]))
    rows = []
    for t in q.order_by(DiningTable.table_number).all():
        a = _assignment(db, tid, t.id)
        rows.append({"id": t.id, "table_number": t.table_number, "status": t.status,
                     "staff_user_id": a.staff_user_id if a else None})
    return rows


@router.put("/api/staff/tables/{table_id}/assignment")
def assign_table(table_id: int, payload: dict = Body(...), db: Session = Depends(get_db),
                 user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    table = db.query(DiningTable).filter(DiningTable.id == table_id, DiningTable.tenant_id == tid).with_for_update().first()
    target_id = payload.get("staff_user_id")
    target = db.query(User).filter(User.id == target_id, User.tenant_id == tid, User.is_active.is_(True)).first() if target_id else None
    if not table or (target_id and (not target or (target.role or "").lower() != "staff")):
        raise HTTPException(404, "Table or active staff account not found")
    current = _assignment(db, tid, table_id)
    if current and target and current.staff_user_id == target.id: return {"ok": True, "staff_user_id": target.id}
    if current:
        current.released_at = datetime.utcnow(); current.released_by_id = user.id
        order = db.query(Order).filter(Order.tenant_id == tid, Order.table_id == table_id,
            Order.is_paid.is_(False), Order.handover_status.in_(("staff_working", "returned"))).first()
        if order: _activity(db, tid, order.id, user.id, "table_transferred", f"from={current.staff_user_id};to={target.id if target else 'unassigned'}")
    if target:
        db.add(TableAssignment(tenant_id=tid, restaurant_id=user.restaurant_id, table_id=table_id,
            staff_user_id=target.id, assigned_by_id=user.id))
    db.commit(); return {"ok": True, "staff_user_id": target.id if target else None}


@router.post("/api/staff/tables/{table_id}/order")
def start_table_order(table_id: int, payload: dict = Body(...), db: Session = Depends(get_db),
                      user: User = Depends(require_work_role("staff", "manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    table = db.query(DiningTable).filter(DiningTable.id == table_id, DiningTable.tenant_id == tid,
        DiningTable.is_active.is_(True)).with_for_update().first()
    if not table: raise HTTPException(404, "Table not found")
    if (user.role or "").lower() == "staff" and not (lambda a: a is None or a.staff_user_id == user.id)(_assignment(db, tid, table_id)):
        raise HTTPException(403, "This table is not assigned to you")
    order = db.query(Order).filter(Order.tenant_id == tid, Order.table_id == table_id,
        Order.is_paid.is_(False), Order.status != "cancelled",
        Order.handover_status.in_(("staff_working", "returned"))).with_for_update().first()
    if order:
        if order.handover_status == "returned": order.handover_status = "staff_working"
        if order.handover_status == "staff_working": order.return_reason = None
        db.commit(); return {"id": order.id, "order_number": order.order_number, "reused": True}
    items = payload.get("items") or []
    if not items: raise HTTPException(400, "Add at least one menu item")
    try:
        order = order_service.create_order(db, items=items, table_id=table_id, order_type="dine-in",
            created_by=user.id, tenant_id=tid, commit=False)
    except ValueError as exc:
        db.rollback(); raise HTTPException(400, str(exc))
    order.handover_status = "staff_working"
    order.return_reason = None
    for item in order.items: item.added_by = user.id
    table.status = "occupied"; _activity(db, tid, order.id, user.id, "order_started", f"table={table.table_number}")
    db.commit(); return {"id": order.id, "order_number": order.order_number, "reused": False}


@router.post("/api/{order_id}/items")
def add_order_items(order_id: int, payload: dict = Body(...), db: Session = Depends(get_db),
                    user: User = Depends(require_work_role("staff", "manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    order = db.query(Order).filter(Order.id == order_id, Order.tenant_id == tid).with_for_update().first()
    role = (user.role or "").lower()
    if not order or order.is_paid or order.status == "cancelled": raise HTTPException(404, "Open order not found")
    if order.handover_status not in ("staff_working", "returned"): raise HTTPException(409, "Order is already with cashier")
    if role == "staff" and not _staff_has_table_access(db, tid, order, user.id):
        raise HTTPException(403, "You cannot change this table order")
    added = []
    for row in payload.get("items", []):
        menu = db.query(MenuItem).filter(MenuItem.id == row.get("menu_item_id"), MenuItem.tenant_id == tid, MenuItem.is_available.is_(True)).first()
        qty = int(row.get("quantity", 1))
        if not menu or not 1 <= qty <= 1000:
            db.rollback(); raise HTTPException(400, "Menu item is unavailable or quantity is invalid")
        line = OrderItem(tenant_id=tid, restaurant_id=order.restaurant_id, order_id=order.id,
            menu_item_id=menu.id, item_name=menu.name, quantity=qty, unit_price=menu.price,
            subtotal=Decimal(str(menu.price)) * qty, notes=str(row.get("notes") or "")[:500],
            status="pending", added_by=user.id)
        db.add(line); db.flush(); added.append(line)
        _activity(db, tid, order.id, user.id, "item_added", f"{menu.name} x{qty}; {line.notes}", line.id)
    if not added: raise HTTPException(400, "Add at least one menu item")
    order.subtotal = sum((Decimal(str(i.subtotal)) for i in order.items), Decimal("0.00"))
    order.total_amount = order.subtotal; order.status = "pending"; order.handover_status = "staff_working"
    db.commit(); return {"id": order.id, "total_amount": float(order.total_amount), "added": len(added)}


@router.patch("/api/items/{item_id}/status")
def update_item_status(item_id: int, payload: dict = Body(...), db: Session = Depends(get_db),
                       user: User = Depends(require_work_role("kitchen", "staff", "manager", "owner", "admin"))):
    tid = get_tenant_id(user); role = (user.role or "").lower()
    item = db.query(OrderItem).filter(OrderItem.id == item_id, OrderItem.tenant_id == tid).with_for_update().first()
    if not item: raise HTTPException(404, "Order item not found")
    allowed = {"pending": "preparing", "preparing": "ready", "ready": "served"}
    status = str(payload.get("status", "")).lower()
    if allowed.get(item.status) != status: raise HTTPException(409, "Invalid item status transition")
    if status == "served" and role not in ("staff", "manager", "owner", "admin"): raise HTTPException(403, "Only floor staff can mark items served")
    order = db.query(Order).filter(Order.id == item.order_id, Order.tenant_id == tid).with_for_update().first()
    if role == "staff" and not _staff_has_table_access(db, tid, order, user.id):
        raise HTTPException(403, "You cannot update this order")
    item.status = status
    if status == "served": item.served_by = user.id; item.served_at = datetime.utcnow()
    states = [i.status for i in order.items]
    order.status = "completed" if states and all(s == "served" for s in states) else ("ready" if states and all(s in ("ready", "served") for s in states) else ("preparing" if "preparing" in states else "pending"))
    _activity(db, tid, order.id, user.id, "item_status", f"{item.item_name}: {status}", item.id)
    db.commit(); return {"item_id": item.id, "status": item.status, "order_status": order.status}


@router.patch("/api/items/{item_id}")
def correct_order_item(item_id: int, payload: dict = Body(...), db: Session = Depends(get_db),
                       user: User = Depends(require_work_role("staff", "manager", "owner", "admin"))):
    tid = get_tenant_id(user); role = (user.role or "").lower()
    item = db.query(OrderItem).filter(OrderItem.id == item_id, OrderItem.tenant_id == tid).with_for_update().first()
    if not item: raise HTTPException(404, "Order item not found")
    order = db.query(Order).filter(Order.id == item.order_id, Order.tenant_id == tid).with_for_update().first()
    if order.is_paid or order.handover_status not in ("staff_working", "returned"):
        raise HTTPException(409, "Order is locked after cashier handover")
    if role == "staff" and not _staff_has_table_access(db, tid, order, user.id):
        raise HTTPException(403, "You cannot correct this table order")
    before = f"quantity={item.quantity}; notes={item.notes or ''}"
    try: qty = int(payload.get("quantity", item.quantity))
    except (TypeError, ValueError): raise HTTPException(400, "Quantity must be a whole number")
    if qty < 1 or qty > 1000: raise HTTPException(400, "Quantity must be between 1 and 1000")
    item.quantity = qty; item.subtotal = Decimal(str(item.unit_price)) * qty
    if "notes" in payload: item.notes = str(payload.get("notes") or "")[:500]
    item.status = "pending"; item.served_by = None; item.served_at = None
    item.updated_by = user.id
    order.subtotal = sum((Decimal(str(i.subtotal)) for i in order.items), Decimal("0.00")); order.total_amount = order.subtotal
    _activity(db, tid, order.id, user.id, "item_corrected", f"before {before}; after quantity={item.quantity}; notes={item.notes or ''}", item.id)
    db.commit(); return {"item_id": item.id, "quantity": item.quantity, "notes": item.notes, "total_amount": float(order.total_amount)}


@router.post("/api/{order_id}/handover")
def handover_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("staff", "manager", "owner", "admin"))):
    tid = get_tenant_id(user); role = (user.role or "").lower()
    order = db.query(Order).filter(Order.id == order_id, Order.tenant_id == tid).with_for_update().first()
    if not order or order.is_paid: raise HTTPException(404, "Open order not found")
    if role == "staff" and not _staff_has_table_access(db, tid, order, user.id):
        raise HTTPException(403, "You cannot hand over this order")
    if order.handover_status == "cashier_queue": return {"ok": True, "status": order.handover_status}
    if any(i.status != "served" for i in order.items): raise HTTPException(409, "Serve every item before handover")
    order.handover_status = "cashier_queue"; order.handed_over_at = datetime.utcnow(); order.handed_over_by = user.id
    _activity(db, tid, order.id, user.id, "sent_to_cashier")
    db.commit(); return {"ok": True, "status": order.handover_status}


@router.post("/api/{order_id}/return")
def return_order(order_id: int, payload: dict = Body(...), db: Session = Depends(get_db), user: User = Depends(require_work_role("cashier", "manager", "owner", "admin"))):
    reason = str(payload.get("reason", "")).strip()
    if not reason: raise HTTPException(400, "A return reason is required")
    tid = get_tenant_id(user); order = db.query(Order).filter(Order.id == order_id, Order.tenant_id == tid).with_for_update().first()
    if not order or order.handover_status != "cashier_queue" or order.is_paid: raise HTTPException(409, "Order is not awaiting cashier review")
    order.handover_status = "returned"; order.returned_at = datetime.utcnow(); order.return_reason = reason[:500]
    _activity(db, tid, order.id, user.id, "returned_to_staff", reason[:500]); db.commit()
    return {"ok": True, "status": "returned"}


@router.post("/api/{order_id}/cancellation-request")
def request_cancellation(order_id: int, payload: dict = Body(...), db: Session = Depends(get_db), user: User = Depends(require_work_role("staff", "cashier", "kitchen", "manager", "owner", "admin"))):
    reason = str(payload.get("reason", "")).strip()
    if not reason: raise HTTPException(400, "A cancellation reason is required")
    tid = get_tenant_id(user); order = db.query(Order).filter(Order.id == order_id, Order.tenant_id == tid, Order.is_paid.is_(False)).first()
    if not order: raise HTTPException(404, "Open order not found")
    if (user.role or "").lower() == "staff" and not _staff_has_table_access(db, tid, order, user.id):
        raise HTTPException(403, "You cannot request cancellation for this order")
    row = CancellationRequest(tenant_id=tid, restaurant_id=user.restaurant_id, order_id=order.id, requested_by_id=user.id, reason=reason[:500])
    db.add(row); _activity(db, tid, order.id, user.id, "cancellation_requested", reason[:500]); db.commit()
    return {"id": row.id, "status": row.status}


@router.get("/api/cancellation-requests")
def list_cancellation_requests(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    rows = db.query(CancellationRequest).filter(CancellationRequest.tenant_id == tid,
        CancellationRequest.status == "pending").order_by(CancellationRequest.id.asc()).all()
    return [{"id": r.id, "order_id": r.order_id, "order_number": r.order.order_number if r.order else None,
             "reason": r.reason, "requested_by": r.requested_by_id} for r in rows]


@router.post("/api/cancellation-requests/{request_id}/review")
def review_cancellation(request_id: int, payload: dict = Body(...), db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user); row = db.query(CancellationRequest).filter(CancellationRequest.id == request_id, CancellationRequest.tenant_id == tid).with_for_update().first()
    decision = str(payload.get("decision", "")).lower()
    if not row or row.status != "pending": raise HTTPException(404, "Pending request not found")
    if decision not in ("approve", "reject"): raise HTTPException(400, "Decision must be approve or reject")
    row.status = "approved" if decision == "approve" else "rejected"; row.reviewed_by_id = user.id; row.reviewed_at = datetime.utcnow()
    order = db.query(Order).filter(Order.id == row.order_id, Order.tenant_id == tid).with_for_update().first()
    if decision == "approve" and order:
        order.status = "cancelled"; order.handover_status = "cancelled"
        if order.table: order.table.status = "free"
    _activity(db, tid, row.order_id, user.id, "cancellation_" + row.status, row.reason); db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/api/staff/shift/start")
def start_shift(db: Session = Depends(get_db), user: User = Depends(require_work_role("staff"))):
    tid = get_tenant_id(user); row = db.query(StaffShift).filter(StaffShift.tenant_id == tid, StaffShift.user_id == user.id, StaffShift.ended_at.is_(None)).first()
    if row: return {"id": row.id, "started_at": row.started_at.isoformat(), "already_open": True}
    row = StaffShift(tenant_id=tid, restaurant_id=user.restaurant_id, user_id=user.id)
    db.add(row); db.commit(); return {"id": row.id, "started_at": row.started_at.isoformat()}


@router.post("/api/staff/shift/end")
def end_shift(db: Session = Depends(get_db), user: User = Depends(require_work_role("staff"))):
    tid = get_tenant_id(user); row = db.query(StaffShift).filter(StaffShift.tenant_id == tid, StaffShift.user_id == user.id, StaffShift.ended_at.is_(None)).with_for_update().first()
    if not row: raise HTTPException(409, "No active shift")
    row.ended_at = datetime.utcnow()
    summary = db.query(Order.table_id).filter(Order.tenant_id == tid, Order.created_by == user.id,
        Order.created_at >= row.started_at, Order.created_at <= row.ended_at, Order.table_id.isnot(None)).distinct().count()
    completed = db.query(Order.id).filter(Order.tenant_id == tid, Order.created_by == user.id,
        Order.created_at >= row.started_at, Order.created_at <= row.ended_at, Order.is_paid.is_(True)).count()
    db.commit(); return {"id": row.id, "ended_at": row.ended_at.isoformat(), "tables_handled": summary, "orders_completed": completed}


@router.get("/api/staff/history")
def staff_history(date_from: str | None = None, date_to: str | None = None, staff_id: int | None = None,
                  db: Session = Depends(get_db), user: User = Depends(require_work_role("staff", "cashier", "manager", "owner", "admin"))):
    tid = get_tenant_id(user); role = (user.role or "").lower()
    q = db.query(Order).filter(Order.tenant_id == tid, Order.order_type == "dine-in")
    history_staff_id = user.id if role == "staff" else staff_id
    if history_staff_id:
        acted_orders = db.query(OrderActivity.order_id).filter(
            OrderActivity.tenant_id == tid, OrderActivity.actor_id == history_staff_id
        )
        q = q.filter((Order.created_by == history_staff_id) | Order.id.in_(acted_orders))
    if date_from:
        try: q = q.filter(Order.created_at >= datetime.fromisoformat(date_from))
        except ValueError: raise HTTPException(400, "date_from must be YYYY-MM-DD")
    if date_to:
        try: q = q.filter(Order.created_at < datetime.fromisoformat(date_to) + timedelta(days=1))
        except ValueError: raise HTTPException(400, "date_to must be YYYY-MM-DD")
    return [{"id": o.id, "order_number": o.order_number, "staff_name": ((o.created_by_user.full_name or o.created_by_user.username) if o.created_by_user else "â€”"),
        "staff_id": o.created_by, "table_number": o.table.table_number if o.table else None,
        "items": [{"name": i.item_name, "quantity": i.quantity, "notes": i.notes,
                   "added_at": i.added_at.isoformat() if i.added_at else None,
                   "added_by": i.added_by, "status": i.status} for i in o.items],
        "total_amount": float(o.total_amount), "created_at": o.created_at.isoformat() if o.created_at else None,
        "handover_at": o.handed_over_at.isoformat() if o.handed_over_at else None,
        "billing_status": o.handover_status,
        "payment_status": (o.bill.payment_status if o.bill else ("paid" if o.is_paid else "unpaid"))}
        for o in q.order_by(Order.created_at.desc()).limit(500).all()]


@router.get("/api/staff/list")
def staff_list(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    users = db.query(User).filter(User.tenant_id == tid, User.is_active.is_(True), User.role == "staff").order_by(User.full_name, User.username).all()
    return [{"id": u.id, "name": u.full_name or u.username} for u in users]


@router.get("/api/staff/shifts")
def staff_shifts(date_from: str | None = None, date_to: str | None = None, staff_id: int | None = None,
                 db: Session = Depends(get_db), user: User = Depends(require_work_role("staff", "manager", "owner", "admin"))):
    tid = get_tenant_id(user); role = (user.role or "").lower()
    q = db.query(StaffShift).filter(StaffShift.tenant_id == tid)
    if role == "staff": q = q.filter(StaffShift.user_id == user.id)
    elif staff_id: q = q.filter(StaffShift.user_id == staff_id)
    if date_from:
        try: q = q.filter(StaffShift.started_at >= datetime.fromisoformat(date_from))
        except ValueError: raise HTTPException(400, "date_from must be YYYY-MM-DD")
    if date_to:
        try: q = q.filter(StaffShift.started_at < datetime.fromisoformat(date_to) + timedelta(days=1))
        except ValueError: raise HTTPException(400, "date_to must be YYYY-MM-DD")
    output = []
    for shift in q.order_by(StaffShift.started_at.desc()).limit(300).all():
        orders = db.query(Order).filter(Order.tenant_id == tid, Order.created_by == shift.user_id,
            Order.created_at >= shift.started_at, Order.created_at <= (shift.ended_at or datetime.utcnow())).all()
        output.append({"id": shift.id, "staff_id": shift.user_id,
            "staff_name": (db.query(User).filter(User.id == shift.user_id).first().full_name or db.query(User).filter(User.id == shift.user_id).first().username),
            "started_at": shift.started_at.isoformat(), "ended_at": shift.ended_at.isoformat() if shift.ended_at else None,
            "tables_handled": len({o.table_id for o in orders if o.table_id is not None}),
            "orders_completed": sum(1 for o in orders if o.is_paid)})
    return output

