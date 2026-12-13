-- PostgreSQL Row-Level Security (RLS) Defense-in-Depth Policies
-- Application requests populate per-transaction GUC settings via config/database.py:
--   SELECT set_config('app.current_tenant_id', '<tenant_id>', true);
--   SELECT set_config('app.current_restaurant_id', '<restaurant_id>', true);
--   SELECT set_config('app.is_super_admin', 'true|false', true);
--
-- Note: Connect using a non-superuser application role (not the table owner or enable FORCE ROW LEVEL SECURITY)
-- so PostgreSQL enforces RLS policies even if an application query omits a tenant WHERE clause.

DO $$
DECLARE
    tbl TEXT;
    tenant_tables TEXT[] := ARRAY[
        'restaurant',
        'users',
        'categories',
        'menu_items',
        'customers',
        'dining_tables',
        'taxes',
        'inventory_items',
        'stock_movements',
        'orders',
        'order_items',
        'bills',
        'payments',
        'audit_logs',
        'restaurant_subscriptions',
        'recipe_ingredients',
        'suppliers',
        'purchase_records',
        'expenses'
    ];
BEGIN
    FOREACH tbl IN ARRAY tenant_tables LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY;', tbl);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation_%I ON %I;', tbl, tbl);
        EXECUTE format(
            'CREATE POLICY tenant_isolation_%I ON %I '
            'USING (current_setting(''app.is_super_admin'', true) = ''true'' OR tenant_id = current_setting(''app.current_tenant_id'', true)) '
            'WITH CHECK (current_setting(''app.is_super_admin'', true) = ''true'' OR tenant_id = current_setting(''app.current_tenant_id'', true));',
            tbl, tbl
        );
    END LOOP;
END $$;
