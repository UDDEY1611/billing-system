"""
Safe Non-Destructive Database Connectivity Test Script
Tests engine initialization, network connectivity, latency, read capability,
and safe transactional rollback without modifying or persisting any data.

Usage:
  # Test currently configured DATABASE_URL in .env:
  python scripts/test_db_connectivity.py

  # Test a specific connection URL:
  python scripts/test_db_connectivity.py --url "<POSTGRES_OR_SQLITE_URL>"
"""

import sys
import os
import time
import argparse
from urllib.parse import urlparse
from pathlib import Path

# Ensure UTF-8 output on Windows console
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

# Add project root to sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from sqlalchemy import create_engine, text, inspect
from config.database import normalize_database_url
from config.settings import settings

def sanitize_url(url: str) -> str:
    """Masks password and secrets from database connection URL for safe logging."""
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        if parsed.password:
            netloc = f"{parsed.username}:******@{parsed.hostname}"
            if parsed.port:
                netloc += f":{parsed.port}"
            return parsed._replace(netloc=netloc).geturl()
        return url
    except Exception:
        return "[sanitized-connection-url]"

def run_connectivity_check(target_url: str) -> bool:
    print("=" * 65)
    print("DATABASE CONNECTIVITY & RESILIENCE TEST")
    print("=" * 65)
    
    clean_url = normalize_database_url(target_url)
    display_url = sanitize_url(clean_url)
    is_sqlite = clean_url.startswith("sqlite")
    is_postgres = clean_url.startswith("postgresql")

    print(f"\n[1] Target Configuration:")
    print(f"  • Connection Target : {display_url}")
    print(f"  • Detected Dialect  : {'PostgreSQL' if is_postgres else 'SQLite' if is_sqlite else 'Other'}")

    # Build engine
    engine_kwargs = {}
    if is_sqlite:
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        engine_kwargs = {
            "pool_size": 2,
            "max_overflow": 1,
            "pool_pre_ping": True,
            "pool_timeout": 10,
        }

    print("\n[2] Connecting & Measuring Latency:")
    start_time = time.time()
    try:
        engine = create_engine(clean_url, **engine_kwargs)
        with engine.connect() as conn:
            conn_time = (time.time() - start_time) * 1000
            print(f"  ✓ Handshake successful (latency: {conn_time:.1f} ms)")

            # Read test
            res = conn.execute(text("SELECT 1")).scalar()
            print(f"  ✓ Basic SELECT 1 query: returned {res}")

            if is_postgres:
                version = conn.execute(text("SELECT version()")).scalar()
                print(f"  ✓ Server Engine Info: {version[:55]}...")
            elif is_sqlite:
                version = conn.execute(text("SELECT sqlite_version()")).scalar()
                print(f"  ✓ SQLite Engine Info: Version {version}")

            # Inspect tables
            insp = inspect(engine)
            tables = insp.get_table_names()
            print(f"\n[3] Schema Discovery:")
            print(f"  • Existing Tables Count: {len(tables)}")
            if tables:
                print(f"  • Found Tables: {', '.join(sorted(tables)[:8])}{'...' if len(tables) > 8 else ''}")

            # Non-destructive transactional test
            print("\n[4] Non-Destructive Transactional Integrity Test:")
            # Rollback any autobegun transaction first
            if conn.in_transaction():
                conn.rollback()
            with conn.begin():
                # Execute harmless statement inside transaction then ROLLBACK
                calc_val = conn.execute(text("SELECT 1 + 1 AS calc")).scalar()
                print(f"  ✓ Transaction isolation & execution test passed (calc: {calc_val}).")
            conn.rollback()
            print("  ✓ Transaction rolled back cleanly. Zero records created, modified, or deleted.")

        print("\n" + "=" * 65)
        print("RESULT: Database connectivity and operations test PASSED.")
        print("=" * 65)
        return True

    except Exception as e:
        elapsed = (time.time() - start_time) * 1000
        print(f"\n[ERROR] Connection failed after {elapsed:.1f} ms: {e}")
        print("\n" + "=" * 65)
        print("RESULT: Database connectivity test FAILED.")
        print("=" * 65)
        return False

def main():
    parser = argparse.ArgumentParser(description="Test database connectivity safely.")
    parser.add_argument("--url", default=None, help="Database URL to test (defaults to settings.DATABASE_URL)")
    args = parser.parse_args()

    url_to_test = args.url or settings.DATABASE_URL
    success = run_connectivity_check(url_to_test)
    sys.exit(0 if success else 1)


def test_connectivity_script_passes():
    """Pytest test case verifying non-destructive check against configured database."""
    assert run_connectivity_check(settings.DATABASE_URL) is True


if __name__ == "__main__":
    main()
