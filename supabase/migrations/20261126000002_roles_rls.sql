-- Read-only agent role and region-scoped row-level security.
--
-- FastAPI flow, per request, after verifying the JWT:
--   begin;
--   select set_config('app.region_id', '<region from JWT>', true);   -- true = local to this transaction
--   select set_config('app.role', '<role from JWT>', true);
--   ... run the guardrail-approved SELECT ...
--   commit;
-- If app.region_id is not set, no rows are returned (fail closed).
--
-- IMPORTANT: `select set_config(...)` is itself a SELECT. The SQL guardrail must reject
-- set_config, SET/RESET and other function calls that are not on an allow-list, or the
-- agent could change its own region.

do $$
begin
  if not exists (select from pg_roles where rolname = 'copilot_readonly') then
    create role copilot_readonly login;   -- set the password outside version control
  end if;
end $$;

alter role copilot_readonly set default_transaction_read_only = on;
alter role copilot_readonly set statement_timeout = '10s';

-- SELECT only, and never user_profiles (emails belong to the auth layer).
revoke all on all tables in schema public from copilot_readonly;
revoke create on schema public from copilot_readonly;
grant usage on schema public to copilot_readonly;
grant select on regions, products, sales_monthly, pricing_monthly, outlet_coverage,
                stock_availability, promotions, sales_targets to copilot_readonly;

-- Supabase's Data API roles must not read these tables directly.
do $$
begin
  if exists (select from pg_roles where rolname = 'anon') then
    revoke all on all tables in schema public from anon;
  end if;
  if exists (select from pg_roles where rolname = 'authenticated') then
    revoke all on all tables in schema public from authenticated;
  end if;
end $$;

-- Region scope on every table that has a region_id.
do $$
declare t text;
begin
  foreach t in array array['regions', 'sales_monthly', 'pricing_monthly', 'outlet_coverage',
                           'stock_availability', 'promotions', 'sales_targets']
  loop
    execute format('alter table %I enable row level security', t);
    execute format('drop policy if exists region_scope on %I', t);
    execute format($p$create policy region_scope on %I for select to copilot_readonly
      using (region_id = nullif(current_setting('app.region_id', true), '')::smallint
             or current_setting('app.role', true) = 'admin')$p$, t);
  end loop;
end $$;

-- regions is keyed by region_id too, so the policy above applies. Products are shared reference data.
alter table products enable row level security;
drop policy if exists read_all on products;
create policy read_all on products for select to copilot_readonly using (true);

-- No policy for anyone else: user_profiles is only reachable by the table owner / service role.
alter table user_profiles enable row level security;
