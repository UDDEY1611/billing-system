"""Run database migrations only for the production Vercel deployment."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config


def main() -> None:
    if os.getenv("VERCEL_ENV") != "production":
        print("Skipping database migrations outside the production deployment.")
        return

    repository_root = Path(__file__).resolve().parent.parent
    config = Config(str(repository_root / "alembic.ini"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    main()
