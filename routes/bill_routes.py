import html as _html
import logging
import threading
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config.database import get_db
from dependencies.auth import get_tenant_id, require_login, require_role, require_work_role
from models.restaurant import Restaurant
from models.order import Order
from models.user import User
from schemas.bill import BillCreate, CheckoutCreate
from services import billing_service, inventory_service, order_service, payment_service
from utils.audit import log_audit
from utils.branding import restaurant_display_name
from utils.receipt import format_receipt_80
from utils.timezone import format_local_datetime, to_local_datetime

logger = logging.getLogger("snack_city.bills")
router = APIRouter(tags=["bills"])
templates = Jinja2Templates(directory="templates")
_checkout_lock = threading.Lock()


@router.get("/bills", response_class=HTMLResponse)
@router.get("/bills/", response_class=HTMLResponse)
def bills_page(request: Request, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    bills = billing_service.list_bills(db, tenant_id=tid)
    for b in bills:
        b.created_at = to_local_datetime(b.created_at)
    return templates.TemplateResponse(
        request=request,
        name="bills.html",
        context={"bills": bills, "user": user},
    )


@router.get("/bills/api")
@router.get("/api/bills")
def api_list(db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    bills = billing_service.list_bills(db, tenant_id=tid)
    return [
        {
            "id": b.id,
            "bill_number": b.bill_number,
            "order_id": b.order_id,
            "subtotal": b.subtotal,
            "tax_percent": b.tax_percent,
            "tax": b.tax,
            "discount": b.discount,
            "service_charge": b.service_charge,
            "round_off": b.round_off,
            "total": b.total,
            "payment_method": b.payment_method,
            "payment_status": b.payment_status,
            "status": b.status,
            "customer_name": b.customer_name,
            "customer_phone": b.customer_phone,
            "is_printed": bool(b.is_printed),
            "created_at": format_local_datetime(b.created_at, "%Y-%m-%d %H:%M:%S") if b.created_at else "",
        }
        for b in bills
    ]


@router.post("/bills/api")
@router.post("/api/bills")
def api_create_bill(
    payload: BillCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "owner", "admin")),
):
    tid = get_tenant_id(user)
    try:
        b = billing_service.create_bill(
            db=db,
            order_id=payload.order_id,
            discount=payload.discount,
            payment_method=payload.payment_method,
            notes=payload.notes or "",
            parcel_charge=payload.parcel_charge,
            tenant_id=tid,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "id": b.id,
        "bill_number": b.bill_number,
        "order_id": b.order_id,
        "total": b.total,
        "status": "success",
    }


@router.get("/bills/api/{bill_id}")
@router.get("/api/bills/{bill_id}")
def api_get_bill(bill_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "owner", "admin"))):
    tid = get_tenant_id(user)
    bill = billing_service.get_bill(db, bill_id, tenant_id=tid)
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    order = order_service.get_order(db, bill.order_id, tenant_id=tid)
    return {
        "id": bill.id,
        "bill_number": bill.bill_number,
        "order_id": bill.order_id,
        "order_number": order.order_number if order else f"ORD-{bill.order_id}",
        "subtotal": bill.subtotal,
        "tax_percent": bill.tax_percent,
        "tax": bill.tax,
        "discount": bill.discount,
        "service_charge": bill.service_charge,
        "round_off": bill.round_off,
        "total": bill.total,
        "payment_method": bill.payment_method,
        "payment_status": bill.payment_status,
        "status": bill.status,
        "customer_name": bill.customer_name,
        "customer_phone": bill.customer_phone,
        "created_at": format_local_datetime(bill.created_at, "%Y-%m-%d %H:%M:%S") if bill.created_at else "",
        "items": [
            {
                "item_name": it.item_name,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "subtotal": it.subtotal,
            }
            for it in (order.items if order else [])
        ],
    }


