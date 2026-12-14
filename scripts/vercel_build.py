"""Run database migrations only for the production Vercel deployment."""

import os
import subprocess
import sys


def main() -> None:
    if os.getenv("VERCEL_ENV") != "production":
        print("Skipping database migrations outside the production deployment.")
        return

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=True,
    )


if __name__ == "__main__":
    main()
