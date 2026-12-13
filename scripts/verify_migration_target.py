"""Fail closed before executing database migrations.

Usage:
  python scripts/verify_migration_target.py

Set ALLOW_ACTIVE_DATABASE_MIGRATION=true only for an explicitly reviewed target.
"""

import os
import sys
from urllib.parse import urlparse

from sqlalchemy import create_engine, text


def main() -> int:
    url = (os.getenv("DATABASE_URL") or "").strip()
    env = (os.getenv("ENV") or "dev").strip().lower()
    if not url:
        print("Refusing migration: DATABASE_URL is not set.", file=sys.stderr)
        return 2

    allow = os.getenv("ALLOW_ACTIVE_DATABASE_MIGRATION", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    if env in {"prod", "production"} and not allow:
        print(
            "Refusing migration: production migration requires "
            "ALLOW_ACTIVE_DATABASE_MIGRATION=true after database inspection.",
            file=sys.stderr,
        )
        return 3

    parsed = urlparse(url)
    database_name = parsed.path.lstrip("/") or "<unknown>"
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            server_database = connection.execute(text("SELECT current_database()")).scalar()
            server_user = connection.execute(text("SELECT current_user")).scalar()
            role_row = connection.execute(
                text(
                    "SELECT rolsuper, rolsuper = false AND rolbypassrls = false "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            ).one_or_none()
    finally:
        engine.dispose()

    print(f"Target database: {server_database}")
    print(f"Configured database name: {database_name}")
    print(f"Migration role: {server_user}")
    if server_database != database_name:
        print(
            "Refusing migration: configured and connected database names differ.",
            file=sys.stderr,
        )
        return 4
    if role_row is not None and bool(role_row[0]):
        print("Refusing migration: migration role must not be SUPERUSER.", file=sys.stderr)
        return 5
    if role_row is not None and not bool(role_row[1]):
        print("Refusing migration: migration role must not have BYPASSRLS.", file=sys.stderr)
        return 6
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
