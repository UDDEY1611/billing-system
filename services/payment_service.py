from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.bill import Bill
from models.payment import Payment
from models.order import Order
from utils.calculations import as_decimal, round_money


def list_payments(db: Session, order_id=None, method=None, limit: int = 100, tenant_id: str = "default"):
    q = db.query(Payment).filter(Payment.tenant_id == tenant_id)
    if order_id:
        q = q.filter(Payment.order_id == order_id)
    if method:
        q = q.filter(Payment.method == method)
    return q.order_by(Payment.id.desc()).limit(limit).all()


def list_for_order(db: Session, order_id: int, tenant_id: str = "default"):
    return db.query(Payment).filter(Payment.order_id == order_id, Payment.tenant_id == tenant_id).all()


def get_payment(db: Session, payment_id: int, tenant_id: str = "default"):
    return db.query(Payment).filter(Payment.id == payment_id, Payment.tenant_id == tenant_id).first()


def total_paid_for_order(db: Session, order_id: int, tenant_id: str = "default"):
    val = (
        db.query(func.coalesce(func.sum(Payment.amount), 0.0))
        .filter(
            Payment.order_id == order_id,
            Payment.tenant_id == tenant_id,
            Payment.status == "success",
        )
        .scalar()
    )
    return round_money(val or 0.0)


def balance_due(db: Session, order_id: int, tenant_id: str = "default"):
    order = db.query(Order).filter(Order.id == order_id, Order.tenant_id == tenant_id).first()
    if not order:
        return Decimal("0.00")
    return round_money(order.total_amount - total_paid_for_order(db, order_id, tenant_id=tenant_id))


def create_payment(
    db: Session,
    order_id: int,
    method: str,
    amount,
    reference=None,
    notes=None,
    processed_by=None,
    tenant_id: str | None = None,
    commit: bool = True,
):
    method = (method or "cash").strip().lower()
    if method not in ("cash", "upi", "card"):
        raise ValueError("Invalid payment method")
    amount = round_money(amount)
    if amount <= 0:
        raise ValueError("Amount must be greater than 0")

    q = db.query(Order).filter(Order.id == order_id)
    if tenant_id is not None:
        q = q.filter(Order.tenant_id == tenant_id)
    order = q.with_for_update().first()
    if not order:
        raise ValueError("Order not found")

    eff_tenant = order.tenant_id or tenant_id or "default"
    already = total_paid_for_order(db, order_id, tenant_id=eff_tenant)
    balance = round_money(order.total_amount - already)
    if order.total_amount > 0 and balance <= 0:
        raise ValueError("Order is already fully paid")
    if amount > balance:
        raise ValueError("Payment cannot exceed the remaining balance")

    p = Payment(
        tenant_id=eff_tenant,
        order_id=order_id,
        method=method,
        amount=round_money(amount),
        reference=reference,
        notes=notes,
        processed_by=processed_by,
        status="success",
    )
    db.add(p)
    if (already + amount) >= order.total_amount:
        order.is_paid = True
        if order.order_type == "dine-in" and order.handed_over_by is not None:
            order.status = "completed"
        if order.table:
            order.table.status = "free"
    if order.bill_id:
        bill = db.query(Bill).filter(Bill.id == order.bill_id, Bill.tenant_id == eff_tenant).first()
        if bill:
            bill.payment_status = (
                "paid" if already + amount >= order.total_amount
                else ("partial" if already + amount > 0 else "unpaid")
            )
    if commit:
        db.commit()
        db.refresh(p)
    else:
        db.flush()
    return p


