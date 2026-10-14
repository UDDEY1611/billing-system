from sqlalchemy.orm import Session
from models.menu_item import MenuItem


def image_for_item(item: MenuItem) -> str:
    """Return a valid image path for a menu item.
    Priority: uploaded image -> keyword match -> default placeholder."""
    if getattr(item, "image_url", None):
        return item.image_url

    category = (item.category.name.lower() if item.category else "")
    name = (item.name or "").lower()

    # keyword-based defaults
    if "pizza" in category or "pizza" in name:
        return "/static/images/food/pizza.jpg"
    if "burger" in category or "burger" in name:
        return "/static/images/food/burger.jpg"
    if "sandwich" in category or "sandwich" in name:
        return "/static/images/food/sandwich.jpg"
    if "wrap" in category or "wrap" in name:
        return "/static/images/food/sandwich.jpg"
    if "shawarma" in category or "shawarma" in name:
        return "/static/images/food/sandwich.jpg"
    if "chicken" in category or "chicken" in name or "wings" in name or "lollipop" in name or "crispy" in name or "boneless" in name:
        return "/static/images/food/chicken.jpg"
    if "fries" in name or "snack" in category or "fries" in category:
        return "/static/images/food/fries.jpg"
    if "mocktail" in category or "mojito" in name or "drink" in category or "water" in category or "cool" in name:
        return "/static/images/food/shake.jpg"
    if "bowl" in name or "add-on" in category or "topping" in name or "cheese" in name:
        return "/static/images/food/dessert.jpg"

    # ultimate fallback
    return "/static/images/food/burger.jpg"


def list_items(db: Session, category_id=None, available_only=False):
    q = db.query(MenuItem)
    if category_id:
        q = q.filter(MenuItem.category_id == category_id)
    if available_only:
        q = q.filter(MenuItem.is_available == True)
    return q.order_by(MenuItem.name).all()


def get_item(db: Session, item_id: int):
    return db.query(MenuItem).filter(MenuItem.id == item_id).first()


def create_item(db: Session, data: dict):
    item = MenuItem(**data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, item_id: int, data: dict):
    item = get_item(db, item_id)
    if not item:
        return None
    for k, v in data.items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return item


def toggle_availability(db: Session, item_id: int):
    item = get_item(db, item_id)
    if not item:
        return None
    item.is_available = not item.is_available
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item_id: int):
    item = get_item(db, item_id)
    if not item:
        return None, False
    if item.order_items:
        item.is_available = False
        db.commit()
        return item, True
    for inventory_item in item.inventory_links:
        inventory_item.menu_item_id = None
    db.delete(item)
    db.commit()
    return item, False
