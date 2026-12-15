"""Validate access required by the signed RLS context verifier.

Revision ID: 007_rls_verifier_extensions_usage
Revises: 006_manager_staff_memberships
"""

import os
import re

from alembic import op
import sqlalchemy as sa

revision = "007_rls_verifier_extensions_usage"
down_revision = "006_manager_staff_memberships"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    security_owner = os.getenv(
        "POSTGRES_SECURITY_OWNER", "uh_pos_security_owner"
    )
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", security_owner):
        raise RuntimeError("The security-owner role name is invalid.")

    can_verify_rls_context = bind.execute(
        sa.text(
            """
            SELECT pg_catalog.has_schema_privilege(
                       :role, n.nspname, 'USAGE'
                   )
               AND pg_catalog.has_function_privilege(
                       :role, p.oid, 'EXECUTE'
                   )
              FROM pg_catalog.pg_proc AS p
              JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
             WHERE n.nspname = 'extensions'
               AND p.proname = 'hmac'
               AND pg_catalog.pg_get_function_identity_arguments(p.oid) =
                   'bytea, bytea, text'
            """
        ),
        {"role": security_owner},
    ).scalar_one_or_none()
    if not can_verify_rls_context:
        raise RuntimeError(
            "The RLS security-owner role must be granted USAGE on Supabase's "
            "extensions schema and EXECUTE on extensions.hmac(bytea, bytea, text). "
            "Run as the extensions schema owner: GRANT USAGE ON SCHEMA extensions "
            f'TO "{security_owner}";'
        )


def downgrade():
    raise RuntimeError(
        "Revision 007 is forward-only; revoking extension access would break RLS verification."
    )
