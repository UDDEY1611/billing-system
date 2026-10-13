from sqlalchemy.orm import Session
from models.customer import Customer


def list_customers(db: Session):
    return db.query(Customer).order_by(Customer.name).all()


def get_customer(db: Session, customer_id: int):
    return db.query(Customer).filter(Customer.id == customer_id).first()


def get_by_phone(db: Session, phone: str):
    return db.query(Customer).filter(Customer.phone == phone).first()


def create_customer(db: Session, data: dict):
    c = Customer(**data)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def update_customer(db: Session, customer_id: int, data: dict):
    c = get_customer(db, customer_id)
    if not c:
        return None
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return c


def delete_customer(db: Session, customer_id: int):
    c = get_customer(db, customer_id)
    if c:
        db.delete(c)
        db.commit()
    return c
