import json
import os
import random
from datetime import datetime, time, timedelta

from . import config as C
from .customers import generate_customers
from .orders import generate_orders, make_double_charge_order, order_event, product_popularity
from .products import generate_products, write_product_reference

PROMO_CODES = ["NEWYEAR10", "WELCOME5"]
BRONZE_ORDERS = "bronze.oms_order_events"


# ============================================
# FILES
# ============================================
def new_delivery(release_id, first_business_date, last_business_date):
    return {
        "release_id": release_id,
        "first_business_date": first_business_date.isoformat(),
        "last_business_date": last_business_date.isoformat(),
        "files": [],
        "events": [],      # every order event a pipeline can read from this delivery
        "file_lines": 0,   # every line in its order files, readable or not
        "planted_cases": [],
    }


def order_file_path(region, day, sequence):
    return f"oms/order_events/{region}/{day.isoformat()}/orders_{region}_{day:%Y%m%d}_{sequence:03d}.json"


def write_order_file(folder, delivery, path, lines):
    full_path = os.path.join(folder, delivery["release_id"], path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    delivery["files"].append({"path": path, "system": "oms", "entity": "order_events", "records": len(lines)})
    delivery["file_lines"] += len(lines)

    for line in lines:
        try:
            delivery["events"].append(json.loads(line))
        except json.JSONDecodeError:
            pass  # a malformed line, which no pipeline can read as an order


def export_time(rng, day):
    """Each day's export leaves the order system between 00:30 and 01:50 the next morning"""
    return datetime.combine(day + timedelta(days=1), time(0, 30)) + timedelta(minutes=rng.randint(0, 80))


def write_day(folder, delivery, rng, orders, day, change_lines=None):
    """Write one export file per region for the day's orders"""
    for region in ["us", "eu"]:
        sent_at = export_time(rng, day)
        events = [order_event(o, sent_at) for o in orders if o["business_date"] == day and o["region"] == region]
        lines = [json.dumps(e) for e in events]

        if change_lines:
            lines = change_lines(region, events)

        write_order_file(folder, delivery, order_file_path(region, day, 1), lines)


def planted_case(delivery, case_id, case_name, entity_id, expected_outcome, chapter):
    delivery["planted_cases"].append({
        "release_id": delivery["release_id"],
        "case_id": case_id,
        "case_name": case_name,
        "entity_type": "order",
        "entity_id": entity_id,
        "expected_outcome": expected_outcome,
        "chapter": chapter,
    })


# ============================================
# MANIFEST
# ============================================
def order_metrics(events, file_lines):
    """The answer key a lab compares the bronze table with"""
    orders = {e["order_id"]: e["order_amount"] for e in events}
    booked = sum(amount for amount in orders.values() if isinstance(amount, (int, float)))
    return {
        "physical_rows": file_lines,
        "distinct_event_ids": len({e["event_id"] for e in events}),
        "distinct_orders": len(orders),
        "booked_order_value": round(booked, 2),
    }


def write_manifest(folder, delivery, released_before):
    expected = []
    if delivery["events"]:
        scopes = {
            "release": (delivery["events"], delivery["file_lines"]),
            "cumulative": (
                [e for d in released_before for e in d["events"]] + delivery["events"],
                sum(d["file_lines"] for d in released_before) + delivery["file_lines"],
            ),
        }
        for scope, (events, file_lines) in scopes.items():
            for metric, value in order_metrics(events, file_lines).items():
                expected.append({
                    "release_id": delivery["release_id"],
                    "scenario_id": f"{delivery['release_id']}_orders",
                    "target_table": BRONZE_ORDERS,
                    "metric_name": metric,
                    "expected_value": value,
                    "scope": scope,
                })

    manifest = {
        "release_id": delivery["release_id"],
        "dataset_version": C.DATASET_VERSION,
        "first_business_date": delivery["first_business_date"],
        "last_business_date": delivery["last_business_date"],
        "files": delivery["files"],
        "expected_results": expected,
        "planted_cases": delivery["planted_cases"],
    }
    with open(os.path.join(folder, delivery["release_id"], "manifest.json"), "w", newline="\n") as f:
        json.dump(manifest, f, indent=2)


# ============================================
# DELIVERIES
# ============================================
def write_deliveries(folder):
    """Build Solis's business history and write every delivery into folder"""
    rng = random.Random(C.SEED)

    customers = generate_customers(rng)
    products = generate_products()
    popularity = product_popularity(rng, products)

    days_2025 = [C.HISTORY_START + timedelta(days=n) for n in range((C.HISTORY_END - C.HISTORY_START).days + 1)]
    orders = generate_orders(rng, customers, products, popularity, days_2025, C.ORDERS_2025, C.FIRST_ORDER_ID)
    make_double_charge_order(orders, products)
    orders += generate_orders(rng, customers, products, popularity, C.NEW_YEAR_DAYS, C.NEW_YEAR_ORDERS,
                              C.FIRST_ORDER_ID + C.ORDERS_2025)

    # The last few EU orders of December 31 come in just before midnight, miss the day's export
    # and arrive in a second file after the 2 a.m. run
    dec_31_eu = [o for o in orders if o["business_date"] == C.LATE_EXPORT_DAY and o["region"] == "eu"]
    late_orders = dec_31_eu[-C.LATE_EXPORT_ORDERS:]
    for i, order in enumerate(late_orders):
        order["placed_at"] = datetime.combine(C.LATE_EXPORT_DAY, time(23, 40)) + timedelta(minutes=4 * i)
    late_ids = {o["order_id"] for o in late_orders}
    on_time_orders = [o for o in orders if o["order_id"] not in late_ids]

    deliveries = []

    # d000: the catalog system's product reference
    d000 = new_delivery("d000", C.HISTORY_END, C.HISTORY_END)
    path = f"pim/product_reference/{C.HISTORY_END.isoformat()}/product_reference_{C.HISTORY_END:%Y%m%d}_v001.csv"
    full_path = os.path.join(folder, "d000", path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    write_product_reference(products, full_path, C.HISTORY_END.isoformat(), "v001")
    d000["files"].append({"path": path, "system": "pim", "entity": "product_reference", "records": len(products)})
    deliveries.append(d000)

    # d001: a year of US and EU order exports
    d001 = new_delivery("d001", C.HISTORY_START, C.HISTORY_END)
    for day in days_2025:
        write_day(folder, d001, rng, on_time_orders, day)

    # The December 18 US export job failed after writing its file, and the retry wrote the same orders again
    day = C.DUPLICATE_EXPORT_DAY
    first_file = os.path.join(folder, "d001", order_file_path("us", day, 1))
    with open(first_file) as f:
        lines = f.read().splitlines()
    write_order_file(folder, d001, order_file_path("us", day, 2), lines)
    for line in lines:
        event = json.loads(line)
        planted_case(d001, "duplicate_export", "Duplicate export file", event["order_id"],
                     "Two bronze rows with the same event_id, one row in silver", 2)
    deliveries.append(d001)

    # d002: January 1, plus the late December 31 export
    d002 = new_delivery("d002", C.LATE_EXPORT_DAY, C.NEW_YEAR_DAYS[0])
    write_day(folder, d002, rng, orders, C.NEW_YEAR_DAYS[0])
    late_events = [order_event(o, C.LATE_EXPORT_SENT_AT) for o in late_orders]
    write_order_file(folder, d002, order_file_path("eu", C.LATE_EXPORT_DAY, 2), [json.dumps(e) for e in late_events])
    for event in late_events:
        planted_case(d002, "late_export", "Late export file", event["order_id"],
                     "Loaded with d002, business_date stays 2025-12-31", 2)
    deliveries.append(d002)

    # d003_01 to d003_03: the order system starts sending a promo code, then two bad records
    def add_promo_codes(region, events):
        for event in events:
            if rng.random() < 0.25:
                event["promo_code"] = rng.choice(PROMO_CODES)
        return [json.dumps(e) for e in events]

    def send_amount_as_text(region, events):
        lines = add_promo_codes(region, events)
        if region == "us":
            event = events[0]
            event["order_amount"] = f"{event['order_amount']:.2f} USD"
            lines[0] = json.dumps(event)
            planted_case(d003_02, "type_mismatch", "Amount sent as text", event["order_id"],
                         "order_amount is null and the text value is in _rescued_data", 2)
        return lines

    def cut_one_line(region, events):
        lines = add_promo_codes(region, events)
        if region == "eu":
            middle = len(lines) // 2
            lines[middle] = lines[middle][: len(lines[middle]) // 2]
            planted_case(d003_03, "malformed_line", "Malformed JSON line", events[middle]["order_id"],
                         "The line can't be parsed into an order", 2)
        return lines

    d003_01 = new_delivery("d003_01", C.NEW_YEAR_DAYS[1], C.NEW_YEAR_DAYS[1])
    write_day(folder, d003_01, rng, orders, C.NEW_YEAR_DAYS[1], add_promo_codes)
    deliveries.append(d003_01)

    d003_02 = new_delivery("d003_02", C.NEW_YEAR_DAYS[2], C.NEW_YEAR_DAYS[2])
    write_day(folder, d003_02, rng, orders, C.NEW_YEAR_DAYS[2], send_amount_as_text)
    deliveries.append(d003_02)

    d003_03 = new_delivery("d003_03", C.NEW_YEAR_DAYS[3], C.NEW_YEAR_DAYS[3])
    write_day(folder, d003_03, rng, orders, C.NEW_YEAR_DAYS[3], cut_one_line)
    deliveries.append(d003_03)

    for i, delivery in enumerate(deliveries):
        write_manifest(folder, delivery, deliveries[:i])
        count = len(delivery["files"])
        print(f"  prepared {delivery['release_id']}: {count} {'file' if count == 1 else 'files'}")

