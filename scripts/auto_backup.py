"""
Auto-backup for snack_city.db
Run this file with python every hour (via Windows Task Scheduler).
Keeps the last 30 backups.
"""
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent   # project root (up from scripts/)
DB_FILE = BASE / "snack_city.db"
BACKUP_DIR = BASE / "backups"
KEEP = 30

BACKUP_DIR.mkdir(exist_ok=True)

if not DB_FILE.exists():
    print(f"[backup] no DB at {DB_FILE} — nothing to do")
    raise SystemExit(0)

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
dest = BACKUP_DIR / f"snack_city_{stamp}.db"

try:
    # SQLite's .backup API is safe even while the app is running
    src = sqlite3.connect(str(DB_FILE))
    dst = sqlite3.connect(str(dest))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    print(f"[backup] saved {dest.name} ({dest.stat().st_size:,} bytes)")
except Exception as e:
    print(f"[backup] FAILED: {e}")
    raise

# rotate old backups
backups = sorted(BACKUP_DIR.glob("snack_city_*.db"))
if len(backups) > KEEP:
    for old in backups[:-KEEP]:
        old.unlink()
        print(f"[backup] removed old: {old.name}")
