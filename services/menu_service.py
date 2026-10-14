from sqlalchemy.orm import Session
from models.menu_item import MenuItem


def image_for_item(item: MenuItem) -> str:
    """Return an image path for a menu item.
    Priority: uploaded -> keyword match -> generic SVG placeholder."""
    if getattr(item, "image_url", None):
        return item.image_url

    cat = (item.category.name.lower() if item.category else "")
    name = (item.name or "").lower()
    tag = f"{cat} {name}"

    def has(*words):
        return any(w in tag for w in words)

    if has("pizza"):
        return "/static/images/food/pizza.jpg"
    if has("burger"):
        return "/static/images/food/burger.jpg"
    if has("sandwich"):
        return "/static/images/food/sandwich.jpg"
    if has("wrap", "shawarma", "roll"):
        return "/static/images/food/sandwich.jpg"
    if has("fried chicken", "crispy", "wings", "lollipop", "boneless", "chicken popcorn", "fried"):
        return "/static/images/food/chicken.jpg"
    if has("fries", "snack", "popcorn", "nugget"):
        return "/static/images/food/fries.jpg"
    if has("mocktail", "mojito", "lemonito", "drink", "water", "shake", "juice", "cola"):
        return "/static/images/food/shake.jpg"
    if has("bowl", "add-on", "cheese", "topping", "packing"):
        return "/static/images/food/dessert.jpg"

    # generic — no wrong image
    return "/static/images/placeholder.svg"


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
