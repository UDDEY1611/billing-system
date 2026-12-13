# PostgreSQL RLS Policy Design

## Implemented

For each tenant-owned table, migration `003_tenant_security_hardening` creates:

- `ENABLE ROW LEVEL SECURITY`
- `FORCE ROW LEVEL SECURITY`
- separate `SELECT`, `INSERT`, `UPDATE`, and `DELETE` policies

Normal access requires both tenant match and an active `restaurant_memberships` row matching the current user and restaurant. Super-admin access is derived by application-validated role context.

Public auth bootstrap is limited to `users` and `restaurant` for login/registration. This is a narrow compatibility exception, not browser-controlled authorization.

## Global authentication tables

- `users`: visible through public auth lookup only during application authentication or to the user's tenant context.
- `restaurant_memberships`: server-managed; normal application access is constrained by membership context.
- `revoked_tokens`: JWT revocation global/cache-like state, not restaurant-owned POS data.

## SQLite tested

The migration and tenant test suite pass on SQLite where RLS is not supported.

## PostgreSQL tested

PENDING.

## Remaining risks

- Live policies must be tested using separate owners, migration roles, application roles, and pooled connections.
- Direct table owner queries bypass FORCE only for table owners; the migration role should not perform normal application operations.
