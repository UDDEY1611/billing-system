
import sys
from pathlib import Path as _Path
# Make the project root importable when this script is run directly
_ROOT = _Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

"""
Seed script — loads the full UH Billing System menu.
Run locally:      python scripts/seed_menu.py
Auto-run on app:  main.py calls this if menu is empty
"""
from sqlalchemy.orm import Session

from models.category import Category
from models.menu_item import MenuItem


# ---------------------------------------------------------------------------
# Menu data from the printed menu image
# ---------------------------------------------------------------------------
CATEGORIES = [
    ("Pizza",                "Hand-tossed pizzas with fresh toppings"),
    ("Sandwich",             "Grilled sandwiches"),
    ("Shawarma",             "Middle-eastern wraps"),
    ("Fried Chicken",        "Crispy fried chicken pieces & snacks"),
    ("Fried Chicken Combos", "Value combos with sides and drinks"),
    ("Burger",               "Juicy burgers"),
    ("Wraps",                "Soft tortilla wraps"),
    ("Fries & Snacks",       "Crispy sides and snacks"),
    ("Special Add-On",       "Extra specials"),
    ("Mocktails",            "Refreshing mocktails"),
    ("Extra Add-Ons",        "Customise your order"),
    ("Drinks & Water",       "Cool drinks and water"),
]


