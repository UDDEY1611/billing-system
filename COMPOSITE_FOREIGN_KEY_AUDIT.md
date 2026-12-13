# Composite Foreign-Key Audit

## Implemented

Migration `003_tenant_security_hardening` creates `(tenant_id, id)` unique constraints and same-tenant composite foreign keys for:

- orders to customers, dining tables, and users
- order items to orders and menu items
- bills to orders and users
- payments to orders and users
- menu items to categories and taxes
- inventory items to menu items
- stock movements to inventory items and users
- recipe ingredients to menu items and inventory items
- purchases to suppliers and inventory items
- expenses to users

The migration backs up no data and backfills memberships for existing users. Existing tenant and restaurant values are preserved.

## Database behavior

PostgreSQL rejects cross-tenant references through composite foreign keys. Application membership checks remain the first authorization layer; database constraints are the second.

## SQLite tested

SQLite metadata and model tests pass. Composite constraints are supplementary and PostgreSQL-specific enforcement is pending.

## PostgreSQL tested

PENDING.

## Remaining risks

- Existing orphan/cross-tenant data may cause migration constraint creation to fail. The migration deliberately does not silently delete or relink records.
- Migration logs and corrected data must be reviewed before constraint creation on a live database.
