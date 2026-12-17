import os
import random
from datetime import date, datetime, time, timedelta

from . import config as C
from .customers import generate_customer_changes, generate_customers
from .files import (add_file, new_delivery, planted_case, to_json, write_csv, write_json_lines,
                    write_kafka_events, write_manifest)
from .orders import (generate_orders, make_denver_order, make_double_charge_order, order_event,
                     product_popularity)
from .payments import first_capture_times, generate_payments
from .products import catalog_changes_feb_10, change_category, generate_products, write_product_reference
from .settlements import correct_settlements, generate_settlements, revise_settlements
from .shipments import generate_shipments

PROMO_CODES = ["NEWYEAR10", "WELCOME5"]


def days(first, last):
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def export_time(rng, day):
    """Each day's order export leaves the order system between 00:30 and 01:50 the next morning"""
    return datetime.combine(day + timedelta(days=1), time(0, 30)) + timedelta(minutes=rng.randint(0, 80))


def on_days(events, first, last):
    return [e for e in events if first <= e["occurred_at"].date() <= last]


# ============================================
# FILE WRITERS FOR EACH SOURCE
# ============================================
def order_file_path(region, day, sequence):
    return f"oms/order_events/{region}/{day.isoformat()}/orders_{region}_{day:%Y%m%d}_{sequence:03d}.json"


def write_order_day(folder, delivery, rng, orders, day, change_lines=None):
    """One export file per region for the day's orders. change_lines can plant a problem in a file."""
    for region in ["us", "eu"]:
        sent_at = export_time(rng, day)
        events = [order_event(o, sent_at) for o in orders if o["business_date"] == day and o["region"] == region]
        lines = change_lines(region, events) if change_lines else [to_json(e) for e in events]
        write_json_lines(folder, delivery, order_file_path(region, day, 1), "oms", "order_events", lines)


def group_events(events):
    """Group events into one file per day, or one per month for 2025's history"""
    groups = {}
    for event in sorted(events, key=lambda e: e["occurred_at"]):
        day = event["occurred_at"].date()
        key = (f"{day:%Y-%m}", f"{day:%Y%m}") if day <= C.HISTORY_END else (day.isoformat(), f"{day:%Y%m%d}")
        groups.setdefault(key, []).append(event)
    return groups.items()


def write_payment_files(folder, delivery, events, sequence=1):
    for (period, stamp), group in group_events(events):
        path = f"psp/payment_events/{period}/payment_events_{stamp}_{sequence:03d}.json"
        write_json_lines(folder, delivery, path, "psp", "payment_events", [to_json(e) for e in group])


def write_shipment_files(folder, delivery, events, sequence=1):
    for (period, stamp), group in group_events(events):
        path = f"wms/shipment_events/{period}/shipment_events_{stamp}_{sequence:03d}.csv"
        write_csv(folder, delivery, path, "wms", "shipment_events", group)


