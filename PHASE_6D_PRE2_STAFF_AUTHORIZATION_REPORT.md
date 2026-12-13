# Phase 6D-PRE2 — Staff Membership Authorization Report

## Outcome

Implemented manager-authorized staff membership creation in migration
`006_manager_staff_memberships`. The API creates the user and membership in
one transaction; on PostgreSQL the membership is created only through the
restricted database function. The SQLite route retains its ORM membership
path for regression testing.

The application role's direct membership INSERT, UPDATE, and DELETE policies
are removed. The function derives tenant and restaurant scope from the signed
transaction context and accepts no caller-supplied tenant or restaurant ID.
Registration remains separate and the SELECT-only authentication lookup was
not expanded.

## Authorization controls implemented

- The API accepts only `manager`, `cashier`, `staff`, and `kitchen` roles.
- Platform super-admin callers are explicitly rejected by the API.
- The database function requires a valid signed context with authentication
  lookup and super-admin modes both false.
- The manager's active user account, active owner/admin membership in the
  selected restaurant, and active restaurant are checked inside the function.
- The target must be an active, verified user in the same tenant and selected
  restaurant, with a matching staff role. Self-membership and elevated roles
  are rejected.
- A unique membership constraint is the final race-safe duplicate guard.
  Duplicate errors abort the request transaction, including the user insert.
- The function is `SECURITY DEFINER`, has a fixed `pg_catalog, pg_temp`
  search path, and is executable by the application role only. Its dedicated
  owner is intended to be `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, and not an
  owner of protected tables.
- The function owner receives scoped SELECT access and membership INSERT
  access; it does not receive membership UPDATE or DELETE privileges.

## Verification

| Area | Result | Evidence |
|---|---|---|
| SQLite regression suite | **PASSED** | `python -m pytest -q`: 85 passed, 21 skipped, 900 warnings |
| PRE2 endpoint and static policy tests | **PASSED** | 13 passed, 15 PostgreSQL-only cases skipped |
| Python syntax | **PASSED** | `py_compile` and Pylance syntax checks on changed Python files |
| Migration head | **PASSED** | `alembic heads` reports `006_manager_staff_memberships (head)` |
| Role bootstrap shell syntax | **NOT RUN** | No `sh` executable is available in this environment |
| PostgreSQL migration/function/RLS execution | **PENDING** | PostgreSQL tests were skipped; no live PostgreSQL database was used |

The earlier Phase 6D-PRE baseline was 72 passed, 6 PostgreSQL-only skipped,
and 806 warnings. The current 21 skips include the existing PostgreSQL-only
checks and the 15 new staff-membership PostgreSQL cases. SQLite tests do not
verify PostgreSQL RLS, grants, function behavior, or migration execution.

## Files changed for PRE2

- `alembic/versions/006_manager_staff_memberships.py`
- `routes/auth_routes.py`
- `docker/postgres/10-create-roles.sh`
- `docker-compose.yml`
- `docker-compose.phase6d-test.yml`
- `.env.example`
- `tests/test_phase6d_pre2_staff_authorization.py`
- `tests/test_phase6d_pre2_postgres_membership.py`
- `tests/test_phase6d_pre2_staff_policy.py`
- `PHASE_6D_PRE2_STAFF_AUTHORIZATION_REPORT.md`
- `STAFF_MEMBERSHIP_PERMISSION_MATRIX.md`
- `STAFF_CREATION_SECURITY_TESTS.md`

Other pre-existing worktree changes were not reverted or included in this
change list.

## Remaining blockers and risks

1. Apply migration 006 to the isolated PostgreSQL 16 test database and verify
   role attributes, grants, policies, RLS/FORCE RLS, function execution,
   atomic rollback, duplicate races, and cross-tenant denial.
2. The authorized-admin path has SQLite endpoint coverage and static database
   authorization checks, but no live PostgreSQL execution has been completed.
3. Signed-context and pooling behavior remain unverified against PostgreSQL.
   The design depends on the application signing key remaining secret; a
   compromised application process or signing key is outside the protection
   boundary of database RLS.
4. The bootstrap shell script could not be syntax-checked because no POSIX
   shell is installed.

No existing application database was contacted, no containers were started,
and no deployment was performed.