def refund_payment(
    db: Session,
    payment_id: int,
    amount=None,
    reason=None,
    processed_by=None,
    tenant_id: str = "default",
):
    original = get_payment(db, payment_id, tenant_id=tenant_id)
    if not original:
        raise ValueError("Payment not found")
    if original.status == "refunded":
        raise ValueError("Payment already refunded")

    refund_amount = round_money(amount if amount is not None else original.amount)
    refunded_so_far = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(
            Payment.order_id == original.order_id,
            Payment.tenant_id == tenant_id,
            Payment.status == "success",
            Payment.reference == f"REFUND of #{original.id}",
        )
        .scalar()
    )
    already_refunded = abs(as_decimal(refunded_so_far or 0))
    if refund_amount <= 0 or already_refunded + refund_amount > original.amount:
        raise ValueError("Refund cannot exceed original amount")

    refund = Payment(
        tenant_id=tenant_id,
        order_id=original.order_id,
        method=original.method,
        amount=-refund_amount,
        reference=f"REFUND of #{original.id}",
        notes=reason,
        processed_by=processed_by,
        status="success",
    )
    db.add(refund)

    order = db.query(Order).filter(Order.id == original.order_id, Order.tenant_id == tenant_id).first()
    if order:
        db.flush()
        paid = total_paid_for_order(db, order.id, tenant_id=tenant_id)
        order.is_paid = paid >= order.total_amount
        if order.bill_id:
            bill = db.query(Bill).filter(Bill.id == order.bill_id, Bill.tenant_id == tenant_id).first()
            if bill:
                bill.payment_status = "paid" if order.is_paid else ("partial" if paid > 0 else "unpaid")
    db.commit()
    db.refresh(refund)
    return refund


def order_payment_summary(db: Session, order_id: int, tenant_id: str = "default") -> dict:
    order = db.query(Order).filter(Order.id == order_id, Order.tenant_id == tenant_id).first()
    if not order:
        raise ValueError("Order not found")
    payments = list_for_order(db, order_id, tenant_id=tenant_id)
    paid = sum((as_decimal(p.amount) for p in payments if p.status == "success"), Decimal("0.00"))
    return {
        "order_id": order_id,
        "order_total": round_money(order.total_amount),
        "total_paid": round_money(paid),
        "balance_due": round_money(order.total_amount - paid),
        "is_paid": order.is_paid,
        "payments": payments,
    }


def payments_by_method(db: Session, tenant_id: str = "default"):
    rows = (
        db.query(
            Payment.method,
            func.coalesce(func.sum(Payment.amount), 0.0).label("total"),
            func.count(Payment.id).label("count"),
        )
        .filter(Payment.tenant_id == tenant_id, Payment.status == "success")
        .group_by(Payment.method)
        .all()
    )
    return [{"method": m, "total": round_money(t), "count": int(c)} for m, t, c in rows]


def delete_payment(
    db: Session,
    payment_id: int,
    tenant_id: str = "default",
    reason: str | None = None,
) -> bool:
    p = get_payment(db, payment_id, tenant_id=tenant_id)
    if not p:
        return False
    if p.status != "success":
        raise ValueError("Only successful payments can be voided")
    if p.amount < 0:
        raise ValueError("Refund records cannot be deleted or voided")
    refund_total = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(
            Payment.order_id == p.order_id,
            Payment.tenant_id == tenant_id,
            Payment.status == "success",
            Payment.reference == f"REFUND of #{p.id}",
        )
        .scalar()
    )
    if refund_total:
        raise ValueError("Payments with refunds cannot be voided")
    order_id = p.order_id
    p.status = "voided"
    if reason:
        p.notes = f"{p.notes}\nVoided: {reason}".strip()
    db.flush()
    order = db.query(Order).filter(Order.id == order_id, Order.tenant_id == tenant_id).first()
    if order:
        paid = total_paid_for_order(db, order.id, tenant_id=tenant_id)
        order.is_paid = order.total_amount > 0 and paid >= order.total_amount
        if order.bill_id:
            bill = db.query(Bill).filter(Bill.id == order.bill_id, Bill.tenant_id == tenant_id).first()
            if bill:
                bill.payment_status = "paid" if order.is_paid else ("partial" if paid > 0 else "unpaid")
    db.commit()
    return True
