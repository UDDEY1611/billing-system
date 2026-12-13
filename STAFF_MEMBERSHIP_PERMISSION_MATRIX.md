# Staff Membership Permission Matrix

This matrix describes the intended PRE2 behavior. PostgreSQL-specific
permissions and policies are implemented in migration 006 but still require
live PostgreSQL verification.

| Principal / operation | Create staff account through API | Create membership in selected restaurant | Assign owner/admin/super-admin | Cross-restaurant membership | Direct membership INSERT / UPDATE / DELETE |
|---|---:|---:|---:|---:|---:|
| Active restaurant owner with active owner membership | Allowed | Allowed for `manager`, `cashier`, `staff`, `kitchen` | Denied | Denied | Denied |
| Active restaurant admin with active admin membership | Allowed | Allowed for `manager`, `cashier`, `staff`, `kitchen` | Denied | Denied | Denied |
| Manager, cashier, staff, or kitchen user | Denied | Denied | Denied | Denied | Denied |
| Inactive owner/admin or inactive membership | Denied | Denied | Denied | Denied | Denied |
| Owner/admin of an inactive restaurant | Denied | Denied | Denied | Denied | Denied |
| Platform super-admin | Denied by staff endpoint | Denied by function context requirements | Denied | Denied | Denied |
| Unauthenticated or invalid-context caller | Denied | Denied | Denied | Denied | Denied |
| Application database role using direct membership DML | N/A | Only through the authorized function | Denied | Denied | Denied by removal of app-role write policies |
| Dedicated staff-membership function owner | N/A | INSERT only under scoped RLS policy | Denied | Denied | No UPDATE/DELETE grant |
| Migration role | N/A | Migration maintenance only | N/A | N/A | Can assume the restricted function-owner role for migrations |

## Scope derivation

The PostgreSQL function accepts only the new user ID and requested staff role.
It derives tenant, restaurant, and acting user from the signed transaction
context; the API request body cannot choose another restaurant. The function
checks the actor's current membership in that selected restaurant, the target
user's tenant and restaurant, account state, role, and duplicate membership.

Registration is performed through its separate registration function.
Authentication lookup remains SELECT-only and is not an alternate write path.

## PostgreSQL verification status

The matrix is based on code and migration inspection plus SQLite endpoint
tests. It is not evidence that PostgreSQL policies or function-owner grants
have executed successfully. All live PostgreSQL checks remain pending.
