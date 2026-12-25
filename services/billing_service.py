from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from models.bill import Bill
from models.order import Order
from models.order_item import OrderItem
from models.payment import Payment
from models.restaurant import Restaurant
from utils.bill_number import generate_bill_number
from utils.calculations import calculate_tax, round_money

VALID_PAYMENT_METHODS = {"cash", "upi", "card"}


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def list_bills(db: Session, limit: int = 200, tenant_id: str = "default") -> List[Bill]:
    return (
        db.query(Bill)
        .filter(Bill.tenant_id == tenant_id)
        .order_by(Bill.id.desc())
        .limit(limit)
        .all()
    )


def get_bill(db: Session, bill_id: int, tenant_id: str = "default") -> Optional[Bill]:
    return db.query(Bill).filter(Bill.id == bill_id, Bill.tenant_id == tenant_id).first()


def get_bill_by_number(db: Session, bill_number: str, tenant_id: str = "default") -> Optional[Bill]:
    return db.query(Bill).filter(Bill.bill_number == bill_number, Bill.tenant_id == tenant_id).first()


def get_bill_by_order(db: Session, order_id: int, tenant_id: str = "default") -> Optional[Bill]:
    return db.query(Bill).filter(Bill.order_id == order_id, Bill.tenant_id == tenant_id).first()


def get_bill_by_idempotency_key(
    db: Session,
    idempotency_key: Optional[str],
    tenant_id: str = "default",
) -> Optional[Bill]:
    if not idempotency_key:
        return None
    return (
        db.query(Bill)
        .filter(Bill.idempotency_key == idempotency_key, Bill.tenant_id == tenant_id)
        .first()
    )


def create_bill(
    db: Session,
    order_id: int,
    discount: Decimal = Decimal("0.00"),
    payment_method: str = "cash",
    notes: Optional[str] = None,
    parcel_charge: Decimal = Decimal("0.00"),
    idempotency_key: Optional[str] = None,
    tenant_id: Optional[str] = None,
    commit: bool = True,
    amount_paid: Decimal = Decimal("0.00"),
) -> Bill:
    clean_method = (payment_method or "cash").strip().lower()
    if clean_method not in VALID_PAYMENT_METHODS:
        raise ValueError(f"Invalid payment_method '{clean_method}'")

    q = db.query(Order).filter(Order.id == order_id)
    if tenant_id is not None:
        q = q.filter(Order.tenant_id == tenant_id)
    order = q.first()
    if not order:
        raise ValueError("Order not found")

    eff_tenant = order.tenant_id or tenant_id or "default"

    existing = get_bill_by_order(db, order_id, tenant_id=eff_tenant)
    if existing:
        raise ValueError(f"Order #{order_id} already has bill {existing.bill_number}")

    subtotal = round_money(order.subtotal or 0)
    if not subtotal:
        items = db.query(OrderItem).filter(OrderItem.order_id == order_id, OrderItem.tenant_id == eff_tenant).all()
        subtotal = round_money(sum((round_money(i.subtotal or 0) for i in items), Decimal("0.00")))

    restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == eff_tenant).first()
    tax_percent = restaurant.tax_percent if restaurant and restaurant.tax_percent is not None else Decimal("5")
    tax = calculate_tax(subtotal, tax_percent)

    discount = round_money(discount or 0.0)
    parcel_charge = round_money(parcel_charge or 0.0)
    if discount < 0 or parcel_charge < 0:
        raise ValueError("Discount and parcel charge cannot be negative")

    gross_total = round_money(subtotal + tax + parcel_charge)
    if discount > gross_total:
        raise ValueError("Discount cannot exceed total bill amount")

    rounded_total = max(Decimal("0.00"), round_money(gross_total - discount))
    round_off = Decimal("0.00")
    amount_paid = round_money(amount_paid)
    if amount_paid > rounded_total:
        raise ValueError("Amount paid cannot exceed total bill amount")
    payment_status = "paid" if amount_paid >= rounded_total else ("partial" if amount_paid > 0 else "unpaid")

    bill_number = generate_bill_number(db, tenant_id=eff_tenant)
    now = _utcnow_naive()

    bill = Bill(
        tenant_id=eff_tenant,
        bill_number=bill_number,
        order_id=order.id,
        subtotal=round_money(subtotal),
        tax_percent=tax_percent,
        tax=tax,
        discount=round_money(discount),
        service_charge=round_money(parcel_charge),
        round_off=round_off,
        total=rounded_total,
        payment_method=clean_method,
        payment_status=payment_status,
        customer_name=order.customer.name if order.customer else None,
        customer_phone=order.customer.phone if order.customer else None,
        notes=notes,
        is_printed=0,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(bill)
    db.flush()

    order.is_paid = payment_status == "paid"
    order.tax_amount = tax
    order.discount = round_money(discount)
    order.service_charge = round_money(parcel_charge)
    order.total_amount = rounded_total
    order.bill_id = bill.id
    order.billed_at = now
    order.handover_status = "billed"
    if order.is_paid:
        if order.order_type == "dine-in" and order.handed_over_by is not None:
            order.status = "completed"
        if order.table:
            order.table.status = "free"

    if commit:
        db.commit()
        db.refresh(bill)
        db.refresh(order)
    else:
        db.flush()

    return bill


def mark_printed(db: Session, bill_id: int, tenant_id: str = "default") -> Optional[Bill]:
    bill = get_bill(db, bill_id, tenant_id=tenant_id)
    if bill:
        bill.is_printed = 1
        db.commit()
        db.refresh(bill)
    return bill


def cancel_bill(
    db: Session,
    bill_id: int,
    tenant_id: str = "default",
    reason: Optional[str] = None,
    cancelled_by: Optional[int] = None,
) -> Optional[Bill]:
    bill = get_bill(db, bill_id, tenant_id=tenant_id)
    if not bill:
        return None
    if bill.status == "cancelled":
        raise ValueError("Bill is already cancelled")
    paid_total = db.query(func.coalesce(func.sum(Payment.amount), 0)).filter(
        Payment.order_id == bill.order_id,
        Payment.tenant_id == tenant_id,
        Payment.status == "success",
    ).scalar()
    if Decimal(str(paid_total or 0)) > 0:
        raise ValueError("Refund the remaining payment amount before cancelling this bill")
    order = db.query(Order).filter(Order.id == bill.order_id, Order.tenant_id == tenant_id).first()
    if order:
        order.is_paid = False
        order.status = "cancelled"
    bill.status = "cancelled"
    bill.cancelled_at = _utcnow_naive()
    bill.cancel_reason = (reason or "").strip() or None
    bill.cancelled_by = cancelled_by
    db.commit()
    db.refresh(bill)
    return bill


def delete_bill(db: Session, bill_id: int, tenant_id: str = "default") -> bool:
    return bool(cancel_bill(db, bill_id, tenant_id=tenant_id, reason="Cancelled via delete endpoint"))
