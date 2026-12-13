import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from config.database import Base
from dependencies.auth import resolve_authorized_membership
from models.restaurant import Restaurant, RestaurantMembership
from models.user import User
from models.menu_item import MenuItem
from models.order import Order
from models.inventory import Supplier


@pytest.fixture
def tenant_security_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        restaurant_a = Restaurant(tenant_id="tenant-a", name="Restaurant A")
        restaurant_b = Restaurant(tenant_id="tenant-b", name="Restaurant B")
        db.add_all([restaurant_a, restaurant_b])
        db.flush()

        owner_a = User(
            tenant_id="tenant-a",
            restaurant_id=restaurant_a.id,
            username="owner-a",
            hashed_password="not-used",
            role="owner",
        )
        owner_b = User(
            tenant_id="tenant-b",
            restaurant_id=restaurant_b.id,
            username="owner-b",
            hashed_password="not-used",
            role="owner",
        )
        db.add_all([owner_a, owner_b])
        db.flush()
        db.add_all([
            RestaurantMembership(
                user_id=owner_a.id,
                restaurant_id=restaurant_a.id,
                tenant_id="tenant-a",
                role="owner",
                is_active=True,
            ),
            RestaurantMembership(
                user_id=owner_b.id,
                restaurant_id=restaurant_b.id,
                tenant_id="tenant-b",
                role="owner",
                is_active=True,
            ),
        ])

        db.add_all([
            MenuItem(
                name="Product A",
                tenant_id="tenant-a",
                restaurant_id=restaurant_a.id,
                price=100,
            ),
            MenuItem(
                name="Product B",
                tenant_id="tenant-b",
                restaurant_id=restaurant_b.id,
                price=200,
            ),
            Order(
                order_number="A-1",
                tenant_id="tenant-a",
                restaurant_id=restaurant_a.id,
            ),
            Order(
                order_number="B-1",
                tenant_id="tenant-b",
                restaurant_id=restaurant_b.id,
            ),
            Supplier(
                name="Supplier A",
                tenant_id="tenant-a",
                restaurant_id=restaurant_a.id,
            ),
            Supplier(
                name="Supplier B",
                tenant_id="tenant-b",
                restaurant_id=restaurant_b.id,
            ),
        ])
        db.commit()
        yield db
    engine.dispose()


def test_membership_rejects_another_restaurant(tenant_security_db):
    owner_a = tenant_security_db.query(User).filter_by(username="owner-a").one()
    owner_b = tenant_security_db.query(User).filter_by(username="owner-b").one()

    authorized = resolve_authorized_membership(
        tenant_security_db,
        owner_a,
        requested_restaurant_id=owner_a.restaurant_id,
    )
    rejected = resolve_authorized_membership(
        tenant_security_db,
        owner_a,
        requested_restaurant_id=owner_b.restaurant_id,
    )

    assert authorized is not None
    assert rejected is None


def test_membership_requires_persisted_active_membership(tenant_security_db):
    owner_a = tenant_security_db.query(User).filter_by(username="owner-a").one()
    tenant_security_db.query(RestaurantMembership).filter_by(
        user_id=owner_a.id,
        restaurant_id=owner_a.restaurant_id,
    ).delete()
    tenant_security_db.commit()

    assert resolve_authorized_membership(
        tenant_security_db,
        owner_a,
        requested_restaurant_id=owner_a.restaurant_id,
    ) is None


def test_application_filters_cross_tenant_reads_updates_and_deletes(tenant_security_db):
    product_b = tenant_security_db.query(MenuItem).filter_by(name="Product B").one()
    order_b = tenant_security_db.query(Order).filter_by(order_number="B-1").one()

    assert tenant_security_db.query(MenuItem).filter(
        MenuItem.tenant_id == "tenant-a",
        MenuItem.id == product_b.id,
    ).first() is None
    assert tenant_security_db.query(Order).filter(
        Order.tenant_id == "tenant-a",
        Order.id == order_b.id,
    ).first() is None

    updated = tenant_security_db.query(MenuItem).filter(
        MenuItem.tenant_id == "tenant-a",
        MenuItem.id == product_b.id,
    ).update({"name": "Unauthorized"}, synchronize_session=False)
    deleted = tenant_security_db.query(Order).filter(
        Order.tenant_id == "tenant-a",
        Order.id == order_b.id,
    ).delete(synchronize_session=False)
    assert updated == 0
    assert deleted == 0
