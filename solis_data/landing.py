import random
from datetime import date, datetime, time, timedelta

from . import config as C
from .customers import generate_customer_changes, generate_customers
from .files import Landing, days, to_json
from .orders import (generate_orders, make_denver_order, make_double_charge_order, order_event,
                     product_popularity)
from .payments import first_capture_times, generate_payments
from .products import catalog_changes_feb_10, change_category, generate_products, product_rows
from .settlements import correct_settlements, generate_settlements, revise_settlements
from .shipments import generate_shipments

PROMO_CODES = ["NEWYEAR10", "WELCOME5"]


def export_time(rng, day):
    """Each day's order export leaves the order system between 00:30 and 01:50 the next morning"""
    return datetime.combine(day + timedelta(days=1), time(0, 30)) + timedelta(minutes=rng.randint(0, 80))


def on_days(events, first, last):
    return [e for e in events if first <= e["occurred_at"].date() <= last]


def latest_published(events):
    return max(e["published_at"] for e in events)


# ============================================
# FILE PATHS
# ============================================
# Folders use the business date. A file that arrives late keeps its business-date folder
# and is named by the day it arrived.
def order_file_path(region, business_day, sequence=1, arrival_day=None):
    stamp = arrival_day or business_day
    return f"oms/order_events/{region}/{business_day.isoformat()}/orders_{region}_{stamp:%Y%m%d}_{sequence:03d}.json"


def payment_file_path(period, stamp, sequence=1):
    return f"psp/payment_events/{period}/payment_events_{stamp}_{sequence:03d}.json"


def shipment_file_path(period, stamp, sequence=1):
    return f"wms/shipment_events/{period}/shipment_events_{stamp}_{sequence:03d}.csv"


def event_period(day):
    """Payment and warehouse files hold one month each for 2025's history, one day each after that"""
    if day <= C.HISTORY_END:
        return f"{day:%Y-%m}", f"{day:%Y%m}"
    return day.isoformat(), f"{day:%Y%m%d}"


# ============================================
# FILES FOR EACH SOURCE
# ============================================
def add_order_day(landing, rng, orders, day, change_lines=None):
    """One export file per region for the day's orders. change_lines can plant a problem in a file."""
    sent = {}
    for region in ["us", "eu"]:
        sent_at = export_time(rng, day)
        events = [order_event(o, sent_at) for o in orders if o["business_date"] == day and o["region"] == region]
        path = order_file_path(region, day)
        lines = change_lines(region, events, path) if change_lines else [to_json(e) for e in events]
        landing.add_json_lines(path, "oms", "order_events", lines, sent_at)
        sent[region] = sent_at
    return sent


def group_events(events):
    groups = {}
    for event in sorted(events, key=lambda e: e["occurred_at"]):
        groups.setdefault(event_period(event["occurred_at"].date()), []).append(event)
    return groups.items()


def add_payment_files(landing, events, sequence=1):
    for (period, stamp), group in group_events(events):
        landing.add_json_lines(payment_file_path(period, stamp, sequence), "psp", "payment_events",
                               [to_json(e) for e in group], latest_published(group))


def add_shipment_files(landing, events, sequence=1):
    for (period, stamp), group in group_events(events):
        landing.add_csv(shipment_file_path(period, stamp, sequence), "wms", "shipment_events", group, latest_published(group))


def add_catalog(landing, products, entity, as_of, version, arrived_at):
    name = "product_reference" if entity == "product_reference" else "product_snapshot"
    path = f"pim/{entity}/{as_of.isoformat()}/{name}_{as_of:%Y%m%d}_{version}.csv"
    landing.add_csv(path, "pim", entity, product_rows(products, as_of.isoformat(), version), arrived_at)
    return path


