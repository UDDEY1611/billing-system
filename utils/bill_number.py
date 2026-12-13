from sqlalchemy.orm import Session
from models.bill import Bill


def generate_bill_number(db: Session, prefix: str = "BILL", tenant_id: str = "default") -> str:
    """Generate sequential, unique bill identifier per restaurant tenant (e.g. BILL-0015)."""
    q = db.query(Bill).filter(Bill.tenant_id == tenant_id, Bill.bill_number.notlike("DRAFT-%"))
    next_num = q.count() + 1
    while db.query(Bill.id).filter(
        Bill.tenant_id == tenant_id,
        Bill.bill_number == f"{prefix}-{next_num:04d}",
    ).first():
        next_num += 1
    return f"{prefix}-{next_num:04d}"
