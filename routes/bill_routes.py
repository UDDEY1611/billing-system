from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login
from services import billing_service, order_service
from services import payment_service
from models.restaurant import Restaurant
from schemas.bill import BillCreate, CheckoutCreate
from utils.receipt import format_receipt_80
from utils.timezone import format_local_datetime, to_local_datetime

router = APIRouter(prefix="/bills", tags=["bills"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def bills_page(request: Request, db: Session = Depends(get_db),
               user: dict = Depends(require_login)):
    bills = billing_service.list_bills(db)
    for bill in bills:
        bill.created_at = to_local_datetime(bill.created_at)
    return templates.TemplateResponse(
        request=request,
        name="bills.html",
        context={"bills": bills, "user": user},
    )


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    bills = billing_service.list_bills(db)
    return [
        {
            "id": b.id,
            "bill_number": b.bill_number,
            "order_id": b.order_id,
            "subtotal": b.subtotal,
            "tax_percent": b.tax_percent,
            "tax": b.tax,
            "discount": b.discount,
            "round_off": b.round_off,
            "total": b.total,
            "payment_method": b.payment_method,
            "customer_name": b.customer_name,
            "customer_phone": b.customer_phone,
            "created_at": format_local_datetime(b.created_at, "%Y-%m-%d %H:%M:%S") if b.created_at else "",
        }
        for b in bills
    ]


@router.get("/api/{bill_id}")
def api_get_bill(bill_id: int, db: Session = Depends(get_db)):
    bill = billing_service.get_bill(db, bill_id)
    if not bill:
        raise HTTPException(404, "Bill not found")
    order = order_service.get_order(db, bill.order_id)
    return {
        "id": bill.id,
        "bill_number": bill.bill_number,
        "order_id": bill.order_id,
        "subtotal": bill.subtotal,
        "tax_percent": bill.tax_percent,
        "tax": bill.tax,
        "discount": bill.discount,
        "round_off": bill.round_off,
        "total": bill.total,
        "payment_method": bill.payment_method,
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


@router.post("/api")
def api_create(payload: BillCreate, db: Session = Depends(get_db)):
    try:
        bill = billing_service.create_bill(
            db, payload.order_id, payload.discount, payload.payment_method,
            parcel_charge=getattr(payload, "parcel_charge", 0.0),
        )
        return {
            "id": bill.id,
            "bill_number": bill.bill_number,
            "order_id": bill.order_id,
            "total": bill.total,
            "payment_method": bill.payment_method,
        }
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/api/checkout")
def api_checkout(payload: CheckoutCreate, db: Session = Depends(get_db),
                 user: dict = Depends(require_login)):
    try:
        order_payload = payload.order
        order = order_service.create_order(
            db,
            customer_id=order_payload.customer_id,
            items=[item.model_dump() for item in order_payload.items],
            table_id=order_payload.table_id,
            order_type=order_payload.order_type,
            created_by=user.get("id"),
            notes=order_payload.notes,
            customer_name=order_payload.customer_name,
            customer_phone=order_payload.customer_phone,
            commit=False,
        )
        bill = billing_service.create_bill(
            db, order.id, payload.discount, payload.payment_method,
            parcel_charge=getattr(payload, "parcel_charge", 0.0), commit=False
        )
        # keep the order's total in sync with the bill (parcel + round-off included)
        order.total_amount = bill.total
        db.flush()
        order.total_amount = bill.total
        db.flush()
        payment_service.create_payment(
            db,
            order.id,
            payload.payment_method,
            bill.total,
            reference=payload.reference,
            processed_by=user.get("id"),
            commit=False,
        )
        db.commit()
        db.refresh(bill)
        return {
            "id": bill.id,
            "bill_number": bill.bill_number,
            "order_id": order.id,
            "order_number": order.order_number,
            "subtotal": bill.subtotal,
            "tax_percent": bill.tax_percent,
            "tax": bill.tax,
            "discount": bill.discount,
            "round_off": bill.round_off,
            "total": bill.total,
            "payment_method": bill.payment_method,
            "payment_status": bill.payment_status,
            "parcel_charge": float(getattr(bill, "parcel_charge", 0) or 0),
        }
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    except Exception:
        db.rollback()
        raise


@router.get("/receipt/{bill_id}", response_class=PlainTextResponse)
def print_receipt(bill_id: int, db: Session = Depends(get_db),
                  user: dict = Depends(require_login)):
    bill = billing_service.get_bill(db, bill_id)
    if not bill:
        raise HTTPException(404, "Bill not found")
    order = order_service.get_order(db, bill.order_id)
    restaurant = db.query(Restaurant).first()
    text = format_receipt_80(order, bill, restaurant)
    billing_service.mark_printed(db, bill_id)
    return PlainTextResponse(text, media_type="text/plain")


@router.get("/receipt-html/{bill_id}", response_class=HTMLResponse)
def receipt_html(bill_id: int, request: Request, db: Session = Depends(get_db)):
    bill = billing_service.get_bill(db, bill_id)
    if not bill:
        raise HTTPException(404, "Bill not found")
    order = order_service.get_order(db, bill.order_id)
    restaurant = db.query(Restaurant).first()
    billing_service.mark_printed(db, bill_id)

    rest_name = (restaurant.name if restaurant and restaurant.name else "RECEIPT")
    rest_addr = (restaurant.address if restaurant and restaurant.address else "")
    rest_phone = (restaurant.phone if restaurant and restaurant.phone else "")
    rest_gst = f"<p><b>GSTIN:</b> {restaurant.gst_number}</p>" if (restaurant and restaurant.gst_number) else ""
    rest_footer = (restaurant.receipt_footer if restaurant and restaurant.receipt_footer else "Thank you!")

    items_rows = "".join(
        f"<tr><td>{it.item_name}</td><td style='text-align:center;'>{it.quantity}</td>"
        f"<td style='text-align:right;'>₹{it.unit_price:.2f}</td>"
        f"<td style='text-align:right;'>₹{it.subtotal:.2f}</td></tr>"
        for it in (order.items if order else [])
    )

    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Bill #{bill.bill_number}</title>
<style>
body {{ font-family: 'Courier New', Courier, monospace; width: 300px; margin: 0 auto; padding: 12px; color: #111; font-size: 13px; }}
.header {{ text-align: center; margin-bottom: 8px; }}
.header h2 {{ margin: 0 0 4px; font-size: 18px; text-transform: uppercase; }}
.header p {{ margin: 2px 0; font-size: 11px; }}
.divider {{ border-top: 1px dashed #555; margin: 8px 0; }}
.info {{ font-size: 11px; line-height: 1.4; }}
table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin: 6px 0; }}
table th {{ border-bottom: 1px dashed #555; padding: 4px 0; font-size: 11px; text-align: left; }}
table td {{ padding: 4px 0; }}
.totals {{ margin-top: 6px; font-size: 12px; }}
.totals-row {{ display: flex; justify-content: space-between; padding: 2px 0; }}
.grand-total {{ font-size: 16px; font-weight: bold; border-top: 1px dashed #000; border-bottom: 1px dashed #000; padding: 6px 0; margin-top: 4px; }}
.footer {{ text-align: center; margin-top: 12px; font-size: 11px; }}
@media print {{
  @page {{ margin: 0; }}
  body {{ width: 100%; padding: 8px; }}
  .no-print {{ display: none; }}
}}
.no-print-bar {{ text-align: center; margin-bottom: 15px; padding: 8px; background: #e0f2fe; border-radius: 6px; }}
.btn-print {{ background: #0284c7; color: #fff; border: none; padding: 6px 14px; border-radius: 4px; cursor: pointer; font-weight: bold; }}
</style></head>
<body>
<div class="no-print no-print-bar">
  <button class="btn-print" onclick="window.print()">🖨️ Print Receipt</button>
</div>
<div class="header">
  <h2>{rest_name}</h2>
  <p>{rest_addr}</p>
  <p>Phone: {rest_phone}</p>
  {rest_gst}
</div>
<div class="divider"></div>
<div class="info">
  <div><b>Bill No:</b> {bill.bill_number}</div>
  <div><b>Order:</b> #{bill.order_id} ({order.order_type.upper() if order else 'POS'})</div>
  <div><b>Date:</b> {format_local_datetime(bill.created_at, '%d-%b-%Y %I:%M %p') if bill.created_at else ''}</div>
  <div><b>Customer:</b> {bill.customer_name or 'Walk-in'}</div>
</div>
<div class="divider"></div>
<table>
  <thead>
    <tr>
      <th style="width:45%">Item</th>
      <th style="text-align:center;width:15%">Qty</th>
      <th style="text-align:right;width:20%">Price</th>
      <th style="text-align:right;width:20%">Total</th>
    </tr>
  </thead>
  <tbody>
    {items_rows}
  </tbody>
</table>
<div class="divider"></div>
<div class="totals">
  <div class="totals-row"><span>Subtotal:</span><span>₹{bill.subtotal:.2f}</span></div>
  {f'<div class="totals-row"><span>Parcel charge:</span><span>₹{bill.parcel_charge:.2f}</span></div>' if getattr(bill, "parcel_charge", 0) and bill.parcel_charge > 0 else ''}
  <div class="totals-row"><span>GST / Tax ({bill.tax_percent}%):</span><span>₹{bill.tax:.2f}</span></div>
  {f'<div class="totals-row"><span>Discount:</span><span>-₹{bill.discount:.2f}</span></div>' if bill.discount > 0 else ''}
  {f'<div class="totals-row"><span>Round Off:</span><span>{"-" if bill.round_off < 0 else "+"}₹{abs(bill.round_off):.2f}</span></div>' if bill.round_off != 0 else ''}
  <div class="totals-row grand-total"><span>GRAND TOTAL:</span><span>₹{bill.total:.2f}</span></div>
  <div class="totals-row" style="margin-top:4px;"><span>Payment:</span><span>{bill.payment_method.upper()} ({bill.payment_status.upper()})</span></div>
</div>
<div class="divider"></div>
<div class="footer">
  <p>{rest_footer}</p>
  <p>*** Powered by UH Billing System ***</p>
</div>
</body></html>"""
    return HTMLResponse(content=html)


@router.delete("/api/{bill_id}")
def api_delete_bill(bill_id: int, db: Session = Depends(get_db),
                    user: dict = Depends(require_login)):
    ok = billing_service.delete_bill(db, bill_id)
    if not ok:
        raise HTTPException(404, "Bill not found")
    return {"success": True, "message": "Bill deleted"}
