"""
Auto-backup for the active SQLite database (app.db / snack_city.db).
Run this file with python every hour (via Windows Task Scheduler).
Keeps the last 30 backups and verifies backup integrity via PRAGMA quick_check.
"""
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from config.settings import settings

BACKUP_DIR = BASE / "backups"
KEEP = 30


def _resolve_sqlite_path() -> Path:
    url = (settings.DATABASE_URL or "").strip()
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///"):]
        p = Path(raw)
        return p if p.is_absolute() else (BASE / p).resolve()
    return BASE / "app.db"


def run_backup() -> Path | None:
    db_file = _resolve_sqlite_path()
    BACKUP_DIR.mkdir(exist_ok=True)
    if not db_file.exists():
        print(f"[backup] no DB at {db_file} — nothing to do")
        return None

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = BACKUP_DIR / f"{db_file.stem}_{stamp}.db"

    src = sqlite3.connect(str(db_file))
    dst = sqlite3.connect(str(dest))
    try:
        with dst:
            src.backup(dst)
        check = dst.execute("PRAGMA quick_check").fetchone()
        if not check or check[0] != "ok":
            raise RuntimeError(f"Backup integrity check failed: {check}")
        print(f"[backup] saved & verified {dest.name} ({dest.stat().st_size:,} bytes)")
    finally:
        src.close()
        dst.close()

    backups = sorted(BACKUP_DIR.glob(f"{db_file.stem}_*.db"))
    if len(backups) > KEEP:
        for old in backups[:-KEEP]:
            old.unlink()
            print(f"[backup] removed old: {old.name}")
    return dest


if __name__ == "__main__":
    run_backup()
