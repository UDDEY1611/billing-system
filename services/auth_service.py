"""
Authentication service — user lookup and authentication.
"""

from sqlalchemy.orm import Session

from models.user import User
from utils.security import hash_password, verify_password


def authenticate(db: Session, username: str, password: str) -> User | None:
    """Return the User if the credentials are valid, else None."""
    if not username or not password:
        return None

    user = db.query(User).filter(User.username == username).first()
    if not user:
        return None

    if not user.is_active:
        return None

    if not verify_password(password, user.hashed_password):
        return None

    return user


def create_user(
    db: Session,
    username: str,
    password: str,
    full_name: str = "",
    role: str = "cashier",
    email: str | None = None,
) -> User:
    """Create a new user with a hashed password."""
    if role not in ("admin", "manager", "cashier"):
        raise ValueError("Invalid role")

    existing = db.query(User).filter(User.username == username).first()
    if existing:
        raise ValueError(f"User '{username}' already exists")

    user = User(
        username=username,
        hashed_password=hash_password(password),
        full_name=full_name or username,
        role=role,
        email=email,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.query(User).filter(User.username == username).first()


def get_user_by_id(db: Session, user_id: int) -> User | None:
    return db.query(User).filter(User.id == user_id).first()
