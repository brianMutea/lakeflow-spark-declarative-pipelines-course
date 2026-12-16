"""Builds Solis's business history and writes it out as prepared deliveries.

The generator uses only the Python standard library and one seeded random
generator, so the same version produces byte-identical files everywhere.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import random
import uuid
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from . import config as C

CENT = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def ts(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def days_between(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------

CATEGORIES = [
    ("Running", ["Road Running Shoes", "Racing Flats", "Running Socks", "Running Shorts", "Running Jacket"], (40, 180)),
    ("Trail running", ["Trail Shoes", "Trail Vest", "Trail Gaiters", "Trail Poles"], (35, 200)),
    ("Training", ["Training Shoes", "Gym Gloves", "Resistance Bands", "Training Tee"], (12, 140)),
    ("Walking", ["Walking Shoes", "Walking Socks", "Rain Shell"], (15, 150)),
    ("Outdoor", ["Daypack", "Water Bottle", "Headlamp", "Insulated Jacket"], (10, 220)),
    ("Apparel", ["Hoodie", "Leggings", "Base Layer", "Cap"], (15, 90)),
    ("Accessories", ["Sports Watch Strap", "Armband", "Insoles", "Laces"], (5, 60)),
    ("Recovery", ["Foam Roller", "Massage Ball", "Compression Sleeves"], (10, 70)),
]
ADJECTIVES = ["Stride", "Summit", "Pace", "Glide", "Ridge", "Tempo", "Aero", "Terra", "Swift", "Nimbus",
              "Volt", "Crest", "Drift", "Peak", "Flux", "Haven", "Orbit", "Pulse", "Rally", "Zephyr"]


def build_products(rng: random.Random):
    products = []
    used_names = set()
    for i in range(C.NUM_PRODUCTS):
        product_id = f"P{i + 1:04d}"
        category, nouns, (low, high) = CATEGORIES[i % len(CATEGORIES)]
        while True:
            name = f"{rng.choice(ADJECTIVES)} {rng.choice(nouns)}"
            if name not in used_names:
                break
            name = f"{name} {rng.randint(2, 9)}"
            if name not in used_names:
                break
        price = money(Decimal(rng.randint(low * 100, high * 100)) / 100)
        products.append({"product_id": product_id, "product_name": name, "category": category,
                         "unit_price": price, "is_active": True})
        used_names.add(name)

    shoes = next(p for p in products if p["product_id"] == C.RUNNING_SHOES_PRODUCT_ID)
    used_names.discard(shoes["product_name"])
    shoes.update(product_name="Stride Road Running Shoes", category="Running",
                 unit_price=money(C.RUNNING_SHOES_PRICE))

    # Popularity is skewed: a few products sell far more than the rest.
    order = list(range(len(products)))
    rng.shuffle(order)
    for rank, index in enumerate(order):
        products[index]["weight"] = 1.0 / (rank + 1) ** 0.9
    return products


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

US_CITIES = [("Chicago", "IL"), ("New York", "NY"), ("Austin", "TX"), ("Seattle", "WA"), ("Denver", "CO"),
             ("Atlanta", "GA"), ("Boston", "MA"), ("Phoenix", "AZ"), ("Portland", "OR"), ("Miami", "FL")]
EU_CITIES = [("Berlin", "DE"), ("Paris", "FR"), ("Madrid", "ES"), ("Amsterdam", "NL"), ("Milan", "IT"),
             ("Dublin", "IE"), ("Vienna", "AT"), ("Lisbon", "PT"), ("Stockholm", "SE"), ("Warsaw", "PL")]


def build_customers(rng: random.Random):
    customers = []
    first_registration = datetime(2023, 1, 1)
    span = int((datetime(2025, 11, 30) - first_registration).total_seconds())
    for i in range(C.NUM_CUSTOMERS):
        customer_id = C.FIRST_CUSTOMER_ID + i
        region = "us" if rng.random() < 0.6 else "eu"
        city, state = rng.choice(US_CITIES if region == "us" else EU_CITIES)
        registered_at = first_registration + timedelta(seconds=rng.randint(0, span))
        tier = rng.choices(["never", "one_time", "occasional", "regular", "frequent"],
                           weights=[8, 30, 35, 22, 5])[0]
        weight = {"never": 0.0, "one_time": 0.3, "occasional": 1.0, "regular": 3.0, "frequent": 8.0}[tier]
        customers.append({"customer_id": customer_id, "region": region, "city": city, "state": state,
                          "registered_at": registered_at, "weight": weight})

    chicago = next(c for c in customers if c["customer_id"] == C.CHICAGO_CUSTOMER_ID)
    chicago.update(region="us", city="Chicago", state="IL", registered_at=datetime(2024, 3, 14, 18, 22, 5),
                   weight=1.0)
    return customers


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------

def day_weight(day: date) -> float:
    weekday = [1.0, 0.95, 0.95, 1.0, 1.1, 1.25, 1.2][day.weekday()]
    month = {11: 1.25, 12: 1.4, 1: 0.9, 2: 0.9}.get(day.month, 1.0)
    return weekday * month


def allocate(total: int, weights):
    """Split total across weights so the parts are whole numbers that add up exactly."""
    raw = [total * w / sum(weights) for w in weights]
    counts = [int(x) for x in raw]
    remainders = sorted(range(len(raw)), key=lambda i: (raw[i] - counts[i], -i), reverse=True)
    for i in remainders[: total - sum(counts)]:
        counts[i] += 1
    return counts


def random_time(rng: random.Random, day: date) -> datetime:
    hour = rng.choices(range(24), weights=[1, 1, 1, 1, 1, 2, 3, 5, 6, 7, 8, 8, 9, 9, 8, 8, 8, 9, 10, 10, 9, 7, 4, 2])[0]
    return datetime.combine(day, time(hour, rng.randint(0, 59), rng.randint(0, 59)))


def build_slots_2025(rng: random.Random):
    """Decide how many orders each region places each day, and when."""
    days = list(days_between(C.HISTORY_START, C.HISTORY_END))
    keys, weights = [], []
    for day in days:
        for region, share in (("us", 0.6), ("eu", 0.4)):
            keys.append((day, region))
            weights.append(day_weight(day) * share * rng.uniform(0.85, 1.15))
    counts = dict(zip(keys, allocate(C.ORDERS_2025, weights)))

    # The duplicated US export on Dec 18 holds a known number of orders.
    dup_key = (C.DUPLICATE_EXPORT_DAY, "us")
    shift = counts[dup_key] - C.DUPLICATE_EXPORT_ORDERS
    counts[dup_key] = C.DUPLICATE_EXPORT_ORDERS
    counts[(C.DUPLICATE_EXPORT_DAY - timedelta(days=1), "us")] += shift

    slots = []
    for (day, region), count in counts.items():
        times = sorted(random_time(rng, day) for _ in range(count))
        if (day, region) == (C.LATE_EXPORT_DAY, "eu"):
            # The last orders of Dec 31 in Europe are placed late in the evening.
            late = sorted(datetime.combine(day, time(23, rng.randint(30, 59), rng.randint(0, 59)))
                          for _ in range(C.LATE_EXPORT_ORDERS))
            times = sorted(t for t in times if t.hour < 23)[: count - C.LATE_EXPORT_ORDERS] + late
        for placed_at in times:
            slots.append({"placed_at": placed_at, "region": region})
    slots.sort(key=lambda s: (s["placed_at"], s["region"]))
    return slots


def build_slots_day(rng: random.Random, day: date, total: int):
    us = round(total * 0.6)
    slots = [{"placed_at": random_time(rng, day), "region": region}
             for region, count in (("us", us), ("eu", total - us)) for _ in range(count)]
    slots.sort(key=lambda s: (s["placed_at"], s["region"]))
    return slots


def pick_customer(rng, customers_by_region, region, placed_at):
    pool = [c for c in customers_by_region[region] if c["registered_at"] < placed_at and c["weight"] > 0]
    return rng.choices(pool, weights=[c["weight"] for c in pool])[0]


def build_lines(rng, products):
    count = rng.choices([1, 2, 3, 4, 5, 6], weights=[14, 22, 26, 20, 12, 6])[0]
    chosen = []
    while len(chosen) < count:
        product = rng.choices(products, weights=[p["weight"] for p in products])[0]
        if product not in chosen:
            chosen.append(product)
    lines = []
    for number, product in enumerate(chosen, start=1):
        quantity = rng.choices([1, 2, 3], weights=[80, 15, 5])[0]
        lines.append({"line_number": number, "product_id": product["product_id"], "quantity": quantity,
                      "unit_price": product["unit_price"],
                      "line_amount": money(product["unit_price"] * quantity)})
    return lines


def make_order(rng, order_id, slot, customer, lines):
    return {
        "event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
        "order_id": order_id,
        "customer_id": customer["customer_id"],
        "region": slot["region"],
        "business_date": slot["placed_at"].date(),
        "placed_at": slot["placed_at"],
        "order_amount": money(sum(line["line_amount"] for line in lines)),
        "lines": lines,
    }


def build_orders(rng, customers, products):
    by_region = {"us": [c for c in customers if c["region"] == "us"],
                 "eu": [c for c in customers if c["region"] == "eu"]}
    shoes = next(p for p in products if p["product_id"] == C.RUNNING_SHOES_PRODUCT_ID)
    chicago = next(c for c in customers if c["customer_id"] == C.CHICAGO_CUSTOMER_ID)

    slots = build_slots_2025(rng)
    target = slots[C.ORDER_10482 - C.FIRST_ORDER_ID]
    if target["region"] != "us":
        # Order 10482 is a US order: swap regions with a US order placed the same day.
        swap = next(s for s in slots if s["region"] == "us" and s["placed_at"].date() == target["placed_at"].date())
        target["region"], swap["region"] = "us", target["region"]

    orders = []
    for offset, slot in enumerate(slots):
        order_id = C.FIRST_ORDER_ID + offset
        if order_id == C.ORDER_10482:
            lines = [{"line_number": 1, "product_id": shoes["product_id"], "quantity": 1,
                      "unit_price": shoes["unit_price"], "line_amount": shoes["unit_price"]}]
            orders.append(make_order(rng, order_id, slot, chicago, lines))
            continue
        customer = pick_customer(rng, by_region, slot["region"], slot["placed_at"])
        orders.append(make_order(rng, order_id, slot, customer, build_lines(rng, products)))

    next_id = C.FIRST_ORDER_ID_2026
    for day in C.DAILY_DAYS_2026:
        for slot in build_slots_day(rng, day, rng.randint(24, 32)):
            customer = pick_customer(rng, by_region, slot["region"], slot["placed_at"])
            orders.append(make_order(rng, next_id, slot, customer, build_lines(rng, products)))
            next_id += 1
    return orders


# ---------------------------------------------------------------------------
# Writing files
# ---------------------------------------------------------------------------

def order_record(order, published_at, promo=None):
    record = {
        "event_id": order["event_id"],
        "order_id": order["order_id"],
        "customer_id": order["customer_id"],
        "region": order["region"],
        "business_date": order["business_date"].isoformat(),
        "placed_at": ts(order["placed_at"]),
        "published_at": ts(published_at),
        "order_amount": float(order["order_amount"]),
        "currency_code": "USD",
        "lines": [{"line_number": l["line_number"], "product_id": l["product_id"], "quantity": l["quantity"],
                   "unit_price": float(l["unit_price"]), "line_amount": float(l["line_amount"])}
                  for l in order["lines"]],
    }
    if promo is not None:
        record["promo_code"] = promo
    return record


def dumps(record) -> str:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


def order_path(region, day, sequence):
    stamp = day.strftime("%Y%m%d")
    return f"oms/order_events/{region}/{day.isoformat()}/orders_{region}_{stamp}_{sequence:03d}.json"


class ReleaseWriter:
    """Collects the files of one delivery and its manifest."""

    def __init__(self, release_id, business_dates):
        self.release_id = release_id
        self.business_dates = [d.isoformat() for d in business_dates]
        self.files = {}
        self.file_info = []
        self.planted_cases = []
        self.expected_results = []

    def add(self, path, content: str, system, entity, records):
        data = content.encode("utf-8")
        self.files[path] = data
        self.file_info.append({"path": path, "system": system, "entity": entity, "records": records,
                               "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})

    def manifest(self):
        return {"release_id": self.release_id, "dataset_version": C.DATASET_VERSION,
                "business_dates": self.business_dates, "files": self.file_info,
                "expected_results": self.expected_results, "planted_cases": self.planted_cases}


def export_time(rng, day):
    """Daily order exports leave the order system between 00:30 and 01:50 the next morning."""
    return datetime.combine(day + timedelta(days=1), time(0, 30)) + timedelta(seconds=rng.randint(0, 80 * 60))


def write_day(writer, rng, orders, day, regions=("us", "eu"), mutate=None):
    for region in regions:
        day_orders = [o for o in orders if o["business_date"] == day and o["region"] == region]
        published = export_time(rng, day)
        records = [order_record(o, published) for o in day_orders]
        if mutate:
            records = mutate(region, records)
        lines = [r if isinstance(r, str) else dumps(r) for r in records]
        writer.add(order_path(region, day, 1), "\n".join(lines) + "\n", "oms", "order_events", len(lines))


def product_reference_csv(products, snapshot_date, version):
    buffer = io.StringIO()
    out = csv.writer(buffer, lineterminator="\n")
    out.writerow(["product_id", "product_name", "category", "unit_price", "currency_code", "is_active",
                  "snapshot_date", "snapshot_version"])
    for p in products:
        out.writerow([p["product_id"], p["product_name"], p["category"], f"{p['unit_price']:.2f}", "USD",
                      "true" if p["is_active"] else "false", snapshot_date.isoformat(), version])
    return buffer.getvalue(), len(products)


def order_metrics(records):
    valid = [r for r in records if isinstance(r, dict)]
    distinct_orders = {}
    for r in valid:
        distinct_orders.setdefault(r["order_id"], r)
    booked = sum(money(str(r["order_amount"]).replace(" USD", "")) for r in distinct_orders.values())
    return {"source_lines": len(records), "valid_events": len(valid),
            "distinct_event_ids": len({r["event_id"] for r in valid}),
            "distinct_orders": len(distinct_orders), "booked_order_value": f"{booked:.2f}"}


def build_releases(seed=C.SEED):
    rng = random.Random(seed)
    products = build_products(rng)
    customers = build_customers(rng)
    orders = build_orders(rng, customers, products)
    releases = []
    all_order_records = []

    def finish(writer, new_records, scenario):
        all_order_records.extend(new_records)
        for name, value in order_metrics(new_records).items():
            writer.expected_results.append({"release_id": writer.release_id, "scenario_id": scenario,
                                            "target_table": "bronze.oms_order_events", "metric_name": name,
                                            "expected_value": value, "scope": "release"})
        for name, value in order_metrics(all_order_records).items():
            writer.expected_results.append({"release_id": writer.release_id, "scenario_id": scenario,
                                            "target_table": "bronze.oms_order_events", "metric_name": name,
                                            "expected_value": value, "scope": "cumulative"})

    def parsed(writer, prefix="oms/"):
        out = []
        for path, data in writer.files.items():
            if path.startswith(prefix):
                for line in data.decode("utf-8").splitlines():
                    try:
                        out.append(json.loads(line))
                    except json.JSONDecodeError:
                        out.append(line)
        return out

    # d000: the product catalog as of Dec 31, 2025
    d000 = ReleaseWriter("d000", [C.HISTORY_END])
    content, rows = product_reference_csv(products, C.HISTORY_END, 1)
    d000.add("pim/product_reference/2025-12-31/product_reference_20251231_v001.csv", content, "pim",
             "product_reference", rows)
    releases.append(d000)

    # d001: US and EU order history for 2025
    d001 = ReleaseWriter("d001", [C.HISTORY_START, C.HISTORY_END])
    late_ids = set()
    for day in days_between(C.HISTORY_START, C.HISTORY_END):
        for region in ("us", "eu"):
            day_orders = [o for o in orders if o["business_date"] == day and o["region"] == region]
            published = export_time(rng, day)
            if (day, region) == (C.LATE_EXPORT_DAY, "eu"):
                late = day_orders[-C.LATE_EXPORT_ORDERS:]
                late_ids = {o["order_id"] for o in late}
                day_orders = day_orders[: -C.LATE_EXPORT_ORDERS]
            records = [dumps(order_record(o, published)) for o in day_orders]
            content = "\n".join(records) + "\n"
            d001.add(order_path(region, day, 1), content, "oms", "order_events", len(records))
            if (day, region) == (C.DUPLICATE_EXPORT_DAY, "us"):
                d001.add(order_path(region, day, 2), content, "oms", "order_events", len(records))
                for o in day_orders:
                    d001.planted_cases.append({"release_id": "d001", "case_id": "duplicate_export",
                                               "case_name": "Duplicate export", "entity_type": "order_event",
                                               "entity_id": o["event_id"],
                                               "expected_outcome": "Kept twice in bronze, once in silver",
                                               "chapter": 3})
    finish(d001, parsed(d001), "ch02_backlog")
    releases.append(d001)

    # d002: Jan 1, 2026, plus the late EU export for Dec 31
    d002 = ReleaseWriter("d002", [date(2026, 1, 1)])
    late_orders = [o for o in orders if o["order_id"] in late_ids]
    late_published = datetime(2026, 1, 1, 3, 41, 12)
    late_records = [dumps(order_record(o, late_published)) for o in late_orders]
    d002.add(order_path("eu", C.LATE_EXPORT_DAY, 2), "\n".join(late_records) + "\n", "oms", "order_events",
             len(late_records))
    for o in late_orders:
        d002.planted_cases.append({"release_id": "d002", "case_id": "late_export", "case_name": "Late export file",
                                   "entity_type": "order", "entity_id": str(o["order_id"]),
                                   "expected_outcome": "Loaded with d002, placed_at stays on Dec 31", "chapter": 2})
    write_day(d002, rng, orders, date(2026, 1, 1))
    finish(d002, parsed(d002), "ch02_incremental")
    releases.append(d002)

    # d003_01: Jan 2, a new field, promo_code
    promo_rng = random.Random(seed + 1)

    def add_promo(region, records):
        for r in records:
            r["promo_code"] = promo_rng.choice(["NEWYEAR10", "RUN15", "FREESHIP"]) if promo_rng.random() < 0.3 else None
        return records

    d003_01 = ReleaseWriter("d003_01", [date(2026, 1, 2)])
    write_day(d003_01, rng, orders, date(2026, 1, 2), mutate=add_promo)
    d003_01.planted_cases.append({"release_id": "d003_01", "case_id": "new_field", "case_name": "New field",
                                  "entity_type": "field", "entity_id": "promo_code",
                                  "expected_outcome": "Schema gains promo_code", "chapter": 2})
    finish(d003_01, parsed(d003_01), "ch02_schema_new_field")
    releases.append(d003_01)

    # d003_02: Jan 3, one order_amount sent as text with its currency
    def bad_amount(region, records):
        records = add_promo(region, records)
        if region == "us":
            r = records[len(records) // 2]
            r["order_amount"] = f"{r['order_amount']:.2f} USD"
            d003_02.planted_cases.append({"release_id": "d003_02", "case_id": "type_mismatch",
                                          "case_name": "Type mismatch", "entity_type": "order",
                                          "entity_id": str(r["order_id"]),
                                          "expected_outcome": "order_amount value lands in _rescued_data",
                                          "chapter": 2})
        return records

    d003_02 = ReleaseWriter("d003_02", [date(2026, 1, 3)])
    write_day(d003_02, rng, orders, date(2026, 1, 3), mutate=bad_amount)
    finish(d003_02, parsed(d003_02), "ch02_schema_type_mismatch")
    releases.append(d003_02)

    # d003_03: Jan 4, one malformed JSON line in the EU file
    def malformed(region, records):
        records = add_promo(region, records)
        if region == "eu":
            index = len(records) // 3
            r = records[index]
            text = dumps(r)
            records[index] = text[: len(text) // 2]
            d003_03.planted_cases.append({"release_id": "d003_03", "case_id": "malformed_line",
                                          "case_name": "Malformed line", "entity_type": "order",
                                          "entity_id": str(r["order_id"]),
                                          "expected_outcome": "Line cannot be parsed as JSON", "chapter": 2})
        return records

    d003_03 = ReleaseWriter("d003_03", [date(2026, 1, 4)])
    write_day(d003_03, rng, orders, date(2026, 1, 4), mutate=malformed)
    finish(d003_03, parsed(d003_03), "ch02_schema_malformed")
    releases.append(d003_03)

    return releases


def dataset_checksum(manifests):
    digest = hashlib.sha256()
    for manifest in manifests:
        for f in sorted(manifest["files"], key=lambda x: x["path"]):
            digest.update(f"{manifest['release_id']}/{f['path']}:{f['sha256']}\n".encode())
    return digest.hexdigest()


def write_releases(out_dir, seed=C.SEED, log=print):
    """Generate every prepared delivery under out_dir/<release_id>/ with its manifest.json."""
    releases = build_releases(seed)
    manifests = []
    for writer in releases:
        base = os.path.join(out_dir, writer.release_id)
        for path, data in writer.files.items():
            target = os.path.join(base, path)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as handle:
                handle.write(data)
        manifest = writer.manifest()
        with open(os.path.join(base, "manifest.json"), "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2)
        manifests.append(manifest)
        count = len(writer.files)
        log(f"  prepared {writer.release_id}: {count} {'file' if count == 1 else 'files'}")
    info = {"dataset_version": C.DATASET_VERSION, "seed": seed,
            "releases": [m["release_id"] for m in manifests], "dataset_checksum": dataset_checksum(manifests)}
    os.makedirs(os.path.join(out_dir, "_course"), exist_ok=True)
    with open(os.path.join(out_dir, "_course", "dataset.json"), "w", encoding="utf-8") as handle:
        json.dump(info, handle, indent=2)
    return info, manifests
