-- Schema for Regional Insights Copilot (PostgreSQL / Supabase).
-- Core tables are filled by 02_seed_core.sql, extended (driver) tables by 03_seed_extended.sql.

create table regions (
  region_id smallint primary key,
  name      text not null unique
);

create table products (
  product_id smallint primary key,
  name       text not null unique,
  category   text not null
);

-- user_id matches the Supabase auth user id (no FK so the seed loads without auth users).
create table user_profiles (
  user_id   uuid primary key,
  email     text not null unique,
  full_name text not null,
  role      text not null check (role in ('regional_manager', 'admin')),
  region_id smallint references regions (region_id),
  check ((role = 'admin') = (region_id is null))
);

-- Core: units sold per region, product, channel and month (month = first day).
create table sales_monthly (
  month      date     not null,
  region_id  smallint not null references regions (region_id),
  product_id smallint not null references products (product_id),
  channel    text     not null check (channel in ('supermarket', 'convenience', 'on_trade', 'online')),
  units      integer  not null check (units >= 0),
  primary key (region_id, product_id, channel, month)
);
create index sales_monthly_month_idx on sales_monthly (month);

-- Extended: drivers that can explain a change in units.
create table pricing_monthly (
  region_id     smallint      not null references regions (region_id),
  product_id    smallint      not null references products (product_id),
  month         date          not null,
  list_price    numeric(8, 2) not null,
  avg_net_price numeric(8, 2) not null,   -- after promotional discounts
  primary key (region_id, product_id, month)
);

create table outlet_coverage (
  region_id        smallint not null references regions (region_id),
  product_id       smallint not null references products (product_id),
  month            date     not null,
  active_outlets   integer  not null,     -- outlets that sold the product
  universe_outlets integer  not null,     -- all outlets in the region
  primary key (region_id, product_id, month)
);

create table stock_availability (
  region_id         smallint     not null references regions (region_id),
  product_id        smallint     not null references products (product_id),
  month             date         not null,
  out_of_stock_rate numeric(5, 2) not null,   -- % of audited outlets out of stock
  avg_days_cover    numeric(4, 1) not null,
  primary key (region_id, product_id, month)
);

create table promotions (
  promotion_id  integer  primary key,
  region_id     smallint not null references regions (region_id),
  product_id    smallint not null references products (product_id),
  campaign_name text     not null,
  campaign_type text     not null check (campaign_type in ('price_discount', 'multipack', 'display', 'sampling')),
  start_date    date     not null,
  end_date      date     not null,
  discount_pct  numeric(4, 1) not null,
  check (end_date >= start_date)
);

create table sales_targets (
  region_id    smallint not null references regions (region_id),
  product_id   smallint not null references products (product_id),
  month        date     not null,
  target_units integer  not null,
  primary key (region_id, product_id, month)
);
