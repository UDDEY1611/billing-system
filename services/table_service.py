from sqlalchemy.orm import Session
from models.table import DiningTable

VALID_TABLE_STATUSES = {"free", "available", "occupied", "reserved", "cleaning", "out_of_service"}


def list_tables(db: Session, tenant_id: str = "default"):
    return db.query(DiningTable).filter(DiningTable.tenant_id == tenant_id).order_by(DiningTable.id).all()


def list_available(db: Session, tenant_id: str = "default"):
    return (
        db.query(DiningTable)
        .filter(DiningTable.tenant_id == tenant_id, DiningTable.status.in_(("available", "free")))
        .all()
    )


def create_table(db: Session, data: dict, tenant_id: str = "default"):
    clean_data = {k: v for k, v in data.items() if k != "tenant_id"}
    new_table = DiningTable(tenant_id=tenant_id, **clean_data)
    db.add(new_table)
    db.commit()
    db.refresh(new_table)
    return new_table


def update_table(db: Session, table_id: int, data: dict, tenant_id: str = "default"):
    table = db.query(DiningTable).filter(DiningTable.id == table_id, DiningTable.tenant_id == tenant_id).first()
    if not table:
        return None
    for key, value in data.items():
        if key != "tenant_id":
            setattr(table, key, value)
    db.commit()
    db.refresh(table)
    return table


def set_status(db: Session, table_id: int, status: str, tenant_id: str = "default"):
    clean_status = (status or "").strip().lower()
    if clean_status not in VALID_TABLE_STATUSES:
        raise ValueError(f"Invalid table status '{clean_status}'")
    table = db.query(DiningTable).filter(DiningTable.id == table_id, DiningTable.tenant_id == tenant_id).first()
    if not table:
        return None
    table.status = clean_status
    db.commit()
    db.refresh(table)
    return table


def delete_table(db: Session, table_id: int, tenant_id: str = "default"):
    table = db.query(DiningTable).filter(DiningTable.id == table_id, DiningTable.tenant_id == tenant_id).first()
    if table:
        db.delete(table)
        db.commit()
    return table