# (name, price, category_name)
ITEMS = [
    # ---------------- Pizza ----------------
    ("Veg Pizza (Medium)", 149, "Pizza"),
    ("Veg Pizza (Large)", 249, "Pizza"),
    ("Corn Pizza (Medium)", 179, "Pizza"),
    ("Corn Pizza (Large)", 279, "Pizza"),
    ("Mushroom Pizza (Medium)", 199, "Pizza"),
    ("Mushroom Pizza (Large)", 299, "Pizza"),
    ("Paneer Pizza (Medium)", 199, "Pizza"),
    ("Paneer Pizza (Large)", 299, "Pizza"),
    ("Tandoori Pizza (Medium)", 199, "Pizza"),
    ("Tandoori Pizza (Large)", 299, "Pizza"),
    ("Fried Chicken Pizza (Medium)", 199, "Pizza"),
    ("Fried Chicken Pizza (Large)", 299, "Pizza"),
    ("Kaju Chicken Pizza (Medium)", 319, "Pizza"),
    ("Kaju Chicken Pizza (Large)", 429, "Pizza"),

    # ---------------- Sandwich ----------------
    ("Chicken Sandwich", 139, "Sandwich"),
    ("Chicken Cheese Sandwich", 179, "Sandwich"),
    ("Veg Sandwich", 119, "Sandwich"),
    ("Veg Cheese Sandwich", 139, "Sandwich"),
    ("Paneer Sandwich", 139, "Sandwich"),
    ("Paneer Cheese Sandwich", 179, "Sandwich"),
    ("Mushroom Sandwich", 149, "Sandwich"),
    ("Mushroom Cheese Sandwich", 179, "Sandwich"),

    # ---------------- Shawarma ----------------
    ("Shawarma", 99, "Shawarma"),
    ("Spl Shawarma", 119, "Shawarma"),

    # ---------------- Fried Chicken ----------------
    ("Crispy Pieces (3 pcs)", 259, "Fried Chicken"),
    ("Crispy Pieces (5 pcs)", 419, "Fried Chicken"),
    ("Crispy Pieces (10 pcs)", 799, "Fried Chicken"),
    ("Hot Wings (8 pcs)", 155, "Fried Chicken"),
    ("Chicken Lollipops (5 pcs)", 155, "Fried Chicken"),
    ("Boneless Strips (6 pcs)", 259, "Fried Chicken"),
    ("Chicken Popcorn", 169, "Fried Chicken"),

    # ---------------- Fried Chicken Combos ----------------
    ("Signature Pieces", 199, "Fried Chicken Combos"),
    ("Friendly Combo 1", 259, "Fried Chicken Combos"),
    ("Pocket Friendly", 329, "Fried Chicken Combos"),
    ("Pocket Friendly (Larger)", 359, "Fried Chicken Combos"),
    ("Valuable Money", 329, "Fried Chicken Combos"),
    ("All in One", 499, "Fried Chicken Combos"),
    ("All In One (with drink)", 599, "Fried Chicken Combos"),
    ("12 PCS Pack", 579, "Fried Chicken Combos"),
    ("Snackcity SPL-1", 829, "Fried Chicken Combos"),
    ("Wednesday Offer", 569, "Fried Chicken Combos"),
    ("Snackcity SPL-2", 1199, "Fried Chicken Combos"),

    # ---------------- Burger ----------------
    ("Veg Burger", 89, "Burger"),
    ("Chicken Burger", 99, "Burger"),
    ("Chicken Cheese Burger", 129, "Burger"),
    ("Double Slice Burger", 189, "Burger"),
    ("Royal Burger", 279, "Burger"),

    # ---------------- Wraps ----------------
    ("Chicken Wrap", 119, "Wraps"),
    ("Paneer Wrap", 119, "Wraps"),
    ("Mushroom Wrap", 119, "Wraps"),
    ("Ghost Wrap", 119, "Wraps"),
    ("Tandoori Wrap", 119, "Wraps"),

    # ---------------- Fries & Snacks ----------------
    ("Salt Fries", 99, "Fries & Snacks"),
    ("Classic Fries", 99, "Fries & Snacks"),
    ("Masala Fries", 99, "Fries & Snacks"),
    ("Paneer Popcorn", 199, "Fries & Snacks"),
    ("Mushroom Popcorn", 199, "Fries & Snacks"),
    ("Lays Chicken", 110, "Fries & Snacks"),
    ("Snack Bun", 149, "Fries & Snacks"),

    # ---------------- Special Add-On ----------------
    ("Chicken or Paneer Bowl", 199, "Special Add-On"),

    # ---------------- Mocktails ----------------
    ("Mojito", 79, "Mocktails"),
    ("Lemonito", 79, "Mocktails"),
    ("Strawberry", 79, "Mocktails"),
    ("Watermelon", 79, "Mocktails"),
    ("Blue Curacao", 79, "Mocktails"),

    # ---------------- Extra Add-Ons ----------------
    ("Extra Cheese", 40, "Extra Add-Ons"),
    ("Extra Topping", 40, "Extra Add-Ons"),
    ("Packing Charge", 10, "Extra Add-Ons"),

    # ---------------- Drinks & Water ----------------
    ("Cool Drink", 22, "Drinks & Water"),
    ("Glass Drink", 15, "Drinks & Water"),
    ("Water Bottle", 20, "Drinks & Water"),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
NON_VEG_KEYWORDS = [
    "chicken", "tandoori", "kaju", "shawarma", "fried chicken",
    "wings", "lollipop", "boneless", "ghost", "lays",
    "signature", "friendly combo", "pocket friendly", "valuable",
    "all in one", "big 14", "spl", "wednesday offer",
]


def _is_veg(name: str) -> bool:
    n = name.lower()
    return not any(k in n for k in NON_VEG_KEYWORDS)


# ---------------------------------------------------------------------------
# Main seeder
# ---------------------------------------------------------------------------
def seed(db: Session, verbose: bool = True) -> dict:
    """Idempotent — safe to run multiple times. Skips existing entries."""
    cats_created = 0
    items_created = 0
    cat_map = {}

    # 1. Categories
    for name, desc in CATEGORIES:
        c = db.query(Category).filter(Category.name == name).first()
        if not c:
            c = Category(name=name, description=desc)
            db.add(c)
            db.flush()
            cats_created += 1
            if verbose:
                print(f"  + category: {name}")
        cat_map[name] = c.id

    # 2. Items
    for name, price, cat in ITEMS:
        m = db.query(MenuItem).filter(MenuItem.name == name).first()
        if not m:
            db.add(MenuItem(
                name=name,
                price=float(price),
                category_id=cat_map.get(cat),
                is_available=True,
                is_veg=_is_veg(name),
                description=None,
            ))
            items_created += 1
            if verbose:
                print(f"    - {name:35} Rs.{price}")

    db.commit()

    summary = {
        "categories_created": cats_created,
        "items_created": items_created,
        "categories_total": db.query(Category).count(),
        "items_total": db.query(MenuItem).count(),
    }

    if verbose:
        print()
        print(f"==> Seeding complete")
        print(f"    New categories: {cats_created}")
        print(f"    New items:      {items_created}")
        print(f"    Total categories: {summary['categories_total']}")
        print(f"    Total items:      {summary['items_total']}")

    return summary


def seed_if_empty(db: Session) -> dict | None:
    """Run seeding only if the menu is completely empty (fresh DB)."""
    if db.query(MenuItem).count() > 0:
        return None
    print("[seed] menu is empty — running seed_menu")
    return seed(db, verbose=False)


if __name__ == "__main__":
    from config.database import SessionLocal
    print("Seeding UH Billing System menu ...")
    db = SessionLocal()
    try:
        seed(db, verbose=True)
    finally:
        db.close()
