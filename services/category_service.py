from sqlalchemy.orm import Session
from models.category import Category


def list_categories(db: Session):
    return db.query(Category).order_by(Category.name).all()


def get_category(db: Session, cat_id: int):
    return db.query(Category).filter(Category.id == cat_id).first()


def create_category(db: Session, name: str, description: str = ""):
    cat = Category(name=name, description=description)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def update_category(db: Session, cat_id: int, data: dict):
    cat = get_category(db, cat_id)
    if not cat:
        return None
    for k, v in data.items():
        setattr(cat, k, v)
    db.commit()
    db.refresh(cat)
    return cat


def delete_category(db: Session, cat_id: int):
    cat = get_category(db, cat_id)
    if cat:
        db.delete(cat)
        db.commit()
    return cat
