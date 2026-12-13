"""
backup_db.py — creates a timestamped, integrity-checked backup copy of the active SQLite database.

Usage:
    python scripts/backup_db.py
"""

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import settings

BACKUP_DIR = ROOT / "backups"


def _resolve_sqlite_path() -> Path:
    url = (settings.DATABASE_URL or "").strip()
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///"):]
        p = Path(raw)
        return p if p.is_absolute() else (ROOT / p).resolve()
    return ROOT / "app.db"


def backup():
    db_file = _resolve_sqlite_path()
    if not db_file.exists():
        print(f"Error: Database file '{db_file}' not found.")
        return None

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = BACKUP_DIR / f"{db_file.stem}_backup_{ts}.db"

    src = sqlite3.connect(str(db_file))
    dst = sqlite3.connect(str(dest))
    try:
        with dst:
            src.backup(dst)
        check = dst.execute("PRAGMA quick_check").fetchone()
        if not check or check[0] != "ok":
            raise RuntimeError(f"Integrity check failed: {check}")
    finally:
        src.close()
        dst.close()

    size_kb = dest.stat().st_size / 1024
    print(f"Successfully backed up & verified database to: {dest} ({size_kb:.1f} KB)")
    return dest


if __name__ == "__main__":
    backup()
