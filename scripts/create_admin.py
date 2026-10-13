"""
create_admin.py — CLI utility to create or reset an admin/staff user.

Usage:
    python scripts/create_admin.py [username] [password] [role]
    Default: python scripts/create_admin.py admin admin123 admin
"""

import sys
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.database import SessionLocal, init_db
from models.user import User
from utils.security import hash_password


def main():
    username = sys.argv[1] if len(sys.argv) > 1 else "admin"
    password = sys.argv[2] if len(sys.argv) > 2 else "admin123"
    role = sys.argv[3] if len(sys.argv) > 3 else "admin"

    init_db()
    db = SessionLocal()

    u = db.query(User).filter_by(username=username).first()
    if u:
        u.hashed_password = hash_password(password)
        u.role = role
        u.is_active = True
        print(f"Updated existing user '{username}' with new password and role '{role}'.")
    else:
        u = User(
            username=username,
            hashed_password=hash_password(password),
            role=role,
            full_name=f"{username.capitalize()} User",
            is_active=True,
        )
        db.add(u)
        print(f"Created new user '{username}' with role '{role}'.")

    db.commit()
    db.close()
    print("Done!")


if __name__ == "__main__":
    main()
