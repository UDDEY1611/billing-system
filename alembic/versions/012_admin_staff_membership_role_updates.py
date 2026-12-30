"""Allow scoped admin staff role updates through a protected function.

Revision ID: 012_admin_staff_role_updates
Revises: 011_menu_images_deleted
"""

import os
import re

from alembic import op
import sqlalchemy as sa

revision = "012_admin_staff_role_updates"
down_revision = "011_menu_images_deleted"
branch_labels = None
depends_on = None


FUNCTION_SQL = r"""
CREATE OR REPLACE FUNCTION app_private.update_staff_membership_role(
    p_user_id integer,
    p_role text
)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
DECLARE
    v_tenant_id text := COALESCE(current_setting('app.current_tenant_id', true), '');
    v_restaurant_id text := COALESCE(current_setting('app.current_restaurant_id', true), '');
    v_actor_id text := COALESCE(current_setting('app.current_user_id', true), '');
    v_membership_id integer;
BEGIN
    IF NOT app_private.rls_context_is_valid()
       OR current_setting('app.auth_lookup', true) IS DISTINCT FROM 'false'
       OR current_setting('app.is_super_admin', true) IS DISTINCT FROM 'false'
       OR v_tenant_id = ''
       OR v_restaurant_id !~ '^[0-9]+$'
       OR v_actor_id !~ '^[0-9]+$' THEN
        RAISE EXCEPTION 'A valid signed restaurant context is required'
            USING ERRCODE = '42501';
    END IF;

    IF p_user_id IS NULL OR p_user_id <= 0
       OR p_role IS NULL OR p_role <> lower(btrim(p_role))
       OR p_role NOT IN ('manager', 'cashier', 'staff', 'kitchen')
       OR p_user_id = v_actor_id::integer THEN
        RAISE EXCEPTION 'Invalid staff role update arguments'
            USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.users actor
        JOIN public.restaurant_memberships actor_membership
          ON actor_membership.user_id = actor.id
         AND actor_membership.tenant_id = actor.tenant_id
        JOIN public.restaurant restaurant
          ON restaurant.id = actor_membership.restaurant_id
         AND restaurant.tenant_id = actor_membership.tenant_id
        WHERE actor.id = v_actor_id::integer
          AND actor.tenant_id = v_tenant_id
          AND actor.is_active = true
          AND lower(actor.role) IN ('owner', 'admin')
          AND lower(actor_membership.role) IN ('owner', 'admin')
          AND actor_membership.restaurant_id::text = v_restaurant_id
          AND actor_membership.is_active = true
          AND lower(restaurant.status) = 'active'
    ) THEN
        RAISE EXCEPTION 'An active restaurant owner or admin membership is required'
            USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.users target
        WHERE target.id = p_user_id
          AND target.tenant_id = v_tenant_id
          AND target.restaurant_id::text = v_restaurant_id
          AND lower(target.role) IN ('manager', 'cashier', 'staff', 'kitchen')
    ) THEN
        RAISE EXCEPTION 'The target is not an eligible staff account'
            USING ERRCODE = '42501';
    END IF;

    UPDATE public.restaurant_memberships
       SET role = p_role
     WHERE user_id = p_user_id
       AND tenant_id = v_tenant_id
       AND restaurant_id::text = v_restaurant_id
       AND is_active = true
    RETURNING id INTO v_membership_id;

    IF v_membership_id IS NULL THEN
        RAISE EXCEPTION 'No active staff membership exists for this restaurant'
            USING ERRCODE = '42501';
    END IF;
    RETURN v_membership_id;
END
$function$;
"""


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    app_role = os.getenv("POSTGRES_APP_USER", "uh_pos_app")
    owner_role = os.getenv("POSTGRES_STAFF_MEMBERSHIP_OWNER", "uh_pos_staff_membership_owner")
    security_owner = os.getenv("POSTGRES_SECURITY_OWNER", "uh_pos_security_owner")
    for role_name in (app_role, owner_role, security_owner):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", role_name):
            raise RuntimeError("PostgreSQL role names must use only letters, digits, and underscores.")

    op.execute(f'SET ROLE "{security_owner}"')
    op.execute(f'GRANT USAGE, CREATE ON SCHEMA app_private TO "{owner_role}"')
    op.execute(f'GRANT EXECUTE ON FUNCTION app_private.rls_context_is_valid() TO "{owner_role}"')
    op.execute("RESET ROLE")

    op.execute(f'SET ROLE "{owner_role}"')
    op.execute(sa.text(FUNCTION_SQL))
    op.execute(
        "REVOKE ALL ON FUNCTION app_private.update_staff_membership_role(integer, text) FROM PUBLIC"
    )
    op.execute(
        f'GRANT EXECUTE ON FUNCTION app_private.update_staff_membership_role(integer, text) TO "{app_role}"'
    )
    op.execute("RESET ROLE")

    # The migration role owns the membership table; keep policy and table
    # grants in that role while the function itself remains membership-owner.
    op.execute(
        f'GRANT UPDATE (role) ON public.restaurant_memberships TO "{owner_role}"'
    )
    op.execute(sa.text(f"""
        CREATE POLICY staff_membership_update_memberships
        ON public.restaurant_memberships FOR UPDATE TO "{owner_role}"
        USING (
            app_private.rls_context_is_valid()
            AND current_setting('app.auth_lookup', true) = 'false'
            AND current_setting('app.is_super_admin', true) = 'false'
            AND tenant_id = current_setting('app.current_tenant_id', true)
            AND restaurant_id::text = current_setting('app.current_restaurant_id', true)
        )
        WITH CHECK (
            app_private.rls_context_is_valid()
            AND current_setting('app.auth_lookup', true) = 'false'
            AND current_setting('app.is_super_admin', true) = 'false'
            AND tenant_id = current_setting('app.current_tenant_id', true)
            AND restaurant_id::text = current_setting('app.current_restaurant_id', true)
            AND role IN ('manager', 'cashier', 'staff', 'kitchen')
        )
    """))

    op.execute(f'SET ROLE "{security_owner}"')
    op.execute(f'REVOKE CREATE ON SCHEMA app_private FROM "{owner_role}"')
    op.execute("RESET ROLE")


def downgrade():
    raise RuntimeError("Revision 012 is forward-only to preserve staff role access controls.")
