import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from config.database import (
    clear_pg_tenant_context,
    set_pg_auth_lookup,
    set_pg_tenant_context,
)


@pytest.fixture
def phase6d_session():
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
            "Refusing PostgreSQL security tests unless the URL targets the loopback "
            "phase6d_verification database."
        )

    engine = create_engine(database_url, pool_pre_ping=True)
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
            raise RuntimeError("PostgreSQL RLS tests require a restricted application role.")
        if not db.execute(
            text(
                "SELECT to_regprocedure("
                "'app_private.register_restaurant_owner(text,text,text,text,text,text,text)')"
            )
        ).scalar_one():
            raise RuntimeError("Migration 005 is not installed in the disposable test database.")
        try:
            yield db
        finally:
            db.rollback()
    engine.dispose()


def _register(db: Session, label: str):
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
            "username": f"p6d_{label}_{unique}",
            "email": f"{label}_{unique}@example.test",
            "password_hash": "$argon2id$phase6d-test-hash",
            "full_name": "Phase 6D Test Owner",
            "phone": f"+1555{unique[:7]}",
            "restaurant_name": f"Phase 6D {label} {unique}",
            "restaurant_address": None,
        },
    ).mappings().one()


def _as_tenant(db: Session, owner):
    set_pg_tenant_context(
        db,
        tenant_id=owner["created_tenant_id"],
        restaurant_id=owner["created_restaurant_id"],
        user_id=owner["created_user_id"],
    )


def test_valid_registration_creates_related_records_atomically(phase6d_session):
    db = phase6d_session
    owner = _register(db, "valid")
    _as_tenant(db, owner)
    counts = db.execute(
        text(
            """
            SELECT
                (SELECT count(*) FROM public.users WHERE id = :user_id) AS users,
                (SELECT count(*) FROM public.restaurant WHERE id = :restaurant_id) AS restaurants,
                (SELECT count(*) FROM public.restaurant_memberships WHERE user_id = :user_id) AS memberships,
                (SELECT count(*) FROM public.restaurant_subscriptions WHERE restaurant_id = :restaurant_id) AS subscriptions
            """
        ),
        {
            "user_id": owner["created_user_id"],
            "restaurant_id": owner["created_restaurant_id"],
        },
    ).one()
    assert tuple(counts) == (1, 1, 1, 1)


def test_auth_lookup_reads_user_but_cannot_update_or_insert(phase6d_session):
    db = phase6d_session
    owner = _register(db, "lookup")
    assert db.execute(
        text("SELECT id FROM public.users WHERE id = :user_id"),
        {"user_id": owner["created_user_id"]},
    ).scalar_one() == owner["created_user_id"]

    with db.begin_nested():
        assert db.execute(
            text("UPDATE public.users SET is_active = false WHERE id = :user_id"),
            {"user_id": owner["created_user_id"]},
        ).rowcount == 0
        assert db.execute(
            text("UPDATE public.restaurant SET name = 'forged' WHERE id = :restaurant_id"),
            {"restaurant_id": owner["created_restaurant_id"]},
        ).rowcount == 0

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(
                text(
                    """
                    INSERT INTO public.users
                        (id, tenant_id, restaurant_id, username, hashed_password,
                         role, is_active, is_verified, token_version)
                    VALUES (:id, :tenant_id, :restaurant_id, :username, 'hash',
                            'owner', true, false, 1)
                    """
                ),
                {
                    "id": 2000000000 + int(uuid.uuid4().hex[:8], 16) % 100000000,
                    "tenant_id": owner["created_tenant_id"],
                    "restaurant_id": owner["created_restaurant_id"],
                    "username": f"forged_{uuid.uuid4().hex[:12]}",
                },
            )