def write_catalog(folder, delivery, products, entity, day, version="v001"):
    if entity == "product_reference":
        path = f"pim/product_reference/{day.isoformat()}/product_reference_{day:%Y%m%d}_{version}.csv"
    else:
        path = f"pim/product_snapshots/{day.isoformat()}/product_snapshot_{day:%Y%m%d}_{version}.csv"
    full_path = os.path.join(folder, delivery["release_id"], path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    write_product_reference(products, full_path, day.isoformat(), version)
    add_file(delivery, path, "pim", entity, len(products), [])


def write_activity(folder, delivery, rng, orders, payments, shipments, first, last):
    """Orders, payments and shipments for a run of days"""
    for day in days(first, last):
        write_order_day(folder, delivery, rng, orders, day)
    write_payment_files(folder, delivery, on_days(payments, first, last))
    write_shipment_files(folder, delivery, on_days(shipments, first, last))


# ============================================
# DELIVERIES
# ============================================
def write_deliveries(folder):
    """Build Solis's business history and write every delivery into folder"""
    rng = random.Random(C.SEED)

    # --- The business history ---
    customers = generate_customers(rng)
    us_eu_customers = [c for c in customers if c["region"] in ("us", "eu")]
    apac_customers = [c for c in customers if c["region"] == "apac"]

    products = generate_products()
    popularity = product_popularity(rng, products)
    catalog_feb_10, (added_id, corrected_id, removed_id) = catalog_changes_feb_10(products)
    popularity[added_id] = popularity[removed_id]

    orders = generate_orders(rng, us_eu_customers, products, popularity,
                             days(C.HISTORY_START, C.HISTORY_END), C.ORDERS_2025, C.FIRST_ORDER_ID)
    double_charge = make_double_charge_order(orders, products)

    early_2026 = days(date(2026, 1, 1), date(2026, 2, 9))
    late_2026 = days(date(2026, 2, 10), C.COURSE_END)
    orders += generate_orders(rng, us_eu_customers, products, popularity, early_2026,
                              C.ORDERS_PER_DAY_2026 * len(early_2026), orders[-1]["order_id"] + 1)
    orders += generate_orders(rng, us_eu_customers, catalog_feb_10, popularity, late_2026,
                              C.ORDERS_PER_DAY_2026 * len(late_2026), orders[-1]["order_id"] + 1)
    denver_order = make_denver_order(orders)

    # The last few EU orders of December 31 come in just before midnight, miss the day's export
    # and arrive in a second file after the 2 a.m. run
    dec_31_eu = [o for o in orders if o["business_date"] == C.LATE_EXPORT_DAY and o["region"] == "eu"]
    late_orders = dec_31_eu[-C.LATE_EXPORT_ORDERS:]
    for i, order in enumerate(late_orders):
        order["placed_at"] = datetime.combine(C.LATE_EXPORT_DAY, time(23, 40)) + timedelta(minutes=4 * i)
    late_ids = {o["order_id"] for o in late_orders}
    on_time_orders = [o for o in orders if o["order_id"] not in late_ids]

    apac_products = [p for p in products if p["product_name"].startswith("Stride")]
    apac_orders = generate_orders(rng, apac_customers, apac_products, popularity,
                                  days(C.APAC_PILOT_START, C.APAC_LAUNCH_DAY),
                                  C.APAC_ORDERS_PER_DAY * len(days(C.APAC_PILOT_START, C.APAC_LAUNCH_DAY)),
                                  C.FIRST_APAC_ORDER_ID)

    # On the day of the double charge every other order is paid exactly once
    payments = generate_payments(rng, orders, clean_days={double_charge["business_date"]})
    shipments = generate_shipments(rng, first_capture_times(payments))

    deliveries = []

    # --- d000: the catalog system's product reference ---
    d000 = new_delivery("d000", C.HISTORY_END, C.HISTORY_END)
    write_catalog(folder, d000, products, "product_reference", C.HISTORY_END)
    deliveries.append(d000)

    # --- d001: a year of US and EU order exports ---
    d001 = new_delivery("d001", C.HISTORY_START, C.HISTORY_END)
    for day in days(C.HISTORY_START, C.HISTORY_END):
        write_order_day(folder, d001, rng, on_time_orders, day)

    # The December 18 US export job failed after writing its file, and the retry wrote the same orders again
    day = C.DUPLICATE_EXPORT_DAY
    with open(f"{folder}/d001/{order_file_path('us', day, 1)}") as f:
        lines = f.read().splitlines()
    write_json_lines(folder, d001, order_file_path("us", day, 2), "oms", "order_events", lines)
    for record in d001["records"]["bronze.oms_order_events"][-len(lines):]:
        planted_case(d001, "duplicate_export", "Duplicate export file", "order", record["order_id"],
                     "Two bronze rows with the same event_id, one row in silver", 2)

    # Live checkouts for the Chapter 2 Kafka demo, outside the order history
    demo = generate_orders(rng, us_eu_customers, products, popularity, [date(2026, 1, 4)], 50, 900001)
    write_kafka_events(folder, d001, "checkout_events", C.CHECKOUT_TOPIC,
                       [order_event(o, o["placed_at"]) for o in demo])
    deliveries.append(d001)

    # --- d002: January 1, plus the late December 31 export ---
    d002 = new_delivery("d002", C.LATE_EXPORT_DAY, date(2026, 1, 1))
    write_order_day(folder, d002, rng, orders, date(2026, 1, 1))
    late_events = [order_event(o, C.LATE_EXPORT_SENT_AT) for o in late_orders]
    write_json_lines(folder, d002, order_file_path("eu", C.LATE_EXPORT_DAY, 2), "oms", "order_events",
                     [to_json(e) for e in late_events])
    for event in late_events:
        planted_case(d002, "late_export", "Late export file", "order", event["order_id"],
                     "Loaded with d002, business_date stays 2025-12-31", 2)
    deliveries.append(d002)

    # --- d003_01 to d003_03: the order system starts sending a promo code, then two bad records ---
    def add_promo_codes(region, events):
        for event in events:
            if rng.random() < 0.25:
                event["promo_code"] = rng.choice(PROMO_CODES)
        return [to_json(e) for e in events]

    def send_amount_as_text(region, events):
        lines = add_promo_codes(region, events)
        if region == "us":
            event = events[0]
            event["order_amount"] = f"{event['order_amount']:.2f} USD"
            lines[0] = to_json(event)
            planted_case(d003_02, "type_mismatch", "Amount sent as text", "order", event["order_id"],
                         "order_amount is null and the text value is in _rescued_data", 2)
        return lines

    def cut_one_line(region, events):
        lines = add_promo_codes(region, events)
        if region == "eu":
            middle = len(lines) // 2
            lines[middle] = lines[middle][: len(lines[middle]) // 2]
            planted_case(d003_03, "malformed_line", "Malformed JSON line", "order", events[middle]["order_id"],
                         "The line can't be parsed into an order", 2)
        return lines

    d003_01 = new_delivery("d003_01", date(2026, 1, 2), date(2026, 1, 2))
    write_order_day(folder, d003_01, rng, orders, date(2026, 1, 2), add_promo_codes)
    deliveries.append(d003_01)

    d003_02 = new_delivery("d003_02", date(2026, 1, 3), date(2026, 1, 3))
    write_order_day(folder, d003_02, rng, orders, date(2026, 1, 3), send_amount_as_text)
    deliveries.append(d003_02)

    d003_03 = new_delivery("d003_03", date(2026, 1, 4), date(2026, 1, 4))
    write_order_day(folder, d003_03, rng, orders, date(2026, 1, 4), cut_one_line)
    deliveries.append(d003_03)

    # --- d004_01 to d004_03: payments, staged so a watermark has something to drop ---
    jan_4 = date(2026, 1, 4)
    jan_4_events = on_days(payments, jan_4, jan_4)
    moves_time_forward = [e for e in jan_4_events if e["occurred_at"].time() >= time(20, 0)]
    latest = max(e["occurred_at"] for e in moves_time_forward)

    # Three captured payments held back, captured exactly 40 minutes, 3 hours and 6.5 hours
    # before the latest event time the pipeline has seen
    authorized = {e["payment_id"]: e["occurred_at"] for e in payments if e["payment_status"] == "authorized"}
    withheld = []
    for delay in [timedelta(minutes=40), timedelta(hours=3), timedelta(hours=6, minutes=30)]:
        captured_at = latest - delay
        candidates = [e for e in jan_4_events if e["payment_status"] == "captured" and e not in withheld
                      and authorized[e["payment_id"]] < captured_at < latest]
        event = min(candidates, key=lambda e: abs(e["occurred_at"] - captured_at))
        withheld.append(event)
        event["occurred_at"] = captured_at
    moves_time_forward = [e for e in moves_time_forward if e not in withheld]

    # A payment that reaches the pipeline before its order does
    first_jan_5_order = next(o for o in orders if o["business_date"] == date(2026, 1, 5) and o["region"] == "us")
    early_payment = [e for e in payments if e["order_id"] == first_jan_5_order["order_id"]]

    staged = withheld + moves_time_forward + early_payment
    d004_01 = new_delivery("d004_01", C.HISTORY_START, jan_4)
    write_payment_files(folder, d004_01, [e for e in on_days(payments, C.HISTORY_START, jan_4) if e not in staged])
    for event in payments:
        if event["order_id"] == C.DOUBLE_CHARGE_ORDER_ID and event["payment_status"] == "captured":
            planted_case(d004_01, "double_charge", "Two captured payments for one order", "payment",
                         event["payment_id"], "Both captures count, one order, $259.98 captured", 3)
    deliveries.append(d004_01)

    d004_02 = new_delivery("d004_02", jan_4, jan_4)
    write_payment_files(folder, d004_02, moves_time_forward, sequence=2)
    deliveries.append(d004_02)

    d004_03 = new_delivery("d004_03", jan_4, date(2026, 1, 5))
    late_sent_at = datetime(2026, 1, 5, 0, 20)
    write_payment_files(folder, d004_03, [dict(e, published_at=late_sent_at) for e in withheld], sequence=3)
    write_payment_files(folder, d004_03, early_payment)
    for event, delay in zip(withheld, ["40 minutes", "3 hours", "6.5 hours"]):
        planted_case(d004_03, "late_payment", f"Payment {delay} late", "payment_event", event["payment_event_id"],
                     "Kept or dropped depending on the watermark delay", 3)
    planted_case(d004_03, "payment_before_order", "Payment arrives before its order", "order",
                 first_jan_5_order["order_id"], "Matched once the order arrives in d006_01", 3)
    deliveries.append(d004_03)

    # --- d005_01 and d005_02: shipments, then a catalog correction ---
    d005_01 = new_delivery("d005_01", C.HISTORY_START, jan_4)
    write_shipment_files(folder, d005_01, on_days(shipments, C.HISTORY_START, jan_4))
    deliveries.append(d005_01)

    catalog = change_category(products, *C.CATEGORY_CORRECTION)
    d005_02 = new_delivery("d005_02", jan_4, jan_4)
    write_catalog(folder, d005_02, catalog, "product_reference", jan_4, "v002")
    planted_case(d005_02, "category_correction", "Product moved to another category", "product",
                 C.CATEGORY_CORRECTION[0], "Rows joined earlier keep the old category", 3)
    deliveries.append(d005_02)

    # --- d006_01 and d006_02: three more days of activity, then a second category change ---
    # January 5 already has a payment file from d004_03, so its main file is the second one
    jan_5 = date(2026, 1, 5)
    d006_01 = new_delivery("d006_01", jan_5, date(2026, 1, 7))
    not_jan_5 = [e for e in payments if e["occurred_at"].date() != jan_5]
    write_activity(folder, d006_01, rng, orders, not_jan_5, shipments, jan_5, date(2026, 1, 7))
    write_payment_files(folder, d006_01, [e for e in on_days(payments, jan_5, jan_5) if e not in early_payment],
                        sequence=2)
    deliveries.append(d006_01)

    catalog = change_category(catalog, *C.SECOND_CATEGORY_CHANGE)
    d006_02 = new_delivery("d006_02", date(2026, 1, 7), date(2026, 1, 7))
    write_catalog(folder, d006_02, catalog, "product_reference", date(2026, 1, 7), "v003")
    planted_case(d006_02, "category_change", "Second category change", "product",
                 C.SECOND_CATEGORY_CHANGE[0], "The materialized view follows the change", 4)
    deliveries.append(d006_02)

    # --- d007_01 and d007_02: the APAC partner's history, then the APAC launch ---
    d007_01 = new_delivery("d007_01", C.APAC_PILOT_START, date(2026, 2, 1))
    for month_start in [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1)]:
        month = [o for o in apac_orders if o["business_date"].replace(day=1) == month_start]
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        sent_at = datetime.combine(next_month, time(2, 0))
        path = f"oms/order_events/apac/{month_start:%Y-%m}/orders_apac_{month_start:%Y%m}_001.json"
        write_json_lines(folder, d007_01, path, "oms", "order_events", [to_json(order_event(o, sent_at)) for o in month])
    write_activity(folder, d007_01, rng, orders, payments, shipments, date(2026, 1, 8), date(2026, 2, 1))
    deliveries.append(d007_01)

    d007_02 = new_delivery("d007_02", C.APAC_LAUNCH_DAY, C.APAC_LAUNCH_DAY)
    write_activity(folder, d007_02, rng, orders, payments, shipments, C.APAC_LAUNCH_DAY, C.APAC_LAUNCH_DAY)

    # The live feed starts by sending the last week of January again, which the partner already sent
    overlap = [o for o in apac_orders if date(2026, 1, 26) <= o["business_date"] <= date(2026, 1, 31)]
    launch_day = [o for o in apac_orders if o["business_date"] == C.APAC_LAUNCH_DAY]
    live_events = [order_event(o, datetime(2026, 2, 2, 0, 5)) for o in overlap]
    live_events += [order_event(o, o["placed_at"] + timedelta(seconds=30)) for o in launch_day]
    write_kafka_events(folder, d007_02, "apac_orders", C.APAC_ORDERS_TOPIC, live_events)
    for order in overlap:
        planted_case(d007_02, "cutover_overlap", "APAC order sent twice", "order", order["order_id"],
                     "Exactly one row in silver", 5)
    deliveries.append(d007_02)

    # --- d008: the customer extract, the first product snapshot and a week of activity ---
    d008 = new_delivery("d008", date(2026, 2, 3), date(2026, 2, 9))
    extract = [{k: v for k, v in c.items() if k != "order_weight"} | {"updated_at": datetime(2026, 2, 1)}
               for c in customers]
    write_csv(folder, d008, "crm/customer_extract/2026-02-01/customers_full_20260201.csv", "crm",
              "customer_extract", extract)
    write_catalog(folder, d008, catalog, "product_snapshots", date(2026, 2, 3))
    write_activity(folder, d008, rng, orders, payments, shipments, date(2026, 2, 3), date(2026, 2, 9))
    deliveries.append(d008)

    # --- d009: customer changes, a changed catalog and another week of activity ---
    d009 = new_delivery("d009", date(2026, 2, 10), date(2026, 2, 16))
    changes, cases = generate_customer_changes(rng, customers)
    for day in sorted({c["published_at"].date() for c in changes}):
        day_changes = [c for c in changes if c["published_at"].date() == day]
        path = f"crm/customer_changes/{day.isoformat()}/customer_changes_{day:%Y%m%d}_001.json"
        write_json_lines(folder, d009, path, "crm", "customer_changes", [to_json(c) for c in day_changes])
    for case_id, case_name, customer_id, outcome in cases:
        planted_case(d009, case_id, case_name, "customer", customer_id, outcome, 6)
    planted_case(d009, "denver_order", "Order placed from Denver", "order", denver_order["order_id"],
                 "Joins to the Denver version of the customer", 6)

    feb_10_catalog = change_category(catalog_feb_10, *C.CATEGORY_CORRECTION)
    feb_10_catalog = change_category(feb_10_catalog, *C.SECOND_CATEGORY_CHANGE)
    write_catalog(folder, d009, feb_10_catalog, "product_snapshots", date(2026, 2, 10))
    for case_id, case_name, product_id in [("product_added", "Product added", added_id),
                                           ("product_corrected", "Product repriced", corrected_id),
                                           ("product_removed", "Product removed", removed_id)]:
        planted_case(d009, case_id, case_name, "product", product_id,
                     "dim_products changes, past order lines keep their values", 6)

    # One shipment's "shipped" event arrives after its "delivered" event
    week = on_days(shipments, date(2026, 2, 10), date(2026, 2, 16))
    by_shipment = {}
    for event in week:
        by_shipment.setdefault(event["shipment_id"], {})[event["shipment_status"]] = event
    shipped = next(s["shipped"] for s in by_shipment.values() if "shipped" in s and "delivered" in s)
    week.remove(shipped)

    write_activity(folder, d009, rng, orders, payments, [], date(2026, 2, 10), date(2026, 2, 16))
    write_shipment_files(folder, d009, week)
    write_csv(folder, d009, "wms/shipment_events/2026-02-16/shipment_events_20260216_002.csv", "wms",
              "shipment_events", [dict(shipped, published_at=datetime(2026, 2, 16, 23, 30))])
    planted_case(d009, "shipment_out_of_sequence", "Shipped event after delivered", "shipment",
                 shipped["shipment_id"], "Latest status stays delivered", 6)
    deliveries.append(d009)

    # --- d010 to d011_02: the payment provider's settlement extracts and their revisions ---
    d010 = new_delivery("d010", date(2025, 11, 1), date(2026, 2, 16))
    delivered_payments = on_days(payments, C.HISTORY_START, date(2026, 2, 16))
    settlements = generate_settlements(delivered_payments, date(2025, 11, 1), date(2026, 2, 16),
                                       datetime(2026, 2, 16, 23, 0))
    write_csv(folder, d010, "psp/settlements/2026-02-16/settlements_20260216_v001.csv", "psp", "settlements",
              settlements)
    deliveries.append(d010)

    d011_01 = new_delivery("d011_01", date(2026, 2, 12), date(2026, 2, 16))
    revised = revise_settlements(rng, settlements, date(2026, 2, 12), datetime(2026, 2, 17, 6, 0))
    write_csv(folder, d011_01, "psp/settlements/2026-02-17/settlements_20260217_v002.csv", "psp", "settlements",
              revised)
    planted_case(d011_01, "settlement_revision", "Recent dates resent", "settlement_date", "2026-02-12 to 2026-02-16",
                 "Only the window's dates are replaced", 7)
    deliveries.append(d011_01)

    d011_02 = new_delivery("d011_02", date(2026, 2, 16), date(2026, 2, 16))
    corrected = correct_settlements(rng, revised, 8, datetime(2026, 2, 17, 9, 0))
    write_csv(folder, d011_02, "psp/settlements/2026-02-17/settlements_20260217_v003.csv", "psp", "settlements",
              corrected)
    for row in corrected:
        planted_case(d011_02, "settlement_correction", "Corrected settlement", "settlement", row["settlement_id"],
                     "Only these settlements are replaced", 7)
    deliveries.append(d011_02)

    # --- d012_01 and d012_02: fresh checkouts, then their payments one release later ---
    feb_17 = date(2026, 2, 17)
    d012_01 = new_delivery("d012_01", feb_17, feb_17)
    write_order_day(folder, d012_01, rng, orders, feb_17)
    deliveries.append(d012_01)

    d012_02 = new_delivery("d012_02", feb_17, feb_17)
    write_payment_files(folder, d012_02, on_days(payments, feb_17, feb_17))
    deliveries.append(d012_02)

    # --- d013: a bad delivery, with a control file whose totals don't match ---
    feb_18 = date(2026, 2, 18)
    d013 = new_delivery("d013", feb_18, feb_18)
    feb_18_orders = [dict(o, lines=[dict(line) for line in o["lines"]]) for o in orders if o["business_date"] == feb_18]
    us = [o for o in feb_18_orders if o["region"] == "us"]
    problems = [
        ("missing_customer", "Missing customer ID", "customer_id", None),
        ("missing_customer", "Missing customer ID", "customer_id", None),
        ("zero_quantity", "Quantity of zero", "quantity", 0),
        ("negative_quantity", "Negative quantity", "quantity", -1),
        ("unknown_product", "Unknown product ID", "product_id", "P9999"),
        ("unknown_product", "Unknown product ID", "product_id", "P9999"),
    ]
    for order, (case_id, case_name, field, value) in zip(us, problems):
        if field == "customer_id":
            order["customer_id"] = value
        else:
            order["lines"][0][field] = value
        planted_case(d013, case_id, case_name, "order", order["order_id"], "Caught by an expectation", 9)
    write_order_day(folder, d013, rng, feb_18_orders, feb_18)
    write_payment_files(folder, d013, on_days(payments, feb_18, feb_18))

    controls = []
    for region in ["us", "eu"]:
        region_orders = [o for o in feb_18_orders if o["region"] == region]
        total = round(sum(o["order_amount"] for o in region_orders), 2)
        if region == "us":
            total = round(total + 250.00, 2)  # the source system's control total is wrong
        controls.append({"business_date": feb_18, "region": region, "record_count": len(region_orders),
                         "total_amount": f"{total:.2f}", "currency_code": "USD"})
    write_csv(folder, d013, "oms/order_controls/2026-02-18/orders_control_20260218.csv", "oms", "order_controls",
              controls)
    planted_case(d013, "wrong_control_total", "Control total doesn't match", "control_file", "us",
                 "The control check fails for the US", 9)
    deliveries.append(d013)

    # --- d014_01 and d014_02: a failed EU load, then the corrected export ---
    feb_19 = date(2026, 2, 19)

    def break_eu_file(region, events):
        lines = [to_json(e) for e in events]
        if region == "eu":
            lines[0] = lines[0][: len(lines[0]) // 2]
            planted_case(d014_01, "failed_eu_load", "Malformed EU export", "file",
                         order_file_path("eu", feb_19, 1), "The EU flow fails, the US flow loads", 10)
        return lines

    d014_01 = new_delivery("d014_01", feb_19, feb_19)
    write_order_day(folder, d014_01, rng, orders, feb_19, break_eu_file)
    deliveries.append(d014_01)

    d014_02 = new_delivery("d014_02", feb_19, feb_19)
    eu_events = [order_event(o, datetime(2026, 2, 20, 9, 30)) for o in orders
                 if o["business_date"] == feb_19 and o["region"] == "eu"]
    write_json_lines(folder, d014_02, order_file_path("eu", feb_19, 2), "oms", "order_events",
                     [to_json(e) for e in eu_events])
    deliveries.append(d014_02)

    for i, delivery in enumerate(deliveries):
        write_manifest(folder, delivery, deliveries[:i])
        count = len(delivery["files"])
        print(f"  prepared {delivery['release_id']}: {count} {'file' if count == 1 else 'files'}")
