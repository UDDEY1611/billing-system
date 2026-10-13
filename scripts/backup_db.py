"""
backup_db.py — creates a timestamped backup copy of the SQLite database.

Usage:
    python scripts/backup_db.py
"""

import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_FILE = ROOT / "snack_city.db"
BACKUP_DIR = ROOT / "backups"


def backup():
    if not DB_FILE.exists():
        print(f"Error: Database file '{DB_FILE}' not found.")
        return

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = BACKUP_DIR / f"snack_city_backup_{ts}.db"

    shutil.copy2(DB_FILE, dest)
    size_kb = dest.stat().st_size / 1024
    print(f"Successfully backed up database to: {dest} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    backup()
