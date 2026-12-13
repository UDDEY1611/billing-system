# Database Transaction Security

## Implemented

- FastAPI sessions are closed after each dependency use.
- PostgreSQL GUC context is set transaction-locally.
- `tenant_transaction()` commits or rolls back and clears context in `finally`.
- `get_db()` clears tenant GUCs before closing and returning a pooled connection.
- PostgreSQL context failures are not silently suppressed.
- Registration commits preserve owner, restaurant, subscription, and membership together.

## Background jobs

Background jobs must:

1. authenticate or receive an authorized service identity;
2. validate an active membership;
3. use `tenant_transaction(db, tenant_id, restaurant_id, user_id)`;
4. never accept tenant context solely from queue payload.

## Redis

Any tenant-keyed Redis cache must use `tenant_id` or `restaurant_id` in key names. Existing Redis usage is shared infrastructure/rate limiting and does not currently hold tenant POS records.

## SQLite tested

Session behavior and transaction helper code receive focused SQLite tests.

## PostgreSQL tested

PENDING: pooled connection reuse and rollback context reset require a live PostgreSQL database.