def _checkout_response(bill, order, parcel_charge=0.0):
    return {
        "status": "success",
        "message": "Bill settled successfully",
        "id": bill.id,
        "bill_id": bill.id,
        "bill_number": bill.bill_number,
        "order_id": order.id if order else bill.order_id,
        "order_number": (order.order_number if order else None) or f"ORD-{bill.order_id}",
        "subtotal": bill.subtotal,
        "tax": bill.tax,
        "tax_percent": bill.tax_percent,
        "discount": bill.discount,
        "service_charge": bill.service_charge,
        "round_off": bill.round_off,
        "parcel_charge": parcel_charge if parcel_charge is not None else (bill.service_charge or 0.0),
        "total": bill.total,
        "payment_method": bill.payment_method,
        "payment_status": bill.payment_status,
    }


@router.post("/bills/api/checkout")
@router.post("/bill/api/checkout")
@router.post("/api/checkout")
@router.post("/checkout")
def api_checkout(
    payload: CheckoutCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "cashier", "owner", "admin")),
):
    """Atomic tenant-isolated settlement of POS order."""
    tid = get_tenant_id(user)
    try:
        idem_key = (payload.idempotency_key or request.headers.get("X-Idempotency-Key") or "").strip() or None
        if idem_key:
            existing_bill = billing_service.get_bill_by_idempotency_key(db, idem_key, tenant_id=tid)
            if existing_bill:
                existing_order = order_service.get_order(db, existing_bill.order_id, tenant_id=tid)
                return _checkout_response(existing_bill, existing_order, existing_bill.service_charge or 0.0)

        order_data = payload.order
        if not order_data.items:
            raise HTTPException(status_code=400, detail="Cart cannot be empty")

        items_payload = [
            {"menu_item_id": item.menu_item_id, "quantity": item.quantity}
            for item in order_data.items
        ]
        user_id = getattr(user, "id", None) if not isinstance(user, dict) else user.get("id")

        with _checkout_lock:
            for attempt in range(3):
                try:
                    if payload.existing_order_id:
                        order = db.query(Order).filter(
                            Order.id == payload.existing_order_id,
                            Order.tenant_id == tid,
                        ).with_for_update().first()
                        if not order:
                            raise HTTPException(status_code=404, detail="Open order not found")
                        if order.is_paid or order.bill_id:
                            raise HTTPException(status_code=409, detail="This order has already been billed")
                        if order.status == "cancelled":
                            raise HTTPException(status_code=409, detail="Cancelled orders cannot be billed")
                        if order.order_type != "dine-in":
                            raise HTTPException(status_code=400, detail="Only dine-in orders can be settled from the running table board")
                        if order.handover_status != "cashier_queue":
                            raise HTTPException(status_code=409, detail="Staff has not handed this order to the cashier")
                    else:
                        order = order_service.create_order(
                            db=db,
                            customer_id=order_data.customer_id,
                            items=items_payload,
                            table_id=order_data.table_id,
                            order_type=order_data.order_type,
                            created_by=user_id,
                            notes=order_data.notes,
                            customer_name=order_data.customer_name,
                            customer_phone=order_data.customer_phone,
                            tenant_id=tid,
                            commit=False,
                        )

                    bill = billing_service.create_bill(
                        db=db,
                        order_id=order.id,
                        discount=payload.discount,
                        payment_method=payload.payment_method,
                        notes=order_data.notes,
                        parcel_charge=payload.parcel_charge,
                        idempotency_key=idem_key,
                        tenant_id=tid,
                        commit=False,
                        amount_paid=(
                            payload.amount_paid
                            if payload.amount_paid is not None
                            else Decimal("0.00")
                        ),
                    )

                    amount_to_pay = (
                        payload.amount_paid
                        if payload.amount_paid is not None
                        else bill.total
                    )
                    if amount_to_pay > 0:
                        payment_service.create_payment(
                            db=db,
                            order_id=order.id,
                            method=payload.payment_method,
                            amount=amount_to_pay,
                            reference=payload.reference,
                            processed_by=user_id,
                            tenant_id=tid,
                            commit=False,
                        )

                    inventory_service.consume_for_order(db, order.id, tenant_id=tid)

                    db.commit()
                    db.refresh(bill)
                    db.refresh(order)
                    break
                except IntegrityError:
                    db.rollback()
                    if idem_key:
                        existing_bill = billing_service.get_bill_by_idempotency_key(db, idem_key, tenant_id=tid)
                        if existing_bill:
                            existing_order = order_service.get_order(db, existing_bill.order_id, tenant_id=tid)
                            return _checkout_response(existing_bill, existing_order, existing_bill.service_charge or 0.0)
                    if attempt == 2:
                        raise HTTPException(status_code=409, detail="Concurrent checkout conflict; please retry")

        logger.info(f"Checkout completed: tenant={tid} Bill #{bill.bill_number} Order #{order.id} (₹{bill.total})")
        return _checkout_response(bill, order, payload.parcel_charge)

    except HTTPException:
        db.rollback()
        raise
    except ValueError as val_err:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as exc:
        db.rollback()
        logger.error(f"Checkout transaction failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Checkout failed due to an internal error")


