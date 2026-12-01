#!/usr/bin/env python3
"""Generate the dummy seed SQL for Regional Insights Copilot (all figures fictional).

Usage: python db/generate_seed.py   (stdlib only, deterministic seed)
Writes: db/02_seed_core.sql and db/03_seed_extended.sql

Model per region x product x month:
  units = trend x season x active_outlets x (1 - stock-out loss) x promo lift x price effect x noise
so outlet, stock, promo and price tables genuinely explain the volume movements.
The last two months (Aug / Sep 2026) are pinned to the sample snapshot in docs/BACKGROUND.md.
"""
import datetime as dt
import math
import random
import uuid
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).parent
rng = random.Random(42)

N_MONTHS = 36                  # Oct 2023 .. Sep 2026
LAST, PREV = N_MONTHS - 1, N_MONTHS - 2   # Sep 2026 ("this month"), Aug 2026 ("last month")


def month_start(i):
    return dt.date(2023 + (9 + i) // 12, (9 + i) % 12 + 1, 1)


def month_end(i):
    return month_start(i + 1) - dt.timedelta(days=1)


REGIONS = {1: "North", 2: "South", 3: "East", 4: "West"}
PRODUCTS = {  # id: (name, category)
    1: ("Sprite", "Lemon-lime"), 2: ("Pepsi", "Cola"), 3: ("Coca-cola", "Cola"), 4: ("A&W", "Root beer"),
    5: ("Fanta", "Orange"), 6: ("7UP", "Lemon-lime"), 7: ("Mountain Dew", "Citrus"), 8: ("Mirinda", "Orange"),
}
RANGE = {  # products carried per region
    1: [1, 2, 3, 5, 6, 7], 2: [1, 4, 3, 2, 5, 8], 3: [3, 2, 1, 5, 4, 8], 4: [3, 2, 1, 6, 7, 4],
}
POPULARITY = {1: 1.0, 2: 0.9, 3: 1.2, 4: 0.4, 5: 0.7, 6: 0.55, 7: 0.6, 8: 0.35}
DISTRIBUTION = {1: .78, 2: .72, 3: .85, 4: .50, 5: .60, 6: .55, 7: .57, 8: .48}  # share of outlets stocking it
BASE_PRICE = {1: 1.05, 2: 1.05, 3: 1.10, 4: 1.25, 5: 1.05, 6: 1.00, 7: 1.10, 8: 0.95}
REGION_SIZE = {1: 1.0, 2: 1.1, 3: 0.6, 4: 0.9}
REGION_PRICE = {1: 1.03, 2: 1.0, 3: 0.97, 4: 1.02}
UNIVERSE = {1: 2400, 2: 2000, 3: 1500, 4: 1800}   # outlets in region at start
CHANNELS = ["supermarket", "convenience", "on_trade", "online"]
CHANNEL_SHARE = {1: (.45, .28, .17, .10), 2: (.38, .34, .20, .08), 3: (.40, .30, .22, .08), 4: (.48, .22, .15, .15)}
SEASON = {1: .92, 2: .90, 3: .95, 4: 1.00, 5: 1.06, 6: 1.10, 7: 1.12, 8: 1.10, 9: 1.02, 10: .98, 11: .97, 12: 1.08}

# (region, product): (last month units, this month units) from the sample snapshot
ANCHORS = {(1, 1): (12000, 14000), (1, 2): (8000, 6500), (2, 1): (15000, 13500), (2, 4): (5000, 7000), (3, 3): (3500, 4200)}

# Scripted stories behind the sample movements. Outlet event: (ramp start, ramp end, final factor).
OUTLET_EVENTS = defaultdict(list, {
    (1, 2): [(33, 35, 0.86)],    # North Pepsi: lost outlets
    (1, 1): [(34, 35, 1.03)],    # North Sprite: slight gain
    (2, 1): [(34, 35, 0.985)],   # South Sprite: slight loss
    (2, 4): [(34, 35, 1.16)],    # South A&W: new distribution
    (3, 3): [(33, 35, 1.12)],    # East Coca-cola: new outlets
})
PRICE_EVENTS = {(2, 1): [(LAST, 1.035)]}                  # South Sprite list price rise in Sep 2026
OOS_OVERRIDES = {(1, 2): {33: 4.8, 34: 7.0, 35: 12.0}}    # North Pepsi: stock-outs climbing
SCRIPTED_CAMPAIGNS = [
    (1, 1, LAST, LAST, "Sprite Back-to-School Bundle", "multipack", 15),
    (2, 4, LAST, LAST, "A&W Float Festival", "price_discount", 25),
    (3, 3, LAST, LAST, "Coca-cola Sampling Drive", "price_discount", 10),
]
CAMPAIGN_THEMES = [("Weekend Offer", "price_discount"), ("Multipack Deal", "multipack"),
                   ("Festive Bundle", "multipack"), ("In-store Display", "display"), ("Sampling Drive", "sampling")]

PAIRS = [(r, p) for r, plist in RANGE.items() for p in plist]


def ramp_factor(events, m):
    factor = 1.0
    for start, end, final in events:
        if m >= end:
            factor *= final
        elif m >= start:
            factor *= 1 + (final - 1) * (m - start + 1) / (end - start + 1)
    return factor


# ---- campaigns ----------------------------------------------------------------------------------
promo = defaultdict(dict)   # (r, p) -> {month idx: discount fraction}
campaigns = []              # (r, p, start idx, end idx, name, type, discount pct)


def add_campaign(r, p, start, end, name, kind, disc_pct):
    campaigns.append((r, p, start, end, name, kind, disc_pct))
    for m in range(start, end + 1):
        promo[(r, p)][m] = disc_pct / 100


for c in SCRIPTED_CAMPAIGNS:
    add_campaign(*c)
for r in RANGE:                                  # regional Summer Splash on Coca-cola (Jun-Jul)
    for start in (8, 20, 32):
        add_campaign(r, 3, start, start + 1, "Coca-cola Summer Splash", "price_discount", 10)
for r, p in PAIRS:                               # two random campaigns per pair
    for _ in range(2):
        for _try in range(30):
            start, length = rng.randint(0, 32), rng.choice([1, 1, 2])
            span = range(start - 1, start + length + 1)
            if not any(m in promo[(r, p)] for m in span):
                theme, kind = rng.choice(CAMPAIGN_THEMES)
                add_campaign(r, p, start, start + length - 1, f"{PRODUCTS[p][0]} {theme}", kind, rng.choice([5, 10, 15, 20]))
                break

# ---- random historical events (so history is not clean) ----------------------------------------
scripted = set(OUTLET_EVENTS)
for r, p in rng.sample([x for x in PAIRS if x not in scripted], 10):
    start = rng.randint(6, 28)
    OUTLET_EVENTS[(r, p)].append((start, start + 2, rng.choice([0.88, 0.9, 1.1, 1.12])))
oos_spikes = {}
for r, p in rng.sample(PAIRS, 6):
    start = rng.randint(3, 30)
    oos_spikes[(r, p)] = {start: rng.uniform(9, 12), start + 1: rng.uniform(10, 14)}


def allocate(total, shares):
    """Split an integer total across channels so the parts sum exactly."""
    raw = [total * s for s in shares]
    parts = [math.floor(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: raw[i] - parts[i], reverse=True)
    for i in order[: total - sum(parts)]:
        parts[i] += 1
    return parts


def channel_shares(region, m, promo_on):
    s = list(CHANNEL_SHARE[region])
    s[3] += 0.0012 * m
    s[0] -= 0.0012 * m                              # online grows at supermarket's expense
    cal = month_start(m).month
    if cal in (6, 7, 8):
        s[2] += 0.03; s[0] -= 0.03                  # summer on-trade peak
    elif cal in (1, 2):
        s[2] -= 0.02; s[0] += 0.02
    if promo_on:
        s[0] += 0.03; s[2] -= 0.03                  # promos run mostly in supermarkets
    s = [max(0.03, x + rng.gauss(0, 0.012)) for x in s]
    total = sum(s)
    return [x / total for x in s]


# ---- build per-pair series ------------------------------------------------------------------------
sales_rows, outlet_rows, stock_rows, pricing_rows, target_rows = [], [], [], [], []
pair_totals = {}

for r, p in PAIRS:
    key = (r, p)
    growth = rng.gauss(0.03, 0.03)
    dist_base = DISTRIBUTION[p] * rng.uniform(0.93, 1.07)
    drift = rng.uniform(-0.04, 0.06)
    stock_base = rng.uniform(2.5, 4.0)
    walk, raw, outlets, oos = 1.0, [], [], []
    price_list, price_net = [], []
    for m in range(N_MONTHS):
        cal = month_start(m).month
        walk *= 1 + rng.gauss(0, 0.004)
        universe = round(UNIVERSE[r] * 1.02 ** (m / 12))
        dist = min(0.95, max(0.2, dist_base * (1 + drift * m / 35) * walk))
        active = min(universe, round(dist * universe * ramp_factor(OUTLET_EVENTS[key], m)))
        outlets.append((active, universe))

        stock_out = max(1.0, stock_base + (1.0 if cal in (6, 7, 8) else 0) + rng.gauss(0, 0.4))
        stock_out = oos_spikes.get(key, {}).get(m, stock_out)
        stock_out = OOS_OVERRIDES.get(key, {}).get(m, stock_out)
        oos.append(stock_out)

        disc = promo[key].get(m)
        if disc is not None:
            lift = 1.04 + 1.2 * disc
        elif (m - 1) in promo[key]:
            lift = 0.95                              # post-promo dip
        else:
            lift = 1.0
        price_event = 1.0
        for start, f in PRICE_EVENTS.get(key, []):
            if m >= start:
                price_event *= f
        step = (1.03 if m >= 15 else 1.0) * (1.025 if m >= 29 else 1.0)   # Jan 2025, Mar 2026 list rises
        listed = round(BASE_PRICE[p] * REGION_PRICE[r] * 1.0015 ** m * step * price_event, 2)
        price_list.append(listed)
        price_net.append(round(listed * (1 - 0.75 * disc), 2) if disc else listed)

        raw.append((1 + growth) ** (m / 12) * SEASON[cal] * active
                   * (1 - 0.008 * stock_out) / (1 - 0.008 * 3.0) * lift
                   * price_event ** -0.8 * math.exp(rng.gauss(0, 0.025)))

    anchor = ANCHORS.get(key)
    target_last = anchor[0] if anchor else 9500 * REGION_SIZE[r] * POPULARITY[p] * math.exp(rng.gauss(0, 0.2))
    scale = target_last / raw[PREV]
    totals = [round(x * scale) for x in raw]
    if anchor:
        totals[PREV], totals[LAST] = anchor
    pair_totals[key] = totals

    for m in range(N_MONTHS):
        month = month_start(m)
        for channel, units in zip(CHANNELS, allocate(totals[m], channel_shares(r, m, m in promo[key]))):
            sales_rows.append((month, r, p, channel, units))
        outlet_rows.append((r, p, month, *outlets[m]))
        days_cover = round(max(3.0, 21 - 0.9 * oos[m] + rng.gauss(0, 1.5)), 1)
        stock_rows.append((r, p, month, round(oos[m], 2), days_cover))
        pricing_rows.append((r, p, month, price_list[m], price_net[m]))
        if m >= 12:
            target = totals[m - 12] * 1.05
        else:
            target = totals[m] * (1.02 + rng.gauss(0, 0.04))
        target_rows.append((r, p, month, max(50, round(target / 50) * 50)))

sales_rows.sort(key=lambda row: (row[0], row[1], row[2], CHANNELS.index(row[3])))
campaigns.sort(key=lambda c: (c[2], c[0], c[1]))


# ---- SQL output -----------------------------------------------------------------------------------
def lit(v):
    if v is None:
        return "null"
    if isinstance(v, dt.date):
        return f"'{v.isoformat()}'"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def insert(table, cols, rows, chunk=500):
    out = []
    for i in range(0, len(rows), chunk):
        body = ",\n".join("  (" + ", ".join(lit(v) for v in row) + ")" for row in rows[i:i + chunk])
        out.append(f"insert into {table} ({', '.join(cols)}) values\n{body};\n")
    return "\n".join(out)


HEADER = "-- Generated by db/generate_seed.py (seed 42). All figures are fictional.\n"

managers = [(1, "Daniel Lim"), (2, "Priya Nair"), (3, "Marcus Tan"), (4, "Sofia Alvarez")]
users = [(str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{REGIONS[r].lower()}.brightwave.example")),
          f"manager.{REGIONS[r].lower()}@brightwave.example", name, "regional_manager", r) for r, name in managers]
users.append((str(uuid.uuid5(uuid.NAMESPACE_DNS, "admin.brightwave.example")),
              "admin@brightwave.example", "Jordan Lee", "admin", None))

core = [HEADER + "-- Core seed: units sold only (no prices, outlets, stock or promotions).\n",
        insert("regions", ["region_id", "name"], list(REGIONS.items())),
        insert("products", ["product_id", "name", "category"], [(i, n, c) for i, (n, c) in PRODUCTS.items()]),
        insert("user_profiles", ["user_id", "email", "full_name", "role", "region_id"], users),
        insert("sales_monthly", ["month", "region_id", "product_id", "channel", "units"], sales_rows)]
(OUT / "02_seed_core.sql").write_text("\n".join(core), encoding="utf-8")

promo_rows = [(i, r, p, name, kind, month_start(s), month_end(e), float(d))
              for i, (r, p, s, e, name, kind, d) in enumerate(campaigns, 1)]
extended = [HEADER + "-- Extended seed: drivers behind the volumes. Skip this file to test the 'no driver data' case.\n",
            insert("pricing_monthly", ["region_id", "product_id", "month", "list_price", "avg_net_price"], pricing_rows),
            insert("outlet_coverage", ["region_id", "product_id", "month", "active_outlets", "universe_outlets"], outlet_rows),
            insert("stock_availability", ["region_id", "product_id", "month", "out_of_stock_rate", "avg_days_cover"], stock_rows),
            insert("promotions", ["promotion_id", "region_id", "product_id", "campaign_name", "campaign_type",
                                  "start_date", "end_date", "discount_pct"], promo_rows),
            insert("sales_targets", ["region_id", "product_id", "month", "target_units"], target_rows)]
(OUT / "03_seed_extended.sql").write_text("\n".join(extended), encoding="utf-8")

print(f"sales_monthly={len(sales_rows)} pricing={len(pricing_rows)} outlets={len(outlet_rows)} "
      f"stock={len(stock_rows)} targets={len(target_rows)} promotions={len(promo_rows)} users={len(users)}")