def test_auth_lookup_cannot_create_or_modify_memberships(phase6d_session):
    db = phase6d_session
    owner = _register(db, "membership")
    _as_tenant(db, owner)
    staff_id = 2000000000 + int(uuid.uuid4().hex[:8], 16) % 100000000
    db.execute(
        text(
            """
            INSERT INTO public.users
                (id, tenant_id, restaurant_id, username, hashed_password,
                 role, is_active, is_verified, token_version)
            VALUES (:id, :tenant_id, :restaurant_id, :username, 'hash',
                    'cashier', true, true, 1)
            """
        ),
        {
            "id": staff_id,
            "tenant_id": owner["created_tenant_id"],
            "restaurant_id": owner["created_restaurant_id"],
            "username": f"staff_{uuid.uuid4().hex[:12]}",
        },
    )
    set_pg_auth_lookup(db)

    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(
                text(
                    """
                    INSERT INTO public.restaurant_memberships
                        (id, user_id, restaurant_id, tenant_id, role, is_active)
                    VALUES (:id, :user_id, :restaurant_id, :tenant_id, 'owner', true)
                    """
                ),
                {
                    "id": 2000000000 + int(uuid.uuid4().hex[:8], 16) % 100000000,
                    "user_id": staff_id,
                    "restaurant_id": owner["created_restaurant_id"],
                    "tenant_id": owner["created_tenant_id"],
                },
            )

    with db.begin_nested():
        assert db.execute(
            text(
                """
                UPDATE public.restaurant_memberships
                SET role = 'super_admin'
                WHERE user_id = :user_id
                """
            ),
            {"user_id": owner["created_user_id"]},
        ).rowcount == 0


def test_tenant_context_cannot_read_or_modify_another_tenant(phase6d_session):
    db = phase6d_session
    owner_a = _register(db, "tenant_a")
    owner_b = _register(db, "tenant_b")
    _as_tenant(db, owner_a)

    assert db.execute(
        text("SELECT count(*) FROM public.users WHERE id = :user_id"),
        {"user_id": owner_b["created_user_id"]},
    ).scalar_one() == 0
    assert db.execute(
        text("SELECT count(*) FROM public.restaurant WHERE id = :restaurant_id"),
        {"restaurant_id": owner_b["created_restaurant_id"]},
    ).scalar_one() == 0
    assert db.execute(
        text("SELECT count(*) FROM public.restaurant_memberships WHERE user_id = :user_id"),
        {"user_id": owner_b["created_user_id"]},
    ).scalar_one() == 0
    assert db.execute(
        text(
            "UPDATE public.restaurant SET name = 'forged' "
            "WHERE id = :restaurant_id"
        ),
        {"restaurant_id": owner_b["created_restaurant_id"]},
    ).rowcount == 0


def test_signed_super_admin_and_forged_super_admin_context(phase6d_session):
    db = phase6d_session
    owner = _register(db, "superadmin")
    set_pg_tenant_context(
        db,
        tenant_id="platform",
        user_id=999999,
        is_super_admin=True,
    )
    assert db.execute(text("SELECT count(*) FROM public.users")).scalar_one() >= 1

    db.execute(
        text(
            """
            SELECT set_config('app.context_xid', txid_current()::text, true),
                   set_config('app.context_signature', repeat('0', 64), true),
                   set_config('app.current_tenant_id', :tenant_id, true),
                   set_config('app.current_restaurant_id', :restaurant_id, true),
                   set_config('app.current_user_id', :user_id, true),
                   set_config('app.is_super_admin', 'true', true),
                   set_config('app.auth_lookup', 'false', true)
            """
        ),
        {
            "tenant_id": owner["created_tenant_id"],
            "restaurant_id": str(owner["created_restaurant_id"]),
            "user_id": str(owner["created_user_id"]),
        },
    )
    assert db.execute(text("SELECT count(*) FROM public.users")).scalar_one() == 0


def test_missing_or_invalid_auth_context_fails_closed(phase6d_session):
    db = phase6d_session
    _register(db, "context")
    clear_pg_tenant_context(db)
    assert db.execute(text("SELECT count(*) FROM public.users")).scalar_one() == 0

    db.execute(
        text(
            """
            SELECT set_config('app.context_xid', txid_current()::text, true),
                   set_config('app.context_signature', repeat('f', 64), true),
                   set_config('app.current_tenant_id', '', true),
                   set_config('app.current_restaurant_id', '', true),
                   set_config('app.current_user_id', '', true),
                   set_config('app.is_super_admin', 'false', true),
                   set_config('app.auth_lookup', 'true', true)
            """
        )
    )
    assert db.execute(text("SELECT count(*) FROM public.users")).scalar_one() == 0
