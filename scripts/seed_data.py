"""
seed_data.py — seeds the UH Billing System database with rich, realistic data.
"""

from datetime import datetime, timedelta
import os
import sys
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.database import SessionLocal, init_db
from models.user import User
from models.restaurant import Restaurant
from models.category import Category
from models.menu_item import MenuItem
from models.table import DiningTable
from models.customer import Customer
from models.inventory import InventoryItem, StockMovement
from models.order import Order, OrderItem
from models.bill import Bill
from models.payment import Payment
from utils.security import get_password_hash


def seed():
    init_db()
    db = SessionLocal()

    print("Seeding UH Billing System database...")

    # 1. Admin & Cashier User
    admin = db.query(User).filter_by(username="admin").first()
    if not admin:
        admin = User(
            username="admin",
            hashed_password=get_password_hash("admin123"),
            full_name="Administrator",
            email="admin@uhbilling.com",
            phone="9876543210",
            role="admin",
            is_active=True,
        )
        db.add(admin)
        print("  Added admin user (admin / admin123)")

    cashier = db.query(User).filter_by(username="cashier").first()
    if not cashier:
        cashier = User(
            username="cashier",
            hashed_password=get_password_hash("cashier123"),
            full_name="Alex Cashier",
            email="cashier@uhbilling.com",
            phone="9876543211",
            role="cashier",
            is_active=True,
        )
        db.add(cashier)
        print("  Added cashier user (cashier / cashier123)")

    db.commit()

    # 2. Restaurant Profile
    rest = db.query(Restaurant).first()
    if not rest:
        rest = Restaurant(
            name="UH Billing System Bistro & Cafe",
            tagline="Fresh Bites • Good Vibes • Fast Service",
            address="Shop 12, Food Galleria, MG Road, Bangalore 560001",
            phone="+91 98450 12345",
            email="hello@uhbillingpos.com",
            gst_number="29ABCDE1234F1Z5",
            fssai_number="11223344556677",
            tax_percent=5.0,
            service_charge_percent=0.0,
            currency_symbol="₹",
            receipt_footer="Thank you for dining with us! Follow @uhbillingcafe",
            is_open=True,
        )
        db.add(rest)
        print("  Added Restaurant Profile")

    # 3. Categories
    categories_data = [
        {"name": "Burgers & Sliders", "description": "Gourmet juicy burgers with fresh brioche buns", "display_order": 1},
        {"name": "Artisan Pizzas", "description": "Crispy thin crust pizzas loaded with toppings", "display_order": 2},
        {"name": "Wraps & Sandwiches", "description": "Toasted paninis, grilled club sandwiches & rolls", "display_order": 3},
        {"name": "Crispy Fries & Starters", "description": "Golden peri-peri fries, tenders, and crunchy bites", "display_order": 4},
        {"name": "Beverages & Thick Shakes", "description": "Chilled coolers, artisanal coffee & creamy milkshakes", "display_order": 5},
        {"name": "Sweet Treats & Desserts", "description": "Sizzling brownies, loaded waffles & ice cream sundaes", "display_order": 6},
    ]

    cat_map = {}
    for c_data in categories_data:
        c = db.query(Category).filter_by(name=c_data["name"]).first()
        if not c:
            c = Category(**c_data)
            db.add(c)
            db.flush()
        cat_map[c_data["name"]] = c
    print(f"  Ensured {len(cat_map)} categories")

    # 4. Menu Items
    menu_data = [
        # Burgers
        {"name": "Classic Smash Cheeseburger", "price": 189.0, "cost_price": 75.0, "category": "Burgers & Sliders", "is_veg": False, "prep_time": 10, "sku": "BGR-001", "description": "Crisp smashed beef/chicken patty, double melted cheddar, secret sauce, pickles"},
        {"name": "Crispy Paneer Makhani Burger", "price": 169.0, "cost_price": 60.0, "category": "Burgers & Sliders", "is_veg": True, "prep_time": 8, "sku": "BGR-002", "description": "Golden crusted spiced paneer patty, rich makhani glaze, fresh lettuce"},
        {"name": "Smoky BBQ Chicken Burger", "price": 219.0, "cost_price": 85.0, "category": "Burgers & Sliders", "is_veg": False, "prep_time": 12, "sku": "BGR-003", "description": "Grilled smoked chicken breast, barbecue glaze, caramelized onions"},
        {"name": "Spicy Zinger Crunch Burger", "price": 199.0, "cost_price": 78.0, "category": "Burgers & Sliders", "is_veg": False, "prep_time": 10, "sku": "BGR-004", "description": "Fiery crispy chicken fillet, spicy sriracha mayo, iceberg crunch"},
        {"name": "Aloo Tikki Herb Supreme", "price": 129.0, "cost_price": 45.0, "category": "Burgers & Sliders", "is_veg": True, "prep_time": 7, "sku": "BGR-005", "description": "Spiced golden potato patty, mint mayo, crunchy tomatoes & onions"},

        # Pizzas
        {"name": "Margherita Basil Supreme", "price": 249.0, "cost_price": 90.0, "category": "Artisan Pizzas", "is_veg": True, "prep_time": 15, "sku": "PIZ-001", "description": "San Marzano marinara, 100% whole mozzarella, fresh fragrant basil leaves"},
        {"name": "Spicy Peri Peri Paneer Pizza", "price": 299.0, "cost_price": 110.0, "category": "Artisan Pizzas", "is_veg": True, "prep_time": 15, "sku": "PIZ-002", "description": "Peri-peri tossed cottage cheese, red paprika, bell peppers, mozzarella"},
        {"name": "BBQ Smoked Chicken Pizza", "price": 349.0, "cost_price": 130.0, "category": "Artisan Pizzas", "is_veg": False, "prep_time": 18, "sku": "PIZ-003", "description": "Tender barbecue chicken morsels, caramelized onions, mozzarella cheese blend"},
        {"name": "Farmhouse Veggie Overload", "price": 289.0, "cost_price": 100.0, "category": "Artisan Pizzas", "is_veg": True, "prep_time": 15, "sku": "PIZ-004", "description": "Sweet corn, black olives, crisp bell peppers, red onions, mushrooms"},

        # Wraps & Sandwiches
        {"name": "Grilled Bombay Club Sandwich", "price": 149.0, "cost_price": 50.0, "category": "Wraps & Sandwiches", "is_veg": True, "prep_time": 8, "sku": "SND-001", "description": "Triple-decker toasted bread, mint chutney, potatoes, cucumber, cheese"},
        {"name": "Tandoori Chicken Roll", "price": 179.0, "cost_price": 65.0, "category": "Wraps & Sandwiches", "is_veg": False, "prep_time": 10, "sku": "WRP-001", "description": "Flame grilled tandoori chicken chunks wrapped in flaky paratha with mint relish"},
        {"name": "Cheesy Corn & Spinach Toastie", "price": 139.0, "cost_price": 45.0, "category": "Wraps & Sandwiches", "is_veg": True, "prep_time": 7, "sku": "SND-002", "description": "Golden grilled bread filled with creamy sweet corn, baby spinach, cheddar"},
        {"name": "Paneer Tikka Kathi Roll", "price": 159.0, "cost_price": 55.0, "category": "Wraps & Sandwiches", "is_veg": True, "prep_time": 9, "sku": "WRP-002", "description": "Charred paneer cubes, pickled red onion rings, mint herb drizzle"},

        # Starters & Fries
        {"name": "Peri Peri Salted French Fries", "price": 119.0, "cost_price": 35.0, "category": "Crispy Fries & Starters", "is_veg": True, "prep_time": 5, "sku": "STR-001", "description": "Extra crisp golden potato batons tossed in hot peri-peri dust"},
        {"name": "Cheesy Loaded Nachos", "price": 169.0, "cost_price": 55.0, "category": "Crispy Fries & Starters", "is_veg": True, "prep_time": 6, "sku": "STR-002", "description": "Corn tortilla chips layered with warm melted queso, salsa, jalapenos"},
        {"name": "Crispy Chicken Tenders (4 pcs)", "price": 179.0, "cost_price": 65.0, "category": "Crispy Fries & Starters", "is_veg": False, "prep_time": 8, "sku": "STR-003", "description": "Tender chicken fillets crumbed in panko flakes, honey mustard dip"},
        {"name": "Mozzarella Cheese Sticks (6 pcs)", "price": 159.0, "cost_price": 55.0, "category": "Crispy Fries & Starters", "is_veg": True, "prep_time": 6, "sku": "STR-004", "description": "Ooey-gooey stretch mozzarella sticks with marinara dipping pot"},
        {"name": "Chicken Fried Momos (6 pcs)", "price": 139.0, "cost_price": 45.0, "category": "Crispy Fries & Starters", "is_veg": False, "prep_time": 8, "sku": "STR-005", "description": "Crispy fried dumplings stuffed with juicy minced chicken & spices"},

        # Beverages
        {"name": "Nutella Hazelnut Thick Shake", "price": 179.0, "cost_price": 60.0, "category": "Beverages & Thick Shakes", "is_veg": True, "prep_time": 5, "sku": "BEV-001", "description": "Rich Nutella blended with whole milk, vanilla cream, roasted hazelnut crunch"},
        {"name": "Belgian Dark Chocolate Shake", "price": 169.0, "cost_price": 55.0, "category": "Beverages & Thick Shakes", "is_veg": True, "prep_time": 5, "sku": "BEV-002", "description": "70% dark Belgian cocoa blended into decadent creamy perfection"},
        {"name": "Fresh Mint Lime Mojito", "price": 119.0, "cost_price": 30.0, "category": "Beverages & Thick Shakes", "is_veg": True, "prep_time": 4, "sku": "BEV-003", "description": "Muddled garden mint, fresh lime juice, sparkling soda and brown sugar"},
        {"name": "Iced Caramel Macchiato", "price": 149.0, "cost_price": 45.0, "category": "Beverages & Thick Shakes", "is_veg": True, "prep_time": 5, "sku": "BEV-004", "description": "Double espresso shot over chilled milk, ice cubes, golden caramel drizzle"},
        {"name": "Blueberry Sparkling Cooler", "price": 129.0, "cost_price": 35.0, "category": "Beverages & Thick Shakes", "is_veg": True, "prep_time": 4, "sku": "BEV-005", "description": "Wild blueberry puree, sparkling tonic, crushed mint leaves"},

        # Desserts
        {"name": "Sizzling Chocolate Brownie", "price": 189.0, "cost_price": 60.0, "category": "Sweet Treats & Desserts", "is_veg": True, "prep_time": 6, "sku": "DES-001", "description": "Hot fudgy walnut brownie served on a sizzler plate with vanilla gelato"},
        {"name": "Belgian Waffle with Maple Butter", "price": 179.0, "cost_price": 50.0, "category": "Sweet Treats & Desserts", "is_veg": True, "prep_time": 8, "sku": "DES-002", "description": "Golden crisp Belgian waffle squares, pure maple syrup, whipped butter"},
    ]

    menu_map = {}
    for m in menu_data:
        existing = db.query(MenuItem).filter_by(name=m["name"]).first()
        if not existing:
            cat = cat_map[m["category"]]
            item = MenuItem(
                name=m["name"],
                description=m["description"],
                sku=m["sku"],
                price=m["price"],
                cost_price=m["cost_price"],
                category_id=cat.id,
                is_available=True,
                is_veg=m["is_veg"],
                preparation_time=m["prep_time"],
            )
            db.add(item)
            db.flush()
            menu_map[m["name"]] = item
        else:
            menu_map[m["name"]] = existing
    print(f"  Ensured {len(menu_map)} menu items")

    # 5. Dining Tables
    tables_data = [
        {"table_number": "T-01", "capacity": 2, "location": "Ground Floor", "status": "free"},
        {"table_number": "T-02", "capacity": 4, "location": "Ground Floor", "status": "free"},
        {"table_number": "T-03", "capacity": 4, "location": "Ground Floor", "status": "occupied"},
        {"table_number": "T-04", "capacity": 6, "location": "Ground Floor", "status": "free"},
        {"table_number": "T-05", "capacity": 2, "location": "Terrace Lounge", "status": "free"},
        {"table_number": "T-06", "capacity": 4, "location": "Terrace Lounge", "status": "reserved"},
        {"table_number": "T-07", "capacity": 4, "location": "Terrace Lounge", "status": "free"},
        {"table_number": "T-08", "capacity": 8, "location": "VIP Booth", "status": "free"},
    ]

    table_objs = []
    for t_data in tables_data:
        t = db.query(DiningTable).filter_by(table_number=t_data["table_number"]).first()
        if not t:
            t = DiningTable(**t_data)
            db.add(t)
            db.flush()
        table_objs.append(t)
    print(f"  Ensured {len(table_objs)} dining tables")

    # 6. Customers
    customers_data = [
        {"name": "Rahul Sharma", "phone": "9876543210", "email": "rahul.sharma@gmail.com", "address": "Indiranagar, Bangalore"},
        {"name": "Priya Patel", "phone": "9812345678", "email": "priya.patel@yahoo.com", "address": "Koramangala, Bangalore"},
        {"name": "Amit Verma", "phone": "9765432109", "email": "amit.v@outlook.com", "address": "HSR Layout, Bangalore"},
        {"name": "Sneha Reddy", "phone": "9988776655", "email": "sneha.r@gmail.com", "address": "Whitefield, Bangalore"},
        {"name": "Karthik Nair", "phone": "9123456780", "email": "karthik.n@gmail.com", "address": "Jayanagar, Bangalore"},
    ]

    cust_objs = []
    for c_data in customers_data:
        c = db.query(Customer).filter_by(phone=c_data["phone"]).first()
        if not c:
            c = Customer(**c_data)
            db.add(c)
            db.flush()
        cust_objs.append(c)
    print(f"  Ensured {len(cust_objs)} customers")

    # 7. Inventory Items
    inventory_data = [
        {"name": "Gourmet Burger Buns (6pk)", "unit": "pack", "quantity": 45.0, "reorder_level": 15.0, "cost_per_unit": 35.0, "supplier": "Golden Bake Supplies"},
        {"name": "Crispy Chicken Patties", "unit": "pcs", "quantity": 80.0, "reorder_level": 20.0, "cost_per_unit": 45.0, "supplier": "FreshFarm Meats"},
        {"name": "Cheddar Cheese Slices", "unit": "pack", "quantity": 25.0, "reorder_level": 8.0, "cost_per_unit": 180.0, "supplier": "Dairy Gold"},
        {"name": "Paneer Blocks (Fresh)", "unit": "kg", "quantity": 12.0, "reorder_level": 5.0, "cost_per_unit": 320.0, "supplier": "Pure Dairy"},
        {"name": "Mozzarella Cheese (Diced)", "unit": "kg", "quantity": 20.0, "reorder_level": 6.0, "cost_per_unit": 420.0, "supplier": "Dairy Gold"},
        {"name": "Frozen French Fries Cut", "unit": "kg", "quantity": 35.0, "reorder_level": 10.0, "cost_per_unit": 130.0, "supplier": "CryoFoods"},
        {"name": "Pizza Dough Balls 8-inch", "unit": "pcs", "quantity": 50.0, "reorder_level": 15.0, "cost_per_unit": 22.0, "supplier": "Golden Bake Supplies"},
        {"name": "Nutella Chocolate Hazelnut", "unit": "kg", "quantity": 6.0, "reorder_level": 2.0, "cost_per_unit": 680.0, "supplier": "Gourmet Imports"},
        {"name": "Whole Milk Pouches (1L)", "unit": "l", "quantity": 28.0, "reorder_level": 8.0, "cost_per_unit": 65.0, "supplier": "Pure Dairy"},
        {"name": "Arabica Coffee Beans Roast", "unit": "kg", "quantity": 8.0, "reorder_level": 3.0, "cost_per_unit": 850.0, "supplier": "Coorg Roasters"},
        {"name": "Fresh Mint & Lemons Pack", "unit": "kg", "quantity": 2.5, "reorder_level": 3.0, "cost_per_unit": 70.0, "supplier": "Daily Mandi"},  # Low stock test
    ]

    for inv in inventory_data:
        i = db.query(InventoryItem).filter_by(name=inv["name"]).first()
        if not i:
            i = InventoryItem(**inv)
            db.add(i)
    db.commit()
    print("  Ensured inventory items")

    # 8. Sample Past Orders & Bills (to showcase live reports & dashboard metrics)
    if db.query(Order).count() == 0:
        print("  Generating sample past orders and bills...")
        now = datetime.utcnow()
        sample_items = list(menu_map.values())

        for days_ago in range(4, -1, -1):
            num_orders = random.randint(2, 5)
            for _ in range(num_orders):
                order_time = now - timedelta(days=days_ago, hours=random.randint(1, 8), minutes=random.randint(1, 50))
                cust = random.choice(cust_objs)
                tbl = random.choice(table_objs)
                order_type = random.choice(["dine-in", "dine-in", "takeaway"])

                order = Order(
                    order_number=f"ORD-{order_time.strftime('%Y%m%d')}-{random.randint(1000, 9999)}",
                    customer_id=cust.id,
                    table_id=tbl.id if order_type == "dine-in" else None,
                    order_type=order_type,
                    status="completed",
                    is_paid=True,
                    created_at=order_time,
                    updated_at=order_time,
                    completed_at=order_time + timedelta(minutes=25),
                )
                db.add(order)
                db.flush()

                # Add 2-4 items
                chosen = random.sample(sample_items, random.randint(2, 4))
                subtotal = 0.0
                for item in chosen:
                    qty = random.randint(1, 2)
                    line_sub = item.price * qty
                    oi = OrderItem(
                        order_id=order.id,
                        menu_item_id=item.id,
                        item_name=item.name,
                        quantity=qty,
                        unit_price=item.price,
                        subtotal=line_sub,
                    )
                    db.add(oi)
                    subtotal += line_sub

                tax = round(subtotal * 0.05, 2)
                total = round(subtotal + tax)
                round_off = round(total - (subtotal + tax), 2)

                order.subtotal = round(subtotal, 2)
                order.tax_amount = tax
                order.total_amount = float(total)

                # Create Bill
                bill = Bill(
                    bill_number=f"SC-{order_time.strftime('%Y%m%d%H%M')}-{order.id:03d}",
                    order_id=order.id,
                    subtotal=round(subtotal, 2),
                    tax_percent=5.0,
                    tax=tax,
                    discount=0.0,
                    round_off=round_off,
                    total=float(total),
                    payment_method=random.choice(["cash", "upi", "card"]),
                    payment_status="paid",
                    customer_name=cust.name,
                    customer_phone=cust.phone,
                    is_printed=1,
                    created_at=order_time + timedelta(minutes=20),
                )
                db.add(bill)
                db.flush()

                # Create Payment
                payment = Payment(
                    order_id=order.id,
                    method=bill.payment_method,
                    amount=float(total),
                    status="success",
                    reference=f"TXN-{random.randint(100000, 999999)}",
                    processed_by=admin.id,
                    created_at=order_time + timedelta(minutes=22),
                )
                db.add(payment)

        db.commit()
        print("  Sample orders, bills, and payments generated successfully!")

    db.close()
    print("Seeding complete! Everything is ready.")


if __name__ == "__main__":
    seed()
