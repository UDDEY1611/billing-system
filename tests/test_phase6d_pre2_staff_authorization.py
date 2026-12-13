import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config.database import Base, get_db
from main import app
from models.restaurant import Restaurant, RestaurantMembership
from models.user import User
from utils.rate_limit import rate_limiter
from utils.security import get_password_hash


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
def staff_client():
    rate_limiter.clear()
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=test_engine)
    rate_limiter.clear()


def _register_owner(client: TestClient, label: str):
    unique = uuid.uuid4().hex[:8]
    phone = f"98765{uuid.uuid4().int % 100000:05d}"
    password = "OwnerPass123!"
    response = client.post(
        "/api/auth/register",
        json={
            "username": f"owner_{label}_{unique}",
            "email": f"owner_{label}_{unique}@example.test",
            "password": password,
            "confirm_password": password,
            "full_name": f"{label.title()} Owner",
            "phone": phone,
            "restaurant_name": f"{label.title()} Restaurant {unique}",
        },
    )
    assert response.status_code == 200, response.text
    return response.json(), password


def _headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def _staff_payload(label: str, role: str = "cashier"):
    unique = uuid.uuid4().hex[:8]
    return {
        "username": f"{label}_{unique}",
        "email": f"{label}_{unique}@example.test",
        "password": "StaffPass123!",
        "full_name": "Restaurant Staff",
        "phone": f"90000{uuid.uuid4().int % 100000:05d}",
        "role": role,
    }


def _create_admin(owner_data):
    owner = owner_data["user"]
    admin_password = "AdminPass123!"
    with TestingSession() as db:
        admin = User(
            tenant_id=owner["tenant_id"],
            restaurant_id=owner["restaurant_id"],
            username=f"admin_{uuid.uuid4().hex[:8]}",
            email=f"admin_{uuid.uuid4().hex[:8]}@example.test",
            hashed_password=get_password_hash(admin_password),
            role="admin",
            is_active=True,
            is_verified=True,
            token_version=1,
        )
        db.add(admin)
        db.flush()
        db.add(
            RestaurantMembership(
                user_id=admin.id,
                restaurant_id=owner["restaurant_id"],
                tenant_id=owner["tenant_id"],
                role="admin",
                is_active=True,
            )
        )
        db.commit()
        username = admin.username
    return username, admin_password


def _login(client: TestClient, username: str, password: str):
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_owner_creates_staff(staff_client):
    client = staff_client
    owner_data, owner_password = _register_owner(client, "ownercreate")
    owner = owner_data["user"]
    token = _login(client, owner["username"], owner_password)

    response = client.post(
        "/api/staff",
        json=_staff_payload("owner_staff", "manager"),
        headers=_headers(token),
    )

    assert response.status_code == 200, response.text
    created = response.json()
    assert created["role"] == "manager"
    assert created["tenant_id"] == owner["tenant_id"]
    with TestingSession() as db:
        membership = (
            db.query(RestaurantMembership)
            .filter(RestaurantMembership.user_id == created["id"])
            .one()
        )
        assert membership.restaurant_id == owner["restaurant_id"]
        assert membership.role == "manager"


def test_active_admin_creates_staff(staff_client):
    client = staff_client
    owner_data, _ = _register_owner(client, "admincreate")
    admin_username, admin_password = _create_admin(owner_data)
    token = _login(client, admin_username, admin_password)

    response = client.post(
        "/api/staff",
        json=_staff_payload("admin_staff", "cashier"),
        headers=_headers(token),
    )

    assert response.status_code == 200, response.text
    assert response.json()["role"] == "cashier"


def test_staff_cannot_create_staff_or_owner_accounts(staff_client):
    client = staff_client
    owner_data, owner_password = _register_owner(client, "staffblocked")
    owner_token = _login(
        client,
        owner_data["user"]["username"],
        owner_password,
    )
    created = client.post(
        "/api/staff",
        json=_staff_payload("cashier_creator"),
        headers=_headers(owner_token),
    )
    assert created.status_code == 200
    staff_token = _login(
        client,
        created.json()["username"],
        "StaffPass123!",
    )

    create_staff = client.post(
        "/api/staff",
        json=_staff_payload("staff_attempt"),
        headers=_headers(staff_token),
    )
    create_owner = client.post(
        "/api/staff",
        json=_staff_payload("owner_attempt", "owner"),
        headers=_headers(staff_token),
    )
    assert create_staff.status_code == 403
    assert create_owner.status_code == 403


@pytest.mark.parametrize("role", ["owner", "admin", "super_admin", "superadmin"])
def test_manager_cannot_assign_elevated_roles(staff_client, role):
    client = staff_client
    owner_data, owner_password = _register_owner(client, f"role{role}")
    token = _login(
        client,
        owner_data["user"]["username"],
        owner_password,
    )
    response = client.post(
        "/api/staff",
        json=_staff_payload("elevated_attempt", role),
        headers=_headers(token),
    )
    assert response.status_code == 400


def test_requested_foreign_restaurant_is_ignored_and_cannot_receive_membership(
    staff_client,
):
    client = staff_client
    owner_a, password_a = _register_owner(client, "restaurant_a")
    owner_b, _ = _register_owner(client, "restaurant_b")
    token_a = _login(
        client,
        owner_a["user"]["username"],
        password_a,
    )

    payload = _staff_payload("bound_staff")
    payload["restaurant_id"] = owner_b["user"]["restaurant_id"]
    payload["tenant_id"] = owner_b["user"]["tenant_id"]
    response = client.post(
        "/api/staff",
        json=payload,
        headers=_headers(token_a),
    )

    assert response.status_code == 200, response.text
    staff = response.json()
    assert staff["restaurant_id"] == owner_a["user"]["restaurant_id"]
    with TestingSession() as db:
        memberships = (
            db.query(RestaurantMembership)
            .filter(RestaurantMembership.user_id == staff["id"])
            .all()
        )
        assert len(memberships) == 1
        assert memberships[0].restaurant_id == owner_a["user"]["restaurant_id"]
        assert memberships[0].restaurant_id != owner_b["user"]["restaurant_id"]


def test_inactive_manager_cannot_create_staff(staff_client):
    client = staff_client
    owner_data, owner_password = _register_owner(client, "inactive_manager")
    token = _login(
        client,
        owner_data["user"]["username"],
        owner_password,
    )
    with TestingSession() as db:
        manager = db.query(User).filter(User.id == owner_data["user"]["id"]).one()
        manager.is_active = False
        db.commit()

    response = client.post(
        "/api/staff",
        json=_staff_payload("inactive_manager_attempt"),
        headers=_headers(token),
    )
    assert response.status_code == 401


def test_inactive_restaurant_rejects_staff_creation(staff_client):
    client = staff_client
    owner_data, owner_password = _register_owner(client, "inactive_restaurant")
    token = _login(
        client,
        owner_data["user"]["username"],
        owner_password,
    )
    with TestingSession() as db:
        restaurant = (
            db.query(Restaurant)
            .filter(Restaurant.id == owner_data["user"]["restaurant_id"])
            .one()
        )
        restaurant.status = "suspended"
        db.commit()

    response = client.post(
        "/api/staff",
        json=_staff_payload("inactive_restaurant_attempt"),
        headers=_headers(token),
    )
    assert response.status_code == 403
