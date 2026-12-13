from sqlalchemy.orm import Session
from models.category import Category


def list_categories(db: Session, tenant_id: str = "default"):
    return db.query(Category).filter(Category.tenant_id == tenant_id).order_by(Category.name).all()


def get_category(db: Session, cat_id: int, tenant_id: str = "default"):
    return db.query(Category).filter(Category.id == cat_id, Category.tenant_id == tenant_id).first()


def create_category(
    db: Session,
    name: str,
    description: str = "",
    image_url: str | None = None,
    tenant_id: str = "default",
):
    cat = Category(
        tenant_id=tenant_id,
        name=name,
        description=description,
        image_url=image_url,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def update_category(db: Session, cat_id: int, data: dict, tenant_id: str = "default"):
    cat = get_category(db, cat_id, tenant_id=tenant_id)
    if not cat:
        return None
    for k, v in data.items():
        if k != "tenant_id":
            setattr(cat, k, v)
    db.commit()
    db.refresh(cat)
    return cat


def delete_category(db: Session, cat_id: int, tenant_id: str = "default"):
    cat = get_category(db, cat_id, tenant_id=tenant_id)
    if cat:
        db.delete(cat)
        db.commit()
    return cat
