# Database Role Security Design

## Implemented

- PostgreSQL is configured with three separated roles:
  - `POSTGRES_ADMIN_USER`: database/server administration role.
  - `POSTGRES_MIGRATION_USER`: Alembic schema owner, migration execution only.
  - `POSTGRES_APP_USER`: normal FastAPI runtime role.
- The application role is explicitly created `NOSUPERUSER`, `NOBYPASSRLS`, `NOCREATEDB`, and `NOCREATEROLE`.
- The runtime role receives only `USAGE` on `public`, table `SELECT/INSERT/UPDATE/DELETE`, and required sequence usage. It does not receive migration DDL or table ownership.
- Docker Compose requires `POSTGRES_ADMIN_PASSWORD`, `POSTGRES_APP_PASSWORD`, `POSTGRES_MIGRATION_PASSWORD`, and `SECRET_KEY`; it contains no fallback database password.
- Migration credentials are used only by the migration service.

## SQLite tested

- PostgreSQL role configuration text and migration URL tests pass in SQLite test suites.

## PostgreSQL tested

- Not tested locally: no live PostgreSQL availability was established.

## Remaining risks

- Live role attributes, grants, and RLS behavior require a disposable PostgreSQL 16 database.
- Secrets must still be populated and rotated through the deployment secret manager.
