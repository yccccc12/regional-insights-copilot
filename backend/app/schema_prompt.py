"""The schema brief shown to the model, with the live product list and data range filled in."""

import logging
import threading
import time

from app.db import run_query

logger = logging.getLogger(__name__)

CACHE_SECONDS = 600
FALLBACK_CACHE_SECONDS = 30  # retry soon, but do not hit a failing database on every request
_cache: dict[int, tuple[float, float, str]] = {}  # region -> (stored at, lifetime, brief)
_cache_lock = threading.Lock()  # one lookup per region, however many requests arrive together

RANGE_QUERY = (
    "SELECT (SELECT MIN(month) FROM sales_monthly) AS first_month, "
    "(SELECT MAX(month) FROM sales_monthly) AS last_month, "
    "(SELECT MAX(end_date) FROM promotions) AS last_promotion"
)
PRODUCTS_QUERY = "SELECT product_id, name FROM products ORDER BY product_id"
REGION_QUERY = "SELECT name FROM regions"  # row-level security leaves only the manager's own region

# Used when the database cannot be asked, so the model is never told something stale.
UNKNOWN_RANGE = 'The data range could not be looked up. Use MAX(month) as "latest month".'
UNKNOWN_PRODUCTS = "not available here, so look names up in the products table"
UNKNOWN_REGION = "not available here"

SCHEMA_TEMPLATE = """\
You query a PostgreSQL database of Brightwave Beverages sales. Write one read-only
SELECT (or WITH ... SELECT) per tool call. Use only the tables below, with no schema prefix.

## Scope
- Rows are already limited to the manager's own region. Never add a region filter and
  never mention other regions. If a query returns no rows, say no data is available.
- {data_range} Never use CURRENT_DATE or NOW().
- Every month column holds the FIRST DAY of the month (2026-09-01 means September 2026).

## Reference values
- Products (product_id, name): {products}.
  Match by products.name, never by guessing ids.
- Region: {region} (the only region you can see).
- Channels: supermarket, convenience, on_trade, online.

## Tables
sales_monthly(month, region_id, product_id, channel, units)
  Units sold per month, product and channel. Core table for performance questions.
  Sum units across channels for a product total.
products(product_id, name, category)
regions(region_id, name)
pricing_monthly(region_id, product_id, month, list_price, avg_net_price)
  avg_net_price is after promotional discounts.
outlet_coverage(region_id, product_id, month, active_outlets, universe_outlets)
  active_outlets = outlets that sold the product; universe_outlets = all outlets.
  Coverage % = active_outlets / universe_outlets.
stock_availability(region_id, product_id, month, out_of_stock_rate, avg_days_cover)
  out_of_stock_rate is a percentage (0-100) of audited outlets out of stock.
promotions(promotion_id, region_id, product_id, campaign_name, campaign_type, start_date, end_date, discount_pct)
  campaign_type: price_discount, multipack, display, sampling.
sales_targets(region_id, product_id, month, target_units)

## Rules
- Do all arithmetic in SQL (SUM, AVG, percentage change). Never calculate in your head.
- Percentage change = (new - old) / NULLIF(old, 0) * 100.
- Join products to show names. Select only the columns you need and use GROUP BY
  for totals. Never return raw rows when an aggregate answers the question.
- Pricing, outlets, stock and promotions are possible DRIVERS of a sales change.
  Only mention a driver if a query returned it.
- If a query fails, read the error, fix the SQL and retry (at most 3 times).
"""


def _data_range(region_id: int) -> str:
    row = run_query(RANGE_QUERY, region_id=region_id)[0]
    if row["first_month"] is None or row["last_month"] is None:
        return UNKNOWN_RANGE

    latest = f"{row['last_month']:%Y-%m}"
    text = f"Data runs from {row['first_month']:%Y-%m} to {latest}"
    if row["last_promotion"] is not None:
        text += f" (promotions to {row['last_promotion']:%Y-%m-%d})"
    # Stating it saves a MAX(month) query on most questions.
    return text + f'. The latest month is {latest}: use it as "latest month" directly, without querying MAX(month).'


def _products(region_id: int) -> str:
    rows = run_query(PRODUCTS_QUERY, region_id=region_id)
    return ", ".join(f"{row['product_id']} {row['name']}" for row in rows) or UNKNOWN_PRODUCTS


def _region(region_id: int) -> str:
    rows = run_query(REGION_QUERY, region_id=region_id)
    return rows[0]["name"] if rows else UNKNOWN_REGION


def _fill(data_range: str, products: str, region: str) -> str:
    # replace, not format: the brief may contain literal braces
    return (
        SCHEMA_TEMPLATE.replace("{data_range}", data_range)
        .replace("{products}", products)
        .replace("{region}", region)
    )


def _build(region_id: int) -> tuple[str, float]:
    """The brief and how long it may be reused. Any lookup failure gives the generic wording."""
    try:
        return _fill(_data_range(region_id), _products(region_id), _region(region_id)), CACHE_SECONDS
    except Exception:  # the brief must never stop a question from being answered
        logger.warning("schema brief fell back to generic wording: lookup failed", exc_info=True)
        return _fill(UNKNOWN_RANGE, UNKNOWN_PRODUCTS, UNKNOWN_REGION), FALLBACK_CACHE_SECONDS


def schema_brief(region_id: int) -> str:
    """The brief for one region's manager, cached for a few minutes so new data shows up."""
    with _cache_lock:
        cached = _cache.get(region_id)
        if cached and time.monotonic() - cached[0] < cached[1]:
            return cached[2]

        brief, lifetime = _build(region_id)
        _cache[region_id] = (time.monotonic(), lifetime, brief)
        return brief
