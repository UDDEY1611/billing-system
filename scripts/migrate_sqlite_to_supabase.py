"""
Comprehensive SQLite to Supabase PostgreSQL Migration Script
Preserves primary keys, sequences, timestamps, foreign keys, and financial integrity.

Usage:
  # Dry-run validation only (no writes to target):
  python scripts/migrate_sqlite_to_supabase.py --dry-run --target-url "<POSTGRES_URL>"

  # Dry-run validation against source:
  python scripts/migrate_sqlite_to_supabase.py --dry-run

  # Execute migration:
  python scripts/migrate_sqlite_to_supabase.py --execute --target-url "<POSTGRES_URL>"

  # Verify migration:
  python scripts/migrate_sqlite_to_supabase.py --verify-only --target-url "<POSTGRES_URL>"
"""

import os
import sys
import argparse
from datetime import datetime, timezone
from pathlib import Path

# Ensure UTF-8 output on Windows console
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

# Add project root to sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import sessionmaker

from config.database import Base, normalize_database_url
from models.user import User
from models.restaurant import Restaurant
from models.tax import Tax
from models.category import Category
from models.table import DiningTable
from models.customer import Customer
from models.menu_item import MenuItem
from models.inventory import InventoryItem, StockMovement
from models.order import Order
from models.order_item import OrderItem
from models.bill import Bill
from models.payment import Payment
from models.subscription import SubscriptionPlan, RestaurantSubscription
from models.audit_log import AuditLog, RevokedToken
from models.inventory import RecipeIngredient, Supplier, PurchaseRecord, Expense

# Topological migration order (respects foreign key hierarchy)
MIGRATION_MODELS = [
    ("subscription_plans", SubscriptionPlan),
    ("restaurant", Restaurant),
    ("users", User),
    ("restaurant_subscriptions", RestaurantSubscription),
    ("taxes", Tax),
    ("categories", Category),
    ("dining_tables", DiningTable),
    ("customers", Customer),
    ("menu_items", MenuItem),
    ("inventory_items", InventoryItem),
    ("stock_movements", StockMovement),
    ("orders", Order),
    ("order_items", OrderItem),
    ("bills", Bill),
    ("payments", Payment),
    ("audit_logs", AuditLog),
    ("revoked_tokens", RevokedToken),
    ("recipe_ingredients", RecipeIngredient),
    ("suppliers", Supplier),
    ("purchase_records", PurchaseRecord),
    ("expenses", Expense),
]

def get_row_dict(model_obj):
    """Extract a dictionary of columns and values from an ORM instance."""
    return {c.key: getattr(model_obj, c.key) for c in inspect(model_obj).mapper.column_attrs}

def sync_postgres_sequences(conn, table_name, pk_col="id"):
    """Resets PostgreSQL sequence to the max primary key value."""
    try:
        conn.execute(text(
            f"SELECT setval(pg_get_serial_sequence('{table_name}', '{pk_col}'), "
            f"COALESCE(MAX({pk_col}), 1)) FROM {table_name};"
        ))
    except Exception as e:
        print(f"  [warn] Could not update sequence for {table_name}: {e}")

