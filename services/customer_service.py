from sqlalchemy.orm import Session
from models.customer import Customer


def list_customers(db: Session, tenant_id: str = "default"):
    return db.query(Customer).filter(Customer.tenant_id == tenant_id).order_by(Customer.name).all()


def get_customer(db: Session, customer_id: int, tenant_id: str = "default"):
    return db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == tenant_id).first()


def get_by_phone(db: Session, phone: str, tenant_id: str = "default"):
    return db.query(Customer).filter(Customer.phone == phone, Customer.tenant_id == tenant_id).first()


def create_customer(db: Session, data: dict, tenant_id: str = "default"):
    clean_data = {k: v for k, v in data.items() if k != "tenant_id"}
    c = Customer(tenant_id=tenant_id, **clean_data)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def update_customer(db: Session, customer_id: int, data: dict, tenant_id: str = "default"):
    c = get_customer(db, customer_id, tenant_id=tenant_id)
    if not c:
        return None
    for k, v in data.items():
        if k != "tenant_id":
            setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return c


def delete_customer(db: Session, customer_id: int, tenant_id: str = "default"):
    c = get_customer(db, customer_id, tenant_id=tenant_id)
    if c:
        db.delete(c)
        db.commit()
    return c