@router.get("/bills/receipt/{bill_id}", response_class=PlainTextResponse)
def print_receipt_plain(bill_id: int, db: Session = Depends(get_db), user: User = Depends(require_work_role("manager", "cashier", "owner", "admin"))):
    tid = get_tenant_id(user)
    bill = billing_service.get_bill(db, bill_id, tenant_id=tid)
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    order = order_service.get_order(db, bill.order_id, tenant_id=tid)
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    text = format_receipt_80(order, bill, restaurant)
    billing_service.mark_printed(db, bill_id, tenant_id=tid)
    return PlainTextResponse(text, media_type="text/plain")


@router.get("/bills/receipt-html/{bill_id}", response_class=HTMLResponse)
def receipt_page_html(
    bill_id: int,
    request: Request,
    width: int = Query(80),
    db: Session = Depends(get_db),
    user: User = Depends(require_work_role("manager", "cashier", "owner", "admin")),
):
    """Render high-fidelity 80mm/58mm thermal receipt strictly for the caller's restaurant."""
    tid = get_tenant_id(user)
    bill = billing_service.get_bill(db, bill_id, tenant_id=tid)
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    if width not in (58, 80):
        raise HTTPException(status_code=400, detail="Paper width must be 58 or 80 mm")

    order = order_service.get_order(db, bill.order_id, tenant_id=tid)
    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == tid).first()
    billing_service.mark_printed(db, bill_id, tenant_id=tid)

    esc = _html.escape
    rest_name = esc(restaurant_display_name(restaurant.name if restaurant else None))
    rest_addr = esc(restaurant.address if restaurant and restaurant.address else "")
    rest_phone = esc(restaurant.phone if restaurant and restaurant.phone else "")
    rest_gst = f"<div>GSTIN: {esc(restaurant.gst_number)}</div>" if (restaurant and restaurant.gst_number) else ""
    rest_footer = esc(restaurant.receipt_footer if restaurant and restaurant.receipt_footer else "Thank you for your visit!")

    items = order.items if order else []
    items_html = "".join([
        f"""
        <tr>
            <td style="padding: 4px 0; text-align: left;">{esc(str(it.item_name))}</td>
            <td style="padding: 4px 0; text-align: center;">{int(it.quantity)}</td>
            <td style="padding: 4px 0; text-align: right;">₹{it.unit_price:.2f}</td>
            <td style="padding: 4px 0; text-align: right; font-weight: 600;">₹{it.subtotal:.2f}</td>
        </tr>
        """ for it in items
    ])

    formatted_time = esc(format_local_datetime(bill.created_at, "%d-%b-%Y %I:%M %p") if bill.created_at else "")
    safe_bill_number = esc(str(bill.bill_number))
    safe_order_label = esc(order.order_number if order and order.order_number else f"#{bill.order_id}")
    safe_order_type = esc((order.order_type or "POS").upper() if order else "POS")
    safe_cust_name = esc(str(bill.customer_name)) if bill.customer_name else ""
    safe_cust_phone = esc(str(bill.customer_phone)) if bill.customer_phone else ""
    safe_pay_method = esc((bill.payment_method or "").upper())
    safe_pay_status = esc((bill.payment_status or "").upper())
    cancellation_notice = (
        f'<div class="divider"></div><strong>CANCELLED BILL</strong><div>{esc(bill.cancel_reason or "")}</div>'
        if bill.status == "cancelled"
        else ""
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Receipt - {safe_bill_number}</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Plus+Jakarta+Sans:wght@500;700&display=swap');
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'JetBrains Mono', 'Courier New', Courier, monospace;
      background: #0f172a;
      color: #111;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 24px 12px;
    }}
    .receipt-container {{
      background: #ffffff;
      width: 100%;
      max-width: {width}mm;
      padding: 4mm;
      border-radius: 8px;
      box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.5), 0 8px 10px -6px rgba(0, 0, 0, 0.5);
    }}
    .no-print-toolbar {{
      width: 100%;
      max-width: {width}mm;
      display: flex;
      gap: 10px;
      margin-bottom: 16px;
    }}
    .btn {{
      flex: 1;
      padding: 10px 16px;
      border-radius: 6px;
      font-family: 'Plus Jakarta Sans', sans-serif;
      font-weight: 700;
      font-size: 14px;
      cursor: pointer;
      border: none;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: all 0.2s ease;
    }}
    .btn-print {{ background: #ea580c; color: #ffffff; }}
    .btn-print:hover {{ background: #c2410c; }}
    .btn-close {{ background: #334155; color: #e2e8f0; }}
    .btn-close:hover {{ background: #475569; }}

    .center {{ text-align: center; }}
    .store-title {{ font-size: 19px; font-weight: 700; text-transform: uppercase; margin-bottom: 4px; }}
    .store-sub {{ font-size: 12px; color: #444; line-height: 1.4; }}
    .divider {{ border-top: 1px dashed #666; margin: 12px 0; }}
    .meta-grid {{ font-size: 12px; line-height: 1.5; }}
    .meta-row {{ display: flex; justify-content: space-between; }}

    table {{ width: 100%; border-collapse: collapse; table-layout: fixed; font-size: {9 if width == 58 else 11}px; margin: 8px 0; }}
    th {{ border-bottom: 1px dashed #666; padding: 4px 0; text-align: left; font-size: 11px; color: #333; }}

    .totals-area {{ font-size: 13px; line-height: 1.6; }}
    .totals-row {{ display: flex; justify-content: space-between; }}
    .grand-total {{
      font-size: 16px;
      font-weight: 700;
      border-top: 1px dashed #000;
      border-bottom: 2px solid #000;
      padding: 6px 0;
      margin-top: 6px;
    }}
    .footer-msg {{ text-align: center; font-size: 11px; color: #555; margin-top: 16px; line-height: 1.4; }}

    @media print {{
      body {{ background: #fff !important; padding: 0 !important; color: #000 !important; }}
      .no-print-toolbar {{ display: none !important; }}
      .receipt-container {{
        box-shadow: none !important;
        border-radius: 0 !important;
        padding: 4px !important;
        width: {width}mm !important;
        max-width: {width}mm !important;
      }}
      @page {{ size: {width}mm auto; margin: 0; }}
    }}
  </style>
</head>
<body>
  <div class="no-print-toolbar">
    <button class="btn btn-print" onclick="window.print()">🖨️ Print Receipt</button>
    <button class="btn btn-close" onclick="window.close()">✕ Close</button>
  </div>

  <div class="receipt-container">
    <div class="center">
      <div class="store-title">{rest_name}</div>
      <div class="store-sub">{rest_addr}</div>
      <div class="store-sub">Tel: {rest_phone}</div>
      <div class="store-sub">{rest_gst}</div>
    </div>

    <div class="divider"></div>

    <div class="meta-grid">
      <div class="meta-row"><span>Bill No:</span><strong>{safe_bill_number}</strong></div>
      <div class="meta-row"><span>Date:</span><span>{formatted_time}</span></div>
      <div class="meta-row"><span>Order:</span><span>{safe_order_label} ({safe_order_type})</span></div>
      {f'<div class="meta-row"><span>Customer:</span><span>{safe_cust_name}</span></div>' if safe_cust_name else ''}
      {f'<div class="meta-row"><span>Phone:</span><span>{safe_cust_phone}</span></div>' if safe_cust_phone else ''}
    </div>

    <div class="divider"></div>

    <table>
      <thead>
        <tr>
          <th style="width: 35%;">Item</th>
          <th style="width: 12%; text-align: center;">Qty</th>
          <th style="width: 26.5%; text-align: right;">Rate</th>
          <th style="width: 26.5%; text-align: right;">Amount</th>
        </tr>
      </thead>
      <tbody>
        {items_html}
      </tbody>
    </table>

    <div class="divider"></div>

    <div class="totals-area">
      <div class="totals-row"><span>Subtotal:</span><span>₹{bill.subtotal:.2f}</span></div>
      {f'<div class="totals-row"><span>Tax ({bill.tax_percent}%):</span><span>₹{bill.tax:.2f}</span></div>' if bill.tax > 0 else ''}
      {f'<div class="totals-row"><span>Packaging / Parcel:</span><span>₹{bill.service_charge:.2f}</span></div>' if bill.service_charge > 0 else ''}
      {f'<div class="totals-row"><span>Discount:</span><span>-₹{bill.discount:.2f}</span></div>' if bill.discount > 0 else ''}
      {f'<div class="totals-row"><span>Round Off:</span><span>{"-" if bill.round_off < 0 else "+"}₹{abs(bill.round_off):.2f}</span></div>' if bill.round_off != 0 else ''}
      <div class="totals-row grand-total">
        <span>TOTAL DUE:</span>
        <span>₹{bill.total:.2f}</span>
      </div>
      <div class="totals-row" style="margin-top: 4px; font-size: 12px;">
        <span>Payment Method:</span>
        <strong>{safe_pay_method} ({safe_pay_status})</strong>
      </div>
    </div>

    <div class="divider"></div>
    {cancellation_notice}

    <div class="footer-msg">
      <p>{rest_footer}</p>
      <p style="margin-top: 4px; font-size: 10px;">Powered by Bizflow</p>
    </div>
  </div>

  <script>
    if (new URLSearchParams(window.location.search).get('autoprint') === '1') {{
      window.addEventListener('load', function() {{
        window.print();
      }});
    }}
  </script>
</body>
</html>"""
    return HTMLResponse(content=html)


@router.delete("/bills/api/{bill_id}")
@router.delete("/api/bills/{bill_id}")
@router.post("/api/bills/{bill_id}/cancel")
def api_delete_bill(
    bill_id: int,
    request: Request,
    reason: Optional[str] = Query(None, max_length=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "manager", "owner")),
):
    tid = get_tenant_id(user)
    user_id = getattr(user, "id", None) if not isinstance(user, dict) else user.get("id")
    try:
        bill = billing_service.cancel_bill(
            db,
            bill_id,
            tenant_id=tid,
            reason=reason,
            cancelled_by=user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    log_audit(db, "BILL_CANCELLED", user=user, resource="bill", resource_id=bill_id, details=reason, request=request)
    return {"success": True, "status": "cancelled", "message": "Bill cancelled; record retained"}
