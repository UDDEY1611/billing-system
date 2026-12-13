from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config.database import Base, get_db
from main import app
from models.restaurant import Restaurant
from models.user import User
from utils.rate_limit import rate_limiter
from utils.security import create_access_token, decode_token, verify_password


engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_db():
    db = Session()
    try:
        yield db
    finally:
        db.close()


def make_client():
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = override_db
    rate_limiter.clear()
    return TestClient(app)


def registration_payload(username: str, email: str, phone: str, restaurant: str):
    return {
        "username": username,
        "email": email,
        "password": "DeepVerify123!",
        "confirm_password": "DeepVerify123!",
        "full_name": f"{username} Owner",
        "phone": phone,
        "restaurant_name": restaurant,
    }


def test_deep_registration_validation_persistence_and_tenants():
    client = make_client()
    try:
        invalid_cases = [
            ({**registration_payload("owner_a", "bad-email", "9876508001", "A"), "email": "bad-email"}, "Invalid email address"),
            ({**registration_payload("owner_b", "ownerb@test.com", "9876508002", ""), "restaurant_name": ""}, "Restaurant name is required"),
            ({**registration_payload("owner_c", "ownerc@test.com", "", "C"), "phone": ""}, "Valid phone number is required"),
            ({**registration_payload("owner_d", "ownerd@test.com", "9876508004", "D"), "confirm_password": "Different123!"}, "Passwords do not match"),
            ({**registration_payload("owner_e", "ownere@test.com", "9876508005", "E"), "password": "weak", "confirm_password": "weak"}, "Password must be at least 8 characters"),
        ]
        for payload, detail in invalid_cases:
            response = client.post("/api/auth/register", json=payload)
            assert response.status_code == 400
            assert detail in response.text

        first = client.post(
            "/api/auth/register",
            json=registration_payload("tenant_a_owner", "tenant-a@test.com", "9876508011", "Tenant A"),
        )
        assert first.status_code == 200
        first_data = first.json()
        assert first_data["user"]["role"] == "owner"

        duplicate_email = client.post(
            "/api/auth/register",
            json=registration_payload("tenant_a_owner2", "tenant-a@test.com", "9876508012", "Tenant A2"),
        )
        assert duplicate_email.status_code == 400
        assert "Email already registered" in duplicate_email.text

        duplicate_phone = client.post(
            "/api/auth/register",
            json=registration_payload("tenant_a_owner3", "tenant-a3@test.com", "9876508011", "Tenant A3"),
        )
        assert duplicate_phone.status_code == 400
        assert "Phone number already registered" in duplicate_phone.text

        second = client.post(
            "/api/auth/register",
            json=registration_payload("tenant_b_owner", "tenant-b@test.com", "9876508022", "Tenant B"),
        )
        assert second.status_code == 200
        assert second.json()["user"]["tenant_id"] != first_data["user"]["tenant_id"]

        with Session() as db:
            owner = db.query(User).filter(User.email == "tenant-a@test.com").first()
            restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == owner.tenant_id).first()
            assert owner is not None
            assert owner.restaurant_id == restaurant.id
            assert verify_password("DeepVerify123!", owner.hashed_password)
            assert owner.hashed_password.startswith("$argon2")
            assert restaurant.owner_id == owner.id
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)
        rate_limiter.clear()


def test_deep_login_refresh_logout_and_restrictions():
    client = make_client()
    try:
        registration = client.post(
            "/api/auth/register",
            json=registration_payload("login_owner", "login@test.com", "9876508033", "Login Restaurant"),
        )
        assert registration.status_code == 200
        tokens = registration.json()
        access_payload = decode_token(tokens["access_token"])
        refresh_payload = decode_token(tokens["refresh_token"])
        assert access_payload["type"] == "access"
        assert refresh_payload["type"] == "refresh"

        wrong = client.post("/api/auth/login", json={"email": "login@test.com", "password": "WrongPass123!"})
        assert wrong.status_code == 401
        missing = client.post("/api/auth/login", json={"email": "missing@test.com", "password": "DeepVerify123!"})
        assert missing.status_code == 401

        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
        assert me.status_code == 200

        refreshed = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert refreshed.status_code == 200
        rotated = refreshed.json()
        assert rotated["refresh_token"] != tokens["refresh_token"]

        reused = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert reused.status_code == 401

        logged_out = client.post(
            "/api/auth/logout",
            headers={"Authorization": f"Bearer {rotated['access_token']}"},
            json={"refresh_token": rotated["refresh_token"]},
        )
        assert logged_out.status_code == 200
        assert client.post("/api/auth/refresh", json={"refresh_token": rotated["refresh_token"]}).status_code == 401

        with Session() as db:
            owner = db.query(User).filter(User.email == "login@test.com").first()
            owner.is_active = False
            db.commit()
        inactive = client.post("/api/auth/login", json={"email": "login@test.com", "password": "DeepVerify123!"})
        assert inactive.status_code == 403

        with Session() as db:
            owner = db.query(User).filter(User.email == "login@test.com").first()
            owner.is_active = True
            restaurant = db.query(Restaurant).filter(Restaurant.tenant_id == owner.tenant_id).first()
            restaurant.status = "suspended"
            db.commit()
        suspended = client.post("/api/auth/login", json={"email": "login@test.com", "password": "DeepVerify123!"})
        assert suspended.status_code == 403

        expired = create_access_token(
            {"sub": "1", "role": "owner"},
            expires_delta=timedelta(microseconds=-1),
        )
        assert decode_token(expired) is None
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)
        rate_limiter.clear()