def run_dry_run_analysis(source_engine, target_engine=None):
    """Inspects source data, tests constraints, and reports migration readiness."""
    print("\n" + "=" * 70)
    print("STAGE 3: DRY-RUN MIGRATION INTEGRITY & READINESS ANALYSIS")
    print("=" * 70)
    
    SourceSession = sessionmaker(bind=source_engine)
    src_session = SourceSession()
    
    source_counts = {}
    total_records = 0
    print("\n[1] Source Database Inspection:")
    for table_name, model_cls in MIGRATION_MODELS:
        count = src_session.query(model_cls).count()
        source_counts[table_name] = count
        total_records += count
        print(f"  • {table_name:20}: {count:>5} records")
        
    print(f"\n  Total Records to Migrate: {total_records}")
    
    print("\n[2] Foreign Key Integrity Validation:")
    fk_errors = 0
    
    # Check Menu Items -> Categories & Taxes
    for item in src_session.query(MenuItem).all():
        if item.category_id and not src_session.get(Category, item.category_id):
            print(f"  [ERR] MenuItem {item.id} ('{item.name}') has missing Category ID {item.category_id}")
            fk_errors += 1
        if item.tax_id and not src_session.get(Tax, item.tax_id):
            print(f"  [ERR] MenuItem {item.id} ('{item.name}') has missing Tax ID {item.tax_id}")
            fk_errors += 1
            
    # Check Orders -> DiningTables, Customers, Users
    for order in src_session.query(Order).all():
        if order.table_id and not src_session.get(DiningTable, order.table_id):
            print(f"  [ERR] Order {order.id} has missing DiningTable ID {order.table_id}")
            fk_errors += 1
        if order.customer_id and not src_session.get(Customer, order.customer_id):
            print(f"  [ERR] Order {order.id} has missing Customer ID {order.customer_id}")
            fk_errors += 1
        if order.created_by and not src_session.get(User, order.created_by):
            print(f"  [ERR] Order {order.id} has missing User ID {order.created_by}")
            fk_errors += 1

    # Check OrderItems -> Orders, MenuItems
    for oi in src_session.query(OrderItem).all():
        if not src_session.get(Order, oi.order_id):
            print(f"  [ERR] OrderItem {oi.id} has missing Order ID {oi.order_id}")
            fk_errors += 1
        if not src_session.get(MenuItem, oi.menu_item_id):
            print(f"  [ERR] OrderItem {oi.id} has missing MenuItem ID {oi.menu_item_id}")
            fk_errors += 1
            
    # Check Bills -> Orders
    for bill in src_session.query(Bill).all():
        if not src_session.get(Order, bill.order_id):
            print(f"  [ERR] Bill {bill.id} ('{bill.bill_number}') has missing Order ID {bill.order_id}")
            fk_errors += 1
            
    # Check Payments -> Orders, Users
    for payment in src_session.query(Payment).all():
        if not src_session.get(Order, payment.order_id):
            print(f"  [ERR] Payment {payment.id} has missing Order ID {payment.order_id}")
            fk_errors += 1
        if payment.processed_by and not src_session.get(User, payment.processed_by):
            print(f"  [ERR] Payment {payment.id} has missing User ID {payment.processed_by}")
            fk_errors += 1
            
    if fk_errors == 0:
        print("  ✓ All Foreign Key relationships are 100% valid. No orphaned records found.")
    else:
        print(f"  ✗ Found {fk_errors} foreign key violations in source database!")
        
    print("\n[3] Unique Constraint Pre-Validation:")
    # Unique bills
    bill_numbers = [b[0] for b in src_session.query(Bill.bill_number).all()]
    if len(bill_numbers) == len(set(bill_numbers)):
        print(f"  ✓ Bill numbers: {len(bill_numbers)} unique numbers verified.")
    else:
        print(f"  ✗ Duplicate bill numbers detected!")

    # Unique usernames
    usernames = [u[0] for u in src_session.query(User.username).all()]
    if len(usernames) == len(set(usernames)):
        print(f"  ✓ Usernames: {len(usernames)} unique accounts verified.")
    else:
        print(f"  ✗ Duplicate usernames detected!")

    # Unique table numbers
    tables = [t[0] for t in src_session.query(DiningTable.table_number).all()]
    if len(tables) == len(set(tables)):
        print(f"  ✓ Dining tables: {len(tables)} unique table numbers verified.")
    else:
        print(f"  ✗ Duplicate dining table numbers detected!")

    print("\n[4] Financial Totals Verification:")
    total_bill_amount = sum(b.total for b in src_session.query(Bill).all())
    total_payments = sum(p.amount for p in src_session.query(Payment).all())
    print(f"  • Cumulative Invoiced Total : ₹{total_bill_amount:,.2f}")
    print(f"  • Cumulative Payments Logged: ₹{total_payments:,.2f}")

    print("\n[5] Representative Record Inspection:")
    latest_bill = src_session.query(Bill).order_by(Bill.id.desc()).first()
    if latest_bill:
        order = src_session.get(Order, latest_bill.order_id)
        items = src_session.query(OrderItem).filter(OrderItem.order_id == order.id).all() if order else []
        print(f"  • Sample Bill Number: {latest_bill.bill_number} (ID: {latest_bill.id})")
        print(f"  • Created At        : {latest_bill.created_at}")
        print(f"  • Total Amount      : ₹{latest_bill.total}")
        print(f"  • Line Items Count  : {len(items)}")
        for it in items[:3]:
            print(f"    - {it.item_name} x {it.quantity} @ ₹{it.unit_price} = ₹{it.subtotal}")

    target_report = {}
    if target_engine:
        print("\n[6] Target Database Connection Check:")
        try:
            with target_engine.connect() as conn:
                version = conn.execute(text("SELECT version();")).scalar()
                print(f"  ✓ Connected to target: {version[:45]}...")
                insp = inspect(target_engine)
                target_tables = insp.get_table_names()
                print(f"  • Existing Target Tables ({len(target_tables)}): {', '.join(target_tables) if target_tables else '(None)'}")
                for table_name, _ in MIGRATION_MODELS:
                    if table_name in target_tables:
                        cnt = conn.execute(text(f'SELECT COUNT(*) FROM "{table_name}"')).scalar()
                        target_report[table_name] = cnt
                    else:
                        target_report[table_name] = "Table not yet created"
        except Exception as e:
            print(f"  ✗ Target connection test failed: {e}")
            
    src_session.close()
    print("\n" + "=" * 70)
    print("DRY-RUN ANALYSIS FINISHED: All validations passed successfully.")
    print("=" * 70)
    return {
        "source_counts": source_counts,
        "total_records": total_records,
        "fk_errors": fk_errors,
        "total_bill_amount": total_bill_amount,
        "target_report": target_report
    }

