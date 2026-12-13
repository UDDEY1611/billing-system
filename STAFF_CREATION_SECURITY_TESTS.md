# Staff Creation Security Tests

## Executed tests

### SQLite/API

The tests in `tests/test_phase6d_pre2_staff_authorization.py` cover:

- Owner creates a staff membership.
- Active admin creates a staff membership.
- Staff cannot create staff or owner accounts.
- Owner/admin cannot assign `owner`, `admin`, `super_admin`, or `superadmin`.
- Request-supplied foreign restaurant and tenant IDs do not change the selected
  restaurant.
- Inactive managers and inactive restaurants cannot create staff.

The PRE2 focused suite, including static migration checks, completed with
**13 passed, 15 skipped, 95 warnings**. The skips are PostgreSQL-only tests.

### Full regression

`python -m pytest -q` completed with **85 passed, 21 skipped, 900 warnings**.
The 21 skipped tests include the existing PostgreSQL-only tests and the new
PRE2 integration cases. No failing SQLite tests remain in this run.

Python compilation and Pylance syntax checks passed for the changed Python
files. `alembic heads` reports `006_manager_staff_memberships (head)`.

## PostgreSQL integration cases prepared, not executed

`tests/test_phase6d_pre2_postgres_membership.py` requires an explicitly
configured loopback PostgreSQL URL whose database is exactly
`phase6d_verification`, plus the RLS signing key. It refuses other hosts,
database names, superuser roles, and `BYPASSRLS` roles.

Its 15 PostgreSQL-only cases cover:

1. Owner creates a staff membership in the selected restaurant.
2. A staff actor cannot create a membership for another user.
3. A manager cannot create a membership for themself.
4. Elevated roles (`owner`, `admin`, `super_admin`, `superadmin`) are rejected.
5. A target in another restaurant cannot be added.
6. Duplicate membership is rejected.
7. An inactive manager is rejected.
8. An inactive restaurant is rejected.
9. An inactive target account is rejected.
10. Direct membership INSERT by the application role is rejected.
11. Direct membership UPDATE by the application role is rejected.
12. Direct membership DELETE by the application role is rejected.

The elevated-role case is parametrized into four cases, making 15 total.
Because no live PostgreSQL database was available, all 15 were **skipped**.
Their RLS, grants, SQLSTATE behavior, transaction atomicity, and function
execution results are **PENDING**, not passed.

## Not verified

- PostgreSQL 16 migration 006 execution and repeatability.
- Owner/admin function execution under the dedicated function-owner role.
- PostgreSQL direct INSERT/UPDATE/DELETE denial and forced RLS behavior.
- Concurrent duplicate membership attempts.
- PostgreSQL pool reuse, rollback context clearing, and signed-context replay.
- The role bootstrap shell script syntax (`sh` is unavailable).

SQLite results are regression evidence only; they do not substitute for
PostgreSQL security verification.
