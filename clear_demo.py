"""Clear demo data, keep users / restaurant / taxes / stock_movements."""
from config.database import engine
from sqlalchemy import text

TABLES = ["payments", "bills", "order_items", "orders",
          "stock_movements", "inventory_items", "menu_items",
          "categories", "dining_tables", "customers"]

with engine.begin() as c:
    for t in TABLES:
        try:
            n = c.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar()
            c.execute(text(f"DELETE FROM {t}"))
            try:
                c.execute(text(f"DELETE FROM sqlite_sequence WHERE name='{t}'"))
            except Exception:
                pass
            print(f"cleared {t:22} ({n} rows)")
        except Exception as e:
            print(f"skip    {t:22} {e}")

print("\n--- remaining rows ---")
with engine.connect() as c:
    for t in ("users", "restaurant", "taxes", "categories", "menu_items",
              "customers", "dining_tables", "inventory_items",
              "orders", "order_items", "bills", "payments"):
        try:
            n = c.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar()
            print(f"{t:22} {n:>4}")
        except Exception as e:
            print(f"{t:22} ERR {e}")
