# Phase 6A Remediation Report

## Implemented

- PostgreSQL role separation and Docker environment-variable configuration.
- Migration-only and runtime database roles.
- Server-side restaurant membership model and backfill migration.
- Auth login/refresh membership validation and multi-restaurant selection support.
- Transaction-local PostgreSQL tenant context and pool-close cleanup.
- RLS enable/force and CRUD policy migration preparation.
- Composite unique constraints and same-tenant PostgreSQL foreign-key migration preparation.
- Target database verification script.
- Phase 6A SQLite security tests.

## SQLite tested

Focused auth, multi-tenancy, migration configuration, and membership tests pass.
The full Alembic chain (`001` through `003`) completed on a disposable SQLite database.

## PostgreSQL tested

PENDING — no live PostgreSQL test database was available in this environment.

## Not tested

- Actual PostgreSQL role attributes and grant enforcement.
- Live RLS CRUD behavior.
- Live composite-FK rejection and migration backfill.
- PgBouncer/SQLAlchemy pool context leakage.
- Redis tenant cache isolation beyond existing key usage.

## Remaining risks

- Existing records with orphaned or mismatched tenant relationships may block migration constraints.
- Public auth bootstrap remains a trust exception that must be kept narrow and application-controlled.
- Deployment must use migration credentials only for migration jobs and environment secrets for all passwords.

## Migration safety

Run `python scripts/verify_migration_target.py` before migration. Inspect the database name and role. Production requires `ALLOW_ACTIVE_DATABASE_MIGRATION=true` only after explicit review. Migration `003_tenant_security_hardening` is additive and preserves existing data.

## Phase 6C follow-up

Phase 6C adds signed transaction-bound PostgreSQL RLS context, auth-bootstrap ordering, and a forward-only migration 004 to replace the earlier caller-settable-GUC trust model. It also corrects the nullable composite-FK delete action. These changes have passed the SQLite regression suite and static Python checks only; PostgreSQL migration execution and live RLS verification remain pending. Do not apply migration 004 to an existing database until its data preflight and lock/constraint impact have been reviewed in the disposable PostgreSQL environment.
