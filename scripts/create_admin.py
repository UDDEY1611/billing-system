"""
create_admin.py — CLI utility to provision or reset a tenant/platform admin user.

Usage:
    python scripts/create_admin.py <username> <password> [role] [tenant_id]
    Or set ADMIN_SEED_PASSWORD in the environment. No default password is hardcoded.
"""

import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.database import SessionLocal, init_db
from models.user import User
from utils.security import hash_password


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/create_admin.py <username> [password] [role] [tenant_id]")
        sys.exit(1)

    username = sys.argv[1].strip()
    password = sys.argv[2] if len(sys.argv) > 2 else os.getenv("ADMIN_SEED_PASSWORD")
    if not password:
        password = getpass.getpass(f"Enter strong password for '{username}': ")
    if len(password) < 8:
        print("Error: Password must be at least 8 characters.")
        sys.exit(1)

    role = sys.argv[3].strip() if len(sys.argv) > 3 else "owner"
    tenant_id = sys.argv[4].strip() if len(sys.argv) > 4 else "default"

    init_db()
    db = SessionLocal()

    u = db.query(User).filter_by(username=username).first()
    if u:
        u.hashed_password = hash_password(password)
        u.role = role
        u.tenant_id = tenant_id
        u.is_active = True
        print(f"Updated existing user '{username}' (tenant='{tenant_id}', role='{role}').")
    else:
        u = User(
            username=username,
            hashed_password=hash_password(password),
            role=role,
            tenant_id=tenant_id,
            full_name=f"{username.capitalize()} User",
            is_active=True,
            is_verified=True,
        )
        db.add(u)
        print(f"Created user '{username}' (tenant='{tenant_id}', role='{role}').")

    db.commit()
    db.close()
    print("Done!")


if __name__ == "__main__":
    main()