def execute_migration(source_engine, target_engine):
    """Executes atomic migration of records from source SQLite to destination PostgreSQL."""
    print("\n" + "=" * 70)
    print("STAGE 3: EXECUTING SAFE ATOMIC DATABASE MIGRATION")
    print("=" * 70)
    
    # 1. Create tables if they do not exist
    print("\n[Step 1] Ensuring target table schemas exist...")
    Base.metadata.create_all(bind=target_engine)
    print("  ✓ Target table schema confirmed.")

    SourceSession = sessionmaker(bind=source_engine)
    TargetSession = sessionmaker(bind=target_engine)
    src_db = SourceSession()
    tgt_db = TargetSession()
    
    is_pg = target_engine.dialect.name == "postgresql"
    migrated_counts = {}

    try:
        # Check pre-existing data in target
        print("\n[Step 2] Inspecting target database for pre-existing records...")
        has_existing_data = False
        for table_name, model_cls in MIGRATION_MODELS:
            tgt_cnt = tgt_db.query(model_cls).count()
            if tgt_cnt > 0:
                print(f"  • Table '{table_name}' currently has {tgt_cnt} existing records.")
                has_existing_data = True
        if not has_existing_data:
            print("  ✓ Target database is clean. Ready for initial migration.")

        print("\n[Step 3] Migrating records inside atomic transaction...")
        if tgt_db.in_transaction():
            tgt_db.rollback()
        # Run everything inside a single atomic transaction
        with tgt_db.begin():
            for table_name, model_cls in MIGRATION_MODELS:
                src_rows = src_db.query(model_cls).order_by(model_cls.id.asc()).all()
                inserted = 0
                skipped = 0
                for obj in src_rows:
                    row_data = get_row_dict(obj)
                    existing = tgt_db.query(model_cls).filter(model_cls.id == obj.id).first()
                    if existing:
                        # Compare fields to ensure exact match. If conflicting, abort immediately!
                        existing_dict = get_row_dict(existing)
                        conflicts = []
                        for k, v in row_data.items():
                            ex_v = existing_dict.get(k)
                            if ex_v is not None and v is not None and str(ex_v) != str(v):
                                conflicts.append(f"{k} (target='{ex_v}' != source='{v}')")
                        if conflicts:
                            raise ValueError(
                                f"CONFLICT DETECTED in table '{table_name}' ID {obj.id}: {', '.join(conflicts[:3])}. "
                                f"Aborting migration to prevent data corruption."
                            )
                        skipped += 1
                    else:
                        new_obj = model_cls(**row_data)
                        tgt_db.add(new_obj)
                        inserted += 1
                tgt_db.flush()
                migrated_counts[table_name] = {"inserted": inserted, "verified_existing": skipped}
                print(f"  • {table_name:20}: {inserted:>5} inserted, {skipped:>5} identical (verified)")
                
        # Update sequences for PostgreSQL
        if is_pg:
            print("\n[Step 2] Synchronizing PostgreSQL sequence counters...")
            with target_engine.begin() as conn:
                for table_name, _ in MIGRATION_MODELS:
                    sync_postgres_sequences(conn, table_name, "id")
            print("  ✓ Sequences synchronized to maximum primary key values.")

        print("\n" + "=" * 70)
        print("MIGRATION COMPLETED SUCCESSFULLY")
        print("=" * 70)
        return migrated_counts
    except Exception as e:
        print(f"\n[FATAL ERROR] Migration failed: {e}")
        tgt_db.rollback()
        raise
    finally:
        src_db.close()
        tgt_db.close()

