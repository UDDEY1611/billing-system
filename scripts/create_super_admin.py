"""
create_super_admin.py — Secure CLI utility to provision the Platform Super Admin.

Usage:
    python scripts/create_super_admin.py <username> <email> [password]
    Or set SUPER_ADMIN_PASSWORD in the environment. No default password is hardcoded.
"""

import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.database import SessionLocal, init_db
from models.user import User
from utils.security import get_password_hash


def main():
    if len(sys.argv) < 3:
        print("Usage: python scripts/create_super_admin.py <username> <email> [password]")
        sys.exit(1)

    username = sys.argv[1].strip()
    email = sys.argv[2].strip().lower()
    password = sys.argv[3] if len(sys.argv) > 3 else os.getenv("SUPER_ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass(f"Enter strong Super Admin password (>=10 chars) for '{username}': ")

    if len(password.strip()) < 10:
        print("Error: Super Admin password must be at least 10 characters.")
        sys.exit(1)

    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter((User.username == username) | (User.email == email)).first()
        if user:
            user.username = username
            user.email = email
            user.hashed_password = get_password_hash(password)
            user.role = "super_admin"
            user.tenant_id = "platform"
            user.restaurant_id = None
            user.is_active = True
            user.is_verified = True
            user.token_version = (getattr(user, "token_version", 1) or 1) + 1
            print(f"Updated Platform Super Admin '{username}' ({email}).")
        else:
            user = User(
                tenant_id="platform",
                restaurant_id=None,
                username=username,
                email=email,
                full_name="Platform Super Admin",
                hashed_password=get_password_hash(password),
                role="super_admin",
                is_active=True,
                is_verified=True,
                token_version=1,
            )
            db.add(user)
            print(f"Created Platform Super Admin '{username}' ({email}).")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
