# Authentication and RLS Compatibility

## Secure sequence

1. Public authentication code establishes only a short-lived `app.auth_lookup` bootstrap flag.
2. Credentials are loaded and validated with `User.is_active` and token-version checks.
3. `RestaurantMembership` records authorize the user's restaurant and tenant access.
4. The selected restaurant is accepted only if server-side membership exists.
5. `app.current_tenant_id`, `app.current_restaurant_id`, and `app.current_user_id` are set for the transaction.
6. Tenant operations execute using the server-validated context.
7. Transaction commit/rollback and session close clear PostgreSQL context.

## Implemented

- Public owner registration creates a new restaurant and an owner membership.
- Staff provisioning creates a membership.
- Login and refresh validate membership rather than accepting a browser-supplied tenant as identity.
- Users with multiple memberships are supported; selection uses an authorized membership.
- `get_db()` clears PostgreSQL GUC state before pool reuse.
- Registration, login, refresh, verification, forgot-password, and reset-password use explicit authentication bootstrap handling.

## Trust boundary

The PostgreSQL GUCs are RLS defense in depth, not identity proof. The FastAPI process authenticates the JWT/password, loads the database user, and validates membership. Only then may it set tenant GUCs. Browser values are never authorization evidence.

SQL injection or application-code bugs that set `app.auth_lookup=true` or tenant GUCs could weaken RLS. The application role is non-superuser/non-bypass-rls and does not own protected tables. SQL is parameterized and tenant IDs are validated before context.

## Remaining limitations

- Live PostgreSQL membership-policy behavior remains pending.
- JWT claims should be treated as hints and revalidated against membership on each request.
- PostgreSQL sessions must be tested for transaction-local GUC cleanup.
