from sqlalchemy.orm import Session
from models.category import Category
from models.menu_item import MenuItem
from models.order_item import OrderItem
from models.inventory import InventoryItem


def list_items(db: Session, category_id=None, available_only=False, tenant_id: str = "default"):
    q = db.query(MenuItem).filter(MenuItem.tenant_id == tenant_id, MenuItem.is_deleted.is_(False))
    if category_id:
        q = q.filter(MenuItem.category_id == category_id)
    if available_only:
        q = q.filter(MenuItem.is_available == True)
    return q.order_by(MenuItem.name).all()


def get_item(db: Session, item_id: int, tenant_id: str = "default"):
    return db.query(MenuItem).filter(MenuItem.id == item_id, MenuItem.tenant_id == tenant_id,
        MenuItem.is_deleted.is_(False)).first()


def _verify_category_ownership(db: Session, category_id, tenant_id: str) -> None:
    if category_id is None:
        return
    cat = db.query(Category.id).filter(Category.id == category_id, Category.tenant_id == tenant_id).first()
    if not cat:
        raise ValueError("Category not found for this restaurant")


def create_item(db: Session, data: dict, tenant_id: str = "default"):
    clean_data = {k: v for k, v in data.items() if k != "tenant_id"}
    _verify_category_ownership(db, clean_data.get("category_id"), tenant_id)
    item = MenuItem(tenant_id=tenant_id, **clean_data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, item_id: int, data: dict, tenant_id: str = "default"):
    item = get_item(db, item_id, tenant_id=tenant_id)
    if not item:
        return None
    if "category_id" in data:
        _verify_category_ownership(db, data.get("category_id"), tenant_id)
    for k, v in data.items():
        if k != "tenant_id":
            setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return item


def toggle_availability(db: Session, item_id: int, tenant_id: str = "default"):
    item = get_item(db, item_id, tenant_id=tenant_id)
    if not item:
        return None
    item.is_available = not item.is_available
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item_id: int, tenant_id: str = "default"):
    """
    Safely delete or archive a menu item within the tenant.
    - If ordered previously, archives item (is_available=False) to preserve historical sales.
    - If never ordered, unlinks inventory and removes from database.
    Returns (item, archived: bool).
    """
    item = get_item(db, item_id, tenant_id=tenant_id)
    if not item:
        return None, False

    has_orders = (
        db.query(OrderItem)
        .filter(OrderItem.menu_item_id == item_id, OrderItem.tenant_id == tenant_id)
        .first()
        is not None
    )
    if has_orders:
        item.is_available = False
        item.is_deleted = True
        db.commit()
        db.refresh(item)
        return item, True

    linked_inv = (
        db.query(InventoryItem)
        .filter(InventoryItem.menu_item_id == item_id, InventoryItem.tenant_id == tenant_id)
        .all()
    )
    for inv in linked_inv:
        inv.menu_item_id = None

    db.delete(item)
    db.commit()
    return item, False
