import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config.database import Base, get_db
from main import app
from utils.rate_limit import rate_limiter
from utils.security import decode_token


test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_db
    rate_limiter.clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=test_engine)
    rate_limiter.clear()


def test_refresh_rotates_tokens_and_rejects_reuse(client):
    registration = client.post(
        "/api/auth/register",
        json={
            "username": "refresh_owner",
            "email": "refresh@example.com",
            "password": "RefreshPass123!",
            "confirm_password": "RefreshPass123!",
            "full_name": "Refresh Owner",
            "phone": "9876505001",
            "restaurant_name": "Refresh Restaurant",
        },
    )
    assert registration.status_code == 200
    tokens = registration.json()
    assert decode_token(tokens["access_token"])["type"] == "access"
    assert decode_token(tokens["refresh_token"])["type"] == "refresh"

    refreshed = client.post(
        "/api/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refreshed.status_code == 200
    rotated_tokens = refreshed.json()
    assert rotated_tokens["refresh_token"] != tokens["refresh_token"]
    assert client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {rotated_tokens['access_token']}"},
    ).status_code == 200

    reused = client.post(
        "/api/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert reused.status_code == 401


def test_access_token_cannot_be_used_as_refresh_token(client):
    registration = client.post(
        "/api/auth/register",
        json={
            "username": "access_only",
            "email": "access@example.com",
            "password": "AccessPass123!",
            "confirm_password": "AccessPass123!",
            "full_name": "Access Owner",
            "phone": "9876505002",
            "restaurant_name": "Access Restaurant",
        },
    )
    assert registration.status_code == 200

    response = client.post(
        "/api/auth/refresh",
        json={"refresh_token": registration.json()["access_token"]},
    )
    assert response.status_code == 401
