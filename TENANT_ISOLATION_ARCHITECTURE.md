# Tenant Isolation Architecture

## Implemented

Tenant-owned application tables carry `tenant_id` and, where applicable, `restaurant_id`. Membership authorization is stored in `restaurant_memberships`.

PostgreSQL policies apply tenant matching plus membership evidence for normal users. Super-admin access is a server-derived role, not a client-supplied role.

Tenant context is set transaction-locally using PostgreSQL `set_config(..., true)` and cleared at session close.

Tenant-owned modules include products/menu items, categories, customers, dining tables, taxes, inventory, stock movements, recipes, suppliers, purchases, expenses, orders, order items, bills, payments, audit logs, restaurant subscriptions, and AI/report inputs exposed by existing services.

Global/recovery tables such as revoked JWTs are not treated as tenant records and are documented separately.

Redis currently has no application tenant cache implementation; tenant-specific filesystem/device configuration remains keyed or separated by `tenant_id` in existing code.

## SQLite tested

The focused SQLite suite verifies membership selection and tenant filtering for reads, updates, and deletes.

## PostgreSQL tested

PENDING. A live database is required for RLS read/write/delete policy verification.

## Remaining risks

- Existing direct SQL/raw service queries must retain tenant filters.
- Any future background job must call `tenant_transaction()` and resolve membership.
