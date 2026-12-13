import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from config.database import Base
from models.user import User
from dependencies.auth import require_role
from utils.security import create_access_token, decode_token, get_password_hash, verify_password


@pytest.fixture
def test_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_password_hashing_and_verification():
    raw_pass = "SecurePass123!"
    hashed = get_password_hash(raw_pass)
    assert hashed != raw_pass
    assert verify_password(raw_pass, hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    assert verify_password("", hashed) is False


def test_jwt_token_creation_and_payload_claims():
    data = {"sub": "42", "uid": 42, "email": "chef@snackcity.com", "role": "manager"}
    token = create_access_token(data)
    decoded = decode_token(token)
    assert decoded is not None
    assert decoded["sub"] == "42"
    assert decoded["uid"] == 42
    assert decoded["email"] == "chef@snackcity.com"
    assert decoded["role"] == "manager"
    assert "exp" in decoded


def test_rbac_role_enforcement():
    admin_user = User(id=1, username="admin1", email="a@x.com", role="admin")
    manager_user = User(id=2, username="mgr1", email="m@x.com", role="manager")
    cashier_user = User(id=3, username="csh1", email="c@x.com", role="cashier")

    admin_checker = require_role("admin", "owner")
    manager_checker = require_role("admin", "manager")

    # Admin passes both
    assert admin_checker(admin_user) == admin_user
    assert manager_checker(admin_user) == admin_user

    # Manager passes manager_checker but fails admin_checker
    assert manager_checker(manager_user) == manager_user
    with pytest.raises(HTTPException) as exc_info:
        admin_checker(manager_user)
    assert exc_info.value.status_code == 403

    # Cashier fails both
    with pytest.raises(HTTPException):
        admin_checker(cashier_user)
    with pytest.raises(HTTPException):
        manager_checker(cashier_user)
