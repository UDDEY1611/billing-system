from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.bill import Bill
from models.payment import Payment
from models.order import Order
from models.table import DiningTable


def list_payments(db: Session, order_id=None, method=None, limit: int = 100):
    q = db.query(Payment)
    if order_id:
        q = q.filter(Payment.order_id == order_id)
    if method:
        q = q.filter(Payment.method == method)
    return q.order_by(Payment.id.desc()).limit(limit).all()


def list_for_order(db: Session, order_id: int):
    return db.query(Payment).filter(Payment.order_id == order_id).all()


def get_payment(db: Session, payment_id: int):
    return db.query(Payment).filter(Payment.id == payment_id).first()


def total_paid_for_order(db: Session, order_id: int) -> float:
    val = (db.query(func.coalesce(func.sum(Payment.amount), 0.0))
           .filter(Payment.order_id == order_id, Payment.status == "success")
           .scalar())
    return round(val or 0.0, 2)


def balance_due(db: Session, order_id: int) -> float:
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        return 0.0
    return round(order.total_amount - total_paid_for_order(db, order_id), 2)


def create_payment(db: Session, order_id: int, method: str, amount: float,
                   reference=None, notes=None, processed_by=None,
                   commit: bool = True):
    method = (method or "cash").lower()
    if amount <= 0:
        raise ValueError("Amount must be greater than 0")

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise ValueError("Order not found")

    # Prefer the bill total if it exists — the order's total_amount can be stale
    bill = db.query(Bill).filter(Bill.order_id == order_id).first()
    authoritative_total = float(bill.total) if (bill and bill.total is not None) else float(order.total_amount or 0.0)

    # Keep the order's total in sync so subsequent reads agree
    if abs((order.total_amount or 0.0) - authoritative_total) > 0.01:
        order.total_amount = authoritative_total

    already = total_paid_for_order(db, order_id)
    balance = round(authoritative_total - already, 2)

    # If the caller passed a slightly different amount (rounding), clamp to the balance
    if amount > balance + 0.01:
        # Silently clamp instead of raising if the difference is small (rounding)
        if amount - balance <= 1.0:
            amount = max(balance, 0.01)
        else:
            raise ValueError(f"Payment exceeds balance due (Rs.{balance})")

    p = Payment(
        order_id=order_id, method=method, amount=round(amount, 2),
        reference=reference, notes=notes, processed_by=processed_by,
        status="success",
    )
    db.add(p)

    bill = db.query(Bill).filter(Bill.order_id == order_id).first()

    if abs(balance - amount) < 0.01:
        order.is_paid = True
        order.status = "completed"
        order.completed_at = datetime.utcnow()
        if bill:
            bill.payment_status = "paid"
        if order.table_id:
            table = db.query(DiningTable).filter(DiningTable.id == order.table_id).first()
            if table:
                table.status = "free"
    else:
        if bill:
            bill.payment_status = "partial"
        # even a partial payment deserves recognition on the dashboard
    if commit:
        db.commit()
        db.refresh(p)
    else:
        db.flush()
    return p


def refund_payment(db: Session, payment_id: int, amount=None, reason=None,
                   processed_by=None):
    original = get_payment(db, payment_id)
    if not original:
        raise ValueError("Payment not found")
    if original.status == "refunded":
        raise ValueError("Payment already refunded")

    refund_amount = amount if amount is not None else original.amount
    if refund_amount > original.amount:
        raise ValueError("Refund cannot exceed original amount")

    refund = Payment(
        order_id=original.order_id, method=original.method,
        amount=-round(refund_amount, 2),
        reference=f"REFUND of #{original.id}", notes=reason,
        processed_by=processed_by, status="refunded",
    )
    db.add(refund)
    original.status = "refunded"

    order = db.query(Order).filter(Order.id == original.order_id).first()
    if order:
        paid = total_paid_for_order(db, order.id)
        order.is_paid = abs(paid - order.total_amount) < 0.01
    db.commit()
    db.refresh(refund)
    return refund


def delete_payment_and_cancel_order(db: Session, payment_id: int):
    payment = get_payment(db, payment_id)
    if not payment:
        raise ValueError("Payment not found")
    
    order_id = payment.order_id
    db.delete(payment)
    
    order = db.query(Order).filter(Order.id == order_id).first()
    if order:
        order.status = "cancelled"
        
        # Free table if applicable
        if order.table_id:
            table = db.query(DiningTable).filter(DiningTable.id == order.table_id).first()
            if table:
                table.status = "free"
                
    bill = db.query(Bill).filter(Bill.order_id == order_id).first()
    if bill:
        bill.payment_status = "cancelled"
        
    db.commit()
    return True


def order_payment_summary(db: Session, order_id: int) -> dict:
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise ValueError("Order not found")
    payments = list_for_order(db, order_id)
    paid = sum(p.amount for p in payments if p.status == "success")
    return {
        "order_id": order_id,
        "order_total": round(order.total_amount, 2),
        "total_paid": round(paid, 2),
        "balance_due": round(order.total_amount - paid, 2),
        "is_paid": order.is_paid,
        "payments": payments,
    }


def payments_by_method(db: Session):
    rows = (db.query(Payment.method,
                     func.coalesce(func.sum(Payment.amount), 0.0).label("total"),
                     func.count(Payment.id).label("count"))
            .filter(Payment.status == "success")
            .group_by(Payment.method).all())
    return [{"method": m, "total": round(t, 2), "count": int(c)}
            for m, t, c in rows]