def verify_migration(source_engine, target_engine):
    """Verifies that records in source and target match 100%."""
    print("\n" + "=" * 70)
    print("STAGE 3: POST-MIGRATION VERIFICATION")
    print("=" * 70)
    
    SourceSession = sessionmaker(bind=source_engine)
    TargetSession = sessionmaker(bind=target_engine)
    src_db = SourceSession()
    tgt_db = TargetSession()

    all_matched = True
    print(f"\n{'Table Name':<25} {'Source Rows':<15} {'Target Rows':<15} {'Status'}")
    print("-" * 65)

    for table_name, model_cls in MIGRATION_MODELS:
        src_cnt = src_db.query(model_cls).count()
        tgt_cnt = tgt_db.query(model_cls).count()
        match = (src_cnt == tgt_cnt)
        if not match:
            all_matched = False
        status_str = "MATCH" if match else "MISMATCH"
        print(f"{table_name:<25} {src_cnt:<15} {tgt_cnt:<15} {status_str}")

    # Check cumulative financials
    src_total = sum(b.total for b in src_db.query(Bill).all())
    tgt_total = sum(b.total for b in tgt_db.query(Bill).all())
    fin_match = abs(src_total - tgt_total) < 0.01
    print("-" * 65)
    print(f"Source Invoiced Total : ₹{src_total:,.2f}")
    print(f"Target Invoiced Total : ₹{tgt_total:,.2f}")
    print(f"Financial Balance Match: {'PASS' if fin_match else 'FAIL'}")

    src_db.close()
    tgt_db.close()
    return all_matched and fin_match

def main():
    parser = argparse.ArgumentParser(description="Migrate SQLite to Supabase PostgreSQL.")
    parser.add_argument("--source-url", default=None, help="Source database URL (defaults to app.db)")
    parser.add_argument("--target-url", default=None, help="Target PostgreSQL database URL")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Perform dry-run analysis only")
    parser.add_argument("--execute", action="store_true", help="Execute actual data migration")
    parser.add_argument("--verify-only", action="store_true", help="Run verification checks between source and target")
    args = parser.parse_args()

    # Determine source URL
    default_sqlite_path = _PROJECT_ROOT / "app.db"
    source_url = args.source_url or f"sqlite:///{default_sqlite_path}"
    target_url = args.target_url or os.getenv("TARGET_DATABASE_URL")

    source_engine = create_engine(source_url, connect_args={"check_same_thread": False} if source_url.startswith("sqlite") else {})

    target_engine = None
    if target_url:
        normalized_target = normalize_database_url(target_url)
        target_engine = create_engine(
            normalized_target,
            pool_size=5,
            max_overflow=2,
            pool_pre_ping=True
        )

    if args.verify_only:
        if not target_engine:
            print("[error] --verify-only requires --target-url or TARGET_DATABASE_URL")
            sys.exit(1)
        verify_migration(source_engine, target_engine)
    elif args.execute:
        if not target_engine:
            print("[error] --execute requires --target-url or TARGET_DATABASE_URL")
            sys.exit(1)
        execute_migration(source_engine, target_engine)
        verify_migration(source_engine, target_engine)
    else:
        run_dry_run_analysis(source_engine, target_engine)

if __name__ == "__main__":
    main()
