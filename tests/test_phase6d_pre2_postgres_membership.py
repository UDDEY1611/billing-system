import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from config.database import set_pg_auth_lookup, set_pg_tenant_context


@pytest.fixture
def phase6d_staff_session():
    database_url = os.getenv("PHASE6D_APP_DATABASE_URL")
    if not database_url:
        pytest.skip("Set PHASE6D_APP_DATABASE_URL for isolated PostgreSQL 16 checks.")
    if len(os.getenv("RLS_CONTEXT_SIGNING_KEY", "").encode("utf-8")) < 32:
        pytest.skip("Set a 32-byte RLS_CONTEXT_SIGNING_KEY for isolated PostgreSQL checks.")

    url = make_url(database_url)
    if (
        url.get_backend_name() != "postgresql"
        or url.database != "phase6d_verification"
        or url.host not in ("localhost", "127.0.0.1", "::1")
    ):
        raise RuntimeError(
            "Refusing staff-membership tests unless the URL targets the loopback "
            "phase6d_verification database."
        )

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with Session(engine) as db:
            role = db.execute(
                text(
                    """
                    SELECT r.rolsuper, r.rolbypassrls
                    FROM pg_roles r
                    WHERE r.rolname = current_user
                    """
                )
            ).one()
            if role.rolsuper or role.rolbypassrls:
                raise RuntimeError(
                    "PostgreSQL staff tests require a restricted application role."
                )
            function_exists = db.execute(
                text(
                    "SELECT to_regprocedure("
                    "'app_private.create_staff_membership(integer,text)')"
                )
            ).scalar_one()
            if not function_exists:
                raise RuntimeError("Migration 006 is not installed in the disposable database.")
            try:
                yield db
            finally:
                db.rollback()
    finally:
        engine.dispose()


def _register_owner(db: Session, label: str):
    unique = uuid.uuid4().hex[:12]
    set_pg_auth_lookup(db)
    return db.execute(
        text(
            """
            SELECT *
            FROM app_private.register_restaurant_owner(
                :username, :email, :password_hash, :full_name, :phone,
                :restaurant_name, :restaurant_address
            )
            """
        ),
        {
            "username": f"p6d2_{label}_{unique}",
            "email": f"{label}_{unique}@example.test",
            "password_hash": "$argon2id$phase6d-test-hash",
            "full_name": "Phase 6D PRE2 Owner",
            "phone": f"+1666{uuid.uuid4().int % 10000000:07d}",
            "restaurant_name": f"Phase 6D PRE2 {label} {unique}",
            "restaurant_address": None,
        },
    ).mappings().one()


def _set_actor_context(db: Session, actor):
    set_pg_tenant_context(
        db,
        tenant_id=actor["created_tenant_id"],
        restaurant_id=actor["created_restaurant_id"],
        user_id=actor["created_user_id"],
    )


def _create_staff_user(db: Session, actor, role="cashier", active=True):
    _set_actor_context(db, actor)
    unique = uuid.uuid4().hex[:12]
    return db.execute(
        text(
            """
            INSERT INTO public.users (
                tenant_id, restaurant_id, username, hashed_password, role,
                is_active, is_verified, token_version, created_at, updated_at
            )
            VALUES (
                :tenant_id, :restaurant_id, :username, :password_hash, :role,
                :active, true, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
            RETURNING id
            """
        ),
        {
            "tenant_id": actor["created_tenant_id"],
            "restaurant_id": actor["created_restaurant_id"],
            "username": f"p6d2_staff_{unique}",
            "password_hash": "$argon2id$phase6d-test-hash",
            "role": role,
            "active": active,
        },
    ).scalar_one()


def _create_membership(db: Session, user_id: int, role: str):
    return db.execute(
        text(
            "SELECT app_private.create_staff_membership(:user_id, :role)"
        ),
        {"user_id": user_id, "role": role},
    ).scalar_one()


def test_owner_can_create_staff_membership_in_selected_restaurant(
    phase6d_staff_session,
):
    db = phase6d_staff_session
    owner = _register_owner(db, "owner_success")
    staff_id = _create_staff_user(db, owner, "manager")
    _set_actor_context(db, owner)

    membership_id = _create_membership(db, staff_id, "manager")
    assert membership_id > 0

    set_pg_tenant_context(
        db,
        tenant_id=owner["created_tenant_id"],
        restaurant_id=owner["created_restaurant_id"],
        user_id=staff_id,
    )
    row = db.execute(
        text(
            """
            SELECT user_id, restaurant_id, tenant_id, role, is_active
            FROM public.restaurant_memberships
            WHERE id = :membership_id
            """
        ),
        {"membership_id": membership_id},
    ).one()
    assert row.user_id == staff_id
    assert row.restaurant_id == owner["created_restaurant_id"]
    assert row.tenant_id == owner["created_tenant_id"]
    assert row.role == "manager"
    assert row.is_active is True