# ============================================
# EVERY FILE THE COURSE LANDS
# ============================================
def write_landing_files(folder):
    """Build Solis's business history and write every landing window into folder"""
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
    late_2026 = days(date(2026, 2, 10), date(2026, 2, 19))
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

    # The first US order of January 5 is placed late that evening. Its payment comes through before
    # midnight, but the order misses the day's export and arrives after the 2 a.m. run on January 6.
    jan_5 = date(2026, 1, 5)
    paid_first = next(o for o in orders if o["business_date"] == jan_5 and o["region"] == "us")
    paid_first["placed_at"] = datetime(2026, 1, 5, 23, 20)

    late_ids = {o["order_id"] for o in late_orders} | {paid_first["order_id"]}
    on_time_orders = [o for o in orders if o["order_id"] not in late_ids]

    apac_products = [p for p in products if p["product_name"].startswith("Stride")]
    apac_orders = generate_orders(rng, apac_customers, apac_products, popularity,
                                  days(C.APAC_PILOT_START, C.APAC_LAUNCH_DAY),
                                  C.APAC_ORDERS_PER_DAY * len(days(C.APAC_PILOT_START, C.APAC_LAUNCH_DAY)),
                                  C.FIRST_APAC_ORDER_ID)

    # On the day of the double charge every other order is paid exactly once
    payments = generate_payments(rng, orders, clean_days={double_charge["business_date"]})
    shipments = generate_shipments(rng, first_capture_times(payments))

    # February 20 to 23 were added after the rest of the history. They use their own random generator,
    # so every earlier order, payment and export time stays as it was.
    extra_rng = random.Random(C.SEED + 1)
    extra_days = days(date(2026, 2, 20), C.COURSE_END)
    extra_orders = generate_orders(extra_rng, us_eu_customers, catalog_feb_10, popularity, extra_days,
                                   C.ORDERS_PER_DAY_2026 * len(extra_days), orders[-1]["order_id"] + 1)
    extra_payments = generate_payments(extra_rng, extra_orders,
                                       first_number=max(int(e["payment_id"][3:]) for e in payments) + 1)
    shipments += generate_shipments(extra_rng, first_capture_times(extra_payments))
    orders += extra_orders
    on_time_orders += extra_orders
    payments += extra_payments

    # Solis's own APAC storefront takes its first orders on launch day. They're paid and shipped
    # like any other order, with their own random generator so nothing else changes.
    launch_rng = random.Random(C.SEED + 2)
    launch_day = [o for o in apac_orders if o["business_date"] == C.APAC_LAUNCH_DAY]
    apac_payments = generate_payments(launch_rng, launch_day, clean_days={C.APAC_LAUNCH_DAY},
                                      first_number=max(int(e["payment_id"][3:]) for e in payments) + 1)
    apac_shipments = generate_shipments(launch_rng, first_capture_times(apac_payments))

    landing = Landing()

    # --- The catalog system's first product reference ---
    add_catalog(landing, products, "product_reference", C.HISTORY_END, "v001", datetime(2025, 12, 31, 9, 0))

    # --- Order exports, one file per region for every day ---
    def add_promo_codes(region, events, path):
        for event in events:
            if rng.random() < 0.25:
                event["promo_code"] = rng.choice(PROMO_CODES)
        return [to_json(e) for e in events]

    def send_amount_as_text(region, events, path):
        lines = add_promo_codes(region, events, path)
        if region == "us":
            event = events[0]
            event["order_amount"] = f"{event['order_amount']:.2f} USD"
            lines[0] = to_json(event)
            landing.plant(path, "type_mismatch", "Amount sent as text", "order", event["order_id"],
                          "order_amount is null and the text value is in _rescued_data", 2)
        return lines

    def cut_one_line(region, events, path):
        lines = add_promo_codes(region, events, path)
        if region == "eu":
            middle = len(lines) // 2
            lines[middle] = lines[middle][: len(lines[middle]) // 2]
            landing.plant(path, "malformed_line", "Malformed JSON line", "order", events[middle]["order_id"],
                          "The line can't be parsed into an order", 2)
        return lines

    def break_eu_file(region, events, path):
        lines = [to_json(e) for e in events]
        if region == "eu":
            lines[0] = lines[0][: len(lines[0]) // 2]
            landing.plant(path, "failed_eu_load", "Malformed EU export", "file", path,
                          "The EU flow fails, the US flow loads", 10)
        return lines

    # A bad export: six US orders with problems, and a control file whose totals don't match
    bad_day = date(2026, 2, 21)
    bad_orders = [dict(o, lines=[dict(line) for line in o["lines"]]) for o in on_time_orders
                  if o["business_date"] == bad_day]
    problems = [
        ("missing_customer", "Missing customer ID", "customer_id", None),
        ("missing_customer", "Missing customer ID", "customer_id", None),
        ("zero_quantity", "Quantity of zero", "quantity", 0),
        ("negative_quantity", "Negative quantity", "quantity", -1),
        ("unknown_product", "Unknown product ID", "product_id", "P9999"),
        ("unknown_product", "Unknown product ID", "product_id", "P9999"),
    ]
    for order, (case_id, case_name, field, value) in zip([o for o in bad_orders if o["region"] == "us"], problems):
        if field == "customer_id":
            order["customer_id"] = value
        else:
            order["lines"][0][field] = value
        landing.plant(order_file_path("us", bad_day), case_id, case_name, "order", order["order_id"],
                      "Caught by an expectation", 9)

    failed_day = date(2026, 2, 22)
    change_lines = {
        date(2026, 1, 2): add_promo_codes,
        date(2026, 1, 3): send_amount_as_text,
        date(2026, 1, 4): cut_one_line,
        failed_day: break_eu_file,
    }
    for day in days(C.HISTORY_START, C.COURSE_END):
        sent = add_order_day(landing, rng, bad_orders if day == bad_day else on_time_orders, day,
                             change_lines.get(day))
        if day == bad_day:
            control_sent_at = max(sent.values()) + timedelta(minutes=2)

    # The December 18 US export job failed after writing its file, and the retry wrote the same orders again
    first = next(f for f in landing.files if f["path"] == order_file_path("us", C.DUPLICATE_EXPORT_DAY))
    retry = order_file_path("us", C.DUPLICATE_EXPORT_DAY, sequence=2)
    landing.add_json_lines(retry, "oms", "order_events", first["content"].splitlines(),
                           first["arrived_at"] + timedelta(minutes=5))
    for record in first["records"]:
        landing.plant(retry, "duplicate_export", "Duplicate export file", "order", record["order_id"],
                      "Two bronze rows with the same event_id, one row in silver", 2)

    # The late December 31 EU orders
    path = order_file_path("eu", C.LATE_EXPORT_DAY, arrival_day=C.LATE_EXPORT_SENT_AT.date())
    late_events = [order_event(o, C.LATE_EXPORT_SENT_AT) for o in late_orders]
    landing.add_json_lines(path, "oms", "order_events", [to_json(e) for e in late_events], C.LATE_EXPORT_SENT_AT)
    for event in late_events:
        landing.plant(path, "late_export", "Late export file", "order", event["order_id"],
                      "Lands on January 1, business_date stays 2025-12-31", 2)

    # The January 5 order whose payment came first
    sent_at = datetime(2026, 1, 6, 3, 5)
    path = order_file_path("us", jan_5, arrival_day=sent_at.date())
    landing.add_json_lines(path, "oms", "order_events", [to_json(order_event(paid_first, sent_at))], sent_at)

    # The corrected EU export for the failed load, sent the next morning
    sent_at = datetime(2026, 2, 23, 9, 30)
    path = order_file_path("eu", failed_day, arrival_day=sent_at.date())
    eu_events = [order_event(o, sent_at) for o in on_time_orders if o["business_date"] == failed_day and o["region"] == "eu"]
    landing.add_json_lines(path, "oms", "order_events", [to_json(e) for e in eu_events], sent_at)

    # The order system's control totals for the bad export
    controls = []
    for region in ["us", "eu"]:
        region_orders = [o for o in bad_orders if o["region"] == region]
        total = round(sum(o["order_amount"] for o in region_orders), 2)
        if region == "us":
            total = round(total + 250.00, 2)  # the source system's control total is wrong
        controls.append({"business_date": bad_day, "region": region, "record_count": len(region_orders),
                         "total_amount": f"{total:.2f}", "currency_code": "USD"})
    path = f"oms/order_controls/{bad_day.isoformat()}/orders_control_{bad_day:%Y%m%d}.csv"
    landing.add_csv(path, "oms", "order_controls", controls, control_sent_at)
    landing.plant(path, "wrong_control_total", "Control total doesn't match", "control_file", "us",
                  "The control check fails for the US", 9)

    # --- Payment events ---
    # Three January 4 captures are held back, captured exactly 40 minutes, 3 hours and 6.5 hours
    # before the latest January 4 event, and sent after the 2 a.m. run on January 5
    jan_4 = date(2026, 1, 4)
    jan_4_events = on_days(payments, jan_4, jan_4)
    latest = max(e["occurred_at"] for e in jan_4_events)
    authorized = {e["payment_id"]: e["occurred_at"] for e in payments if e["payment_status"] == "authorized"}
    withheld = []
    for delay in [timedelta(minutes=40), timedelta(hours=3), timedelta(hours=6, minutes=30)]:
        captured_at = latest - delay
        candidates = [e for e in jan_4_events if e["payment_status"] == "captured" and e not in withheld
                      and authorized[e["payment_id"]] < captured_at < latest]
        event = min(candidates, key=lambda e: abs(e["occurred_at"] - captured_at))
        withheld.append(event)
        event["occurred_at"] = captured_at

    late_sent_at = datetime(2026, 1, 5, 2, 20)
    path = payment_file_path(jan_4.isoformat(), f"{late_sent_at:%Y%m%d}")
    withheld.sort(key=lambda e: e["occurred_at"])
    landing.add_json_lines(path, "psp", "payment_events",
                           [to_json(dict(e, published_at=late_sent_at)) for e in withheld], late_sent_at)
    for event in withheld:
        delay = {timedelta(minutes=40): "40 minutes", timedelta(hours=3): "3 hours",
                 timedelta(hours=6, minutes=30): "6.5 hours"}[latest - event["occurred_at"]]
        landing.plant(path, "late_payment", f"Payment {delay} late", "payment_event", event["payment_event_id"],
                      "Kept or dropped depending on the watermark delay", 3)

    landing.plant(payment_file_path(*event_period(jan_5)), "payment_before_order", "Payment arrives before its order",
                  "order", paid_first["order_id"], "Matched once the order lands on January 6", 3)

    # The payments for February 19's fresh checkouts are held back and sent the next morning
    fresh_day = date(2026, 2, 19)
    held = on_days(payments, fresh_day, fresh_day)
    held_sent_at = datetime(2026, 2, 20, 8, 0)
    landing.add_json_lines(payment_file_path(fresh_day.isoformat(), f"{held_sent_at:%Y%m%d}"), "psp",
                           "payment_events", [to_json(dict(e, published_at=held_sent_at)) for e in held], held_sent_at)

    sent_late = {e["payment_event_id"] for e in withheld + held}
    add_payment_files(landing, [e for e in on_days(payments, C.HISTORY_START, C.LAST_DAY)
                                if e["payment_event_id"] not in sent_late])

    for event in payments:
        if event["order_id"] == C.DOUBLE_CHARGE_ORDER_ID and event["payment_status"] == "captured":
            landing.plant(payment_file_path(*event_period(event["occurred_at"].date())), "double_charge",
                          "Two captured payments for one order", "payment", event["payment_id"],
                          "Both captures count, one order, $259.98 captured", 3)

    add_payment_files(landing, apac_payments, sequence=2)

    # --- Warehouse events ---
    # One shipment's "shipped" event arrives on February 16, after its "delivered" event
    by_shipment = {}
    for event in on_days(shipments, date(2026, 2, 10), date(2026, 2, 16)):
        by_shipment.setdefault(event["shipment_id"], {})[event["shipment_status"]] = event
    shipped = next(s["shipped"] for s in by_shipment.values() if "shipped" in s and "delivered" in s)

    add_shipment_files(landing, [e for e in on_days(shipments, C.HISTORY_START, C.LAST_DAY) if e is not shipped])
    sent_at = datetime(2026, 2, 16, 23, 30)
    path = shipment_file_path(shipped["occurred_at"].date().isoformat(), f"{sent_at:%Y%m%d}")
    landing.add_csv(path, "wms", "shipment_events", [dict(shipped, published_at=sent_at)], sent_at)
    landing.plant(path, "shipment_out_of_sequence", "Shipped event after delivered", "shipment",
                  shipped["shipment_id"], "Latest status stays delivered", 6)

    add_shipment_files(landing, apac_shipments, sequence=2)

    # --- Catalog corrections ---
    catalog = change_category(products, *C.CATEGORY_CORRECTION)
    path = add_catalog(landing, catalog, "product_reference", jan_4, "v002", datetime(2026, 1, 5, 9, 0))
    landing.plant(path, "category_correction", "Product moved to another category", "product",
                  C.CATEGORY_CORRECTION[0], "Rows joined earlier keep the old category", 3)

    catalog = change_category(catalog, *C.SECOND_CATEGORY_CHANGE)
    path = add_catalog(landing, catalog, "product_reference", date(2026, 1, 7), "v003", datetime(2026, 1, 7, 9, 0))
    landing.plant(path, "category_change", "Second category change", "product",
                  C.SECOND_CATEGORY_CHANGE[0], "The materialized view follows the change", 4)

    # --- The APAC partner's archive, handed over on February 1, then the live feed ---
    # The archive has its own folder, so the daily order exports don't pick it up
    archive_sent_at = datetime(2026, 2, 1, 10, 0)
    for month_start in [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1)]:
        month = [o for o in apac_orders if o["business_date"].replace(day=1) == month_start]
        path = f"oms/order_history/apac/{month_start:%Y-%m}/orders_apac_{month_start:%Y%m}_001.json"
        landing.add_json_lines(path, "oms", "order_events", [to_json(order_event(o, archive_sent_at)) for o in month],
                               archive_sent_at)

    # The live feed starts by sending the last week of January again, which the partner already sent
    overlap = [o for o in apac_orders if date(2026, 1, 26) <= o["business_date"] <= date(2026, 1, 31)]
    live_events = [order_event(o, datetime(2026, 2, 2, 0, 5)) for o in overlap]
    live_events += [order_event(o, o["placed_at"] + timedelta(seconds=30)) for o in launch_day]
    landing.add_kafka_events(C.APAC_LAUNCH_DAY, "apac_orders", C.APAC_ORDERS_TOPIC, live_events)
    for order in overlap:
        landing.plant("kafka/apac_orders.json", "cutover_overlap", "APAC order sent twice", "order",
                      order["order_id"], "Exactly one row in silver", 5)

    # --- Customers and product snapshots ---
    sent_at = datetime(2026, 2, 3, 9, 0)
    extract = [{k: v for k, v in c.items() if k != "order_weight"} | {"updated_at": datetime(2026, 2, 1)}
               for c in customers]
    landing.add_csv("crm/customer_extract/2026-02-01/customers_full_20260201.csv", "crm", "customer_extract",
                    extract, sent_at)
    add_catalog(landing, catalog, "product_snapshots", date(2026, 2, 3), "v001", sent_at)

    changes, cases = generate_customer_changes(rng, customers)
    for day in sorted({c["published_at"].date() for c in changes}):
        day_changes = [c for c in changes if c["published_at"].date() == day]
        path = f"crm/customer_changes/{day.isoformat()}/customer_changes_{day:%Y%m%d}_001.json"
        landing.add_json_lines(path, "crm", "customer_changes", [to_json(c) for c in day_changes],
                               latest_published(day_changes))

    # Each case lands with the customer's last change
    for case_id, case_name, customer_id, outcome in cases:
        day = max(c["published_at"].date() for c in changes if c["customer_id"] == customer_id)
        landing.plant(f"crm/customer_changes/{day.isoformat()}/customer_changes_{day:%Y%m%d}_001.json",
                      case_id, case_name, "customer", customer_id, outcome, 6)

    path = order_file_path("us", denver_order["business_date"])
    landing.plant(path, "denver_order", "Order placed from Denver", "order", denver_order["order_id"],
                  "Joins to the Denver version of the customer", 6)

    feb_10_catalog = change_category(catalog_feb_10, *C.CATEGORY_CORRECTION)
    feb_10_catalog = change_category(feb_10_catalog, *C.SECOND_CATEGORY_CHANGE)
    path = add_catalog(landing, feb_10_catalog, "product_snapshots", date(2026, 2, 10), "v001",
                       datetime(2026, 2, 10, 9, 0))
    for case_id, case_name, product_id in [("product_added", "Product added", added_id),
                                           ("product_corrected", "Product repriced", corrected_id),
                                           ("product_removed", "Product removed", removed_id)]:
        landing.plant(path, case_id, case_name, "product", product_id,
                      "dim_products changes, past order lines keep their values", 6)

    # --- The payment provider's settlement extracts and their revisions ---
    sent_at = datetime(2026, 2, 16, 23, 0)
    settlements = generate_settlements(on_days(payments + apac_payments, C.HISTORY_START, date(2026, 2, 16)),
                                       date(2025, 11, 1), date(2026, 2, 16), sent_at)
    landing.add_csv("psp/settlements/2026-02-16/settlements_20260216_v001.csv", "psp", "settlements",
                    settlements, sent_at)

    sent_at = datetime(2026, 2, 17, 6, 0)
    revised = revise_settlements(rng, settlements, date(2026, 2, 12), sent_at)
    path = "psp/settlements/2026-02-17/settlements_20260217_v002.csv"
    landing.add_csv(path, "psp", "settlements", revised, sent_at)
    landing.plant(path, "settlement_revision", "Recent dates resent", "settlement_date", "2026-02-12 to 2026-02-16",
                  "Only the window's dates are replaced", 7)

    sent_at = datetime(2026, 2, 18, 9, 0)
    corrected = correct_settlements(rng, revised, 8, sent_at)
    path = "psp/settlements/2026-02-18/settlements_20260218_v003.csv"
    landing.add_csv(path, "psp", "settlements", corrected, sent_at)
    for row in corrected:
        landing.plant(path, "settlement_correction", "Corrected settlement", "settlement", row["settlement_id"],
                      "Only these settlements are replaced", 7)

    landing.write(folder)
