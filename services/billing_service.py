import json
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session
from models.bill import Bill
from models.order import Order, OrderItem
from models.restaurant import Restaurant
from utils.bill_number import generate_bill_number
from utils.calculations import calculate_tax, calculate_total
from utils.timezone import format_local_datetime


def list_bills(db: Session, limit: int = 200):
    return db.query(Bill).order_by(Bill.id.desc()).limit(limit).all()


def get_bill(db: Session, bill_id: int):
    return db.query(Bill).filter(Bill.id == bill_id).first()


def get_bill_by_order(db: Session, order_id: int):
    return db.query(Bill).filter(Bill.order_id == order_id).first()


def create_bill(db: Session, order_id: int, discount: float = 0.0,
                payment_method: str = "cash", notes=None,
                parcel_charge: float = 0.0,
                commit: bool = True):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise ValueError("Order not found")

    existing = get_bill_by_order(db, order_id)
    if existing:
        raise ValueError(f"Order #{order_id} already has bill {existing.bill_number}")

    subtotal = order.subtotal or 0.0
    if not subtotal:
        items = db.query(OrderItem).filter(OrderItem.order_id == order_id).all()
        subtotal = round(sum(i.subtotal for i in items), 2)

    restaurant = db.query(Restaurant).first()
    tax_percent = restaurant.tax_percent if restaurant else 5.0
    tax = calculate_tax(subtotal, tax_percent)

    discount = round(float(discount or 0.0), 2)
    if discount < 0:
        raise ValueError("Discount cannot be negative")
    if discount >= subtotal + tax:
        raise ValueError("Discount must be less than the bill subtotal and tax")
    parcel_charge = round(float(parcel_charge or 0.0), 2)
    if parcel_charge < 0:
        raise ValueError("Parcel charge cannot be negative")
    raw_total = calculate_total(subtotal, tax, discount) + parcel_charge
    rounded_total = int(
        Decimal(str(raw_total)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    if rounded_total <= 0:
        raise ValueError("Bill total must be greater than zero")
    round_off = round(rounded_total - raw_total, 2)

    bill = Bill(
        bill_number=generate_bill_number(),
        order_id=order.id,
        subtotal=round(subtotal, 2),
        tax_percent=tax_percent,
        tax=round(tax, 2),
        discount=round(discount, 2),
        service_charge=0.0,
        parcel_charge=parcel_charge,
        round_off=round_off,
        total=float(rounded_total),
        payment_method=payment_method,
        payment_status="pending",
        customer_name=order.customer.name if order.customer else None,
        customer_phone=order.customer.phone if order.customer else None,
        notes=notes,
    )
    order.subtotal = round(subtotal, 2)
    order.tax_amount = round(tax, 2)
    order.discount = discount
    order.total_amount = float(rounded_total)
    order.is_paid = False
    db.add(bill)
    db.flush()

    bill_payload = {
        "bill_id": bill.id,
        "bill_number": bill.bill_number,
        "subtotal": float(bill.subtotal),
        "tax": float(bill.tax),
        "discount": float(bill.discount),
        "total": float(bill.total),
        "payment_method": bill.payment_method,
        "customer_name": bill.customer_name,
        "customer_phone": bill.customer_phone,
        "created_at": format_local_datetime(bill.created_at, "%Y-%m-%dT%H:%M:%S%z") if bill.created_at else format_local_datetime(datetime.utcnow(), "%Y-%m-%dT%H:%M:%S%z"),
    }
    order.bill_id = bill.id
    order.billed_at = bill.created_at or datetime.utcnow()
    order.bill_details = json.dumps(bill_payload, default=str)

    if commit:
        db.commit()
        db.refresh(bill)
    else:
        db.flush()
    return bill


def mark_printed(db: Session, bill_id: int):
    bill = get_bill(db, bill_id)
    if bill:
        bill.is_printed = 1
        order = db.query(Order).filter(Order.id == bill.order_id).first()
        if order:
            order.bill_id = bill.id
            order.billed_at = order.billed_at or bill.created_at or datetime.utcnow()
            order.bill_details = json.dumps({
                "bill_id": bill.id,
                "bill_number": bill.bill_number,
                "subtotal": float(bill.subtotal),
                "tax": float(bill.tax),
                "discount": float(bill.discount),
                "total": float(bill.total),
                "payment_method": bill.payment_method,
                "customer_name": bill.customer_name,
                "customer_phone": bill.customer_phone,
                "created_at": format_local_datetime(bill.created_at or datetime.utcnow(), "%Y-%m-%dT%H:%M:%S%z"),
                "printed_at": format_local_datetime(datetime.utcnow(), "%Y-%m-%dT%H:%M:%S%z"),
            }, default=str)
        db.commit()
        db.refresh(bill)
    return bill


def delete_bill(db, bill_id):
    bill = get_bill(db, bill_id)
    if not bill:
        return False
    order = db.query(Order).filter(Order.id == bill.order_id).first()
    if order:
        order.bill_id = None
        order.billed_at = None
        order.bill_details = None
    db.delete(bill)
    db.commit()
    return True