def test_staff_cannot_create_memberships_for_other_users(phase6d_staff_session):
    db = phase6d_staff_session
    owner = _register_owner(db, "staff_denied")
    existing_staff_id = _create_staff_user(db, owner)
    target_staff_id = _create_staff_user(db, owner)
    _set_actor_context(db, owner)
    _create_membership(db, existing_staff_id, "cashier")

    set_pg_tenant_context(
        db,
        tenant_id=owner["created_tenant_id"],
        restaurant_id=owner["created_restaurant_id"],
        user_id=existing_staff_id,
    )
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            _create_membership(db, target_staff_id, "cashier")


def test_manager_cannot_create_a_membership_for_self(phase6d_staff_session):
    db = phase6d_staff_session
    owner = _register_owner(db, "self_membership")
    _set_actor_context(db, owner)

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            _create_membership(db, owner["created_user_id"], "cashier")


@pytest.mark.parametrize("role", ["owner", "admin", "super_admin", "superadmin"])
def test_staff_function_rejects_elevated_roles(phase6d_staff_session, role):
    db = phase6d_staff_session
    owner = _register_owner(db, f"role_{role}")
    staff_id = _create_staff_user(db, owner)
    _set_actor_context(db, owner)

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            _create_membership(db, staff_id, role)


def test_manager_cannot_assign_membership_in_another_restaurant(
    phase6d_staff_session,
):
    db = phase6d_staff_session
    owner_a = _register_owner(db, "cross_a")
    owner_b = _register_owner(db, "cross_b")
    target_id = _create_staff_user(db, owner_b)
    _set_actor_context(db, owner_a)

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            _create_membership(db, target_id, "cashier")


def test_duplicate_staff_membership_is_rejected(phase6d_staff_session):
    db = phase6d_staff_session
    owner = _register_owner(db, "duplicate")
    staff_id = _create_staff_user(db, owner)
    _set_actor_context(db, owner)
    _create_membership(db, staff_id, "cashier")

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            _create_membership(db, staff_id, "cashier")


def test_inactive_manager_cannot_create_staff_membership(phase6d_staff_session):
    db = phase6d_staff_session
    owner = _register_owner(db, "inactive_manager")
    staff_id = _create_staff_user(db, owner)
    _set_actor_context(db, owner)
    db.execute(
        text("UPDATE public.users SET is_active = false WHERE id = :user_id"),
        {"user_id": owner["created_user_id"]},
    )

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            _create_membership(db, staff_id, "cashier")


def test_inactive_restaurant_rejects_staff_membership(phase6d_staff_session):
    db = phase6d_staff_session
    owner = _register_owner(db, "inactive_restaurant")
    staff_id = _create_staff_user(db, owner)
    _set_actor_context(db, owner)
    db.execute(
        text("UPDATE public.restaurant SET status = 'suspended' WHERE id = :id"),
        {"id": owner["created_restaurant_id"]},
    )

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            _create_membership(db, staff_id, "cashier")


def test_inactive_target_account_cannot_receive_membership(phase6d_staff_session):
    db = phase6d_staff_session
    owner = _register_owner(db, "inactive_target")
    staff_id = _create_staff_user(db, owner, active=False)
    _set_actor_context(db, owner)

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            _create_membership(db, staff_id, "cashier")


def test_application_role_cannot_insert_membership_directly(
    phase6d_staff_session,
):
    db = phase6d_staff_session
    owner = _register_owner(db, "direct_insert")
    staff_id = _create_staff_user(db, owner)
    _set_actor_context(db, owner)

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(
                text(
                    """
                    INSERT INTO public.restaurant_memberships
                        (user_id, restaurant_id, tenant_id, role, is_active, created_at)
                    VALUES
                        (:user_id, :restaurant_id, :tenant_id, 'cashier', true, CURRENT_TIMESTAMP)
                    """
                ),
                {
                    "user_id": staff_id,
                    "restaurant_id": owner["created_restaurant_id"],
                    "tenant_id": owner["created_tenant_id"],
                },
            )


@pytest.mark.parametrize("operation", ["UPDATE", "DELETE"])
def test_application_role_cannot_modify_membership_directly(
    phase6d_staff_session, operation
):
    db = phase6d_staff_session
    owner = _register_owner(db, f"direct_{operation.lower()}")
    staff_id = _create_staff_user(db, owner)
    _set_actor_context(db, owner)
    membership_id = _create_membership(db, staff_id, "cashier")

    statement = (
        "UPDATE public.restaurant_memberships SET role = 'staff' WHERE id = :id"
        if operation == "UPDATE"
        else "DELETE FROM public.restaurant_memberships WHERE id = :id"
    )
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(text(statement), {"id": membership_id})
