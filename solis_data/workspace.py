import json
import os
import shutil
from datetime import date, datetime, timedelta, timezone

from . import config as C
from .checksums import compare_with_reference
from .files import HISTORY, all_windows
from .landing import write_landing_files
from .testkit import compare_results

VOLUME_ROOT = f"/Volumes/{C.CATALOG}"
PREPARED = f"{VOLUME_ROOT}/landing/prepared"
SOURCE_FILES = f"{VOLUME_ROOT}/landing/source_files"
ORDER_FILES = f"{VOLUME_ROOT}/sandbox/order_files"

# The course keeps its own records next to the prepared files
DATASET_INFO = f"{PREPARED}/_course/dataset.json"
LANDING_LOG = f"{PREPARED}/_course/landing_log.json"


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(value, f, indent=2)


def read_manifest(window):
    return read_json(f"{PREPARED}/{window}/manifest.json")


def landed_windows():
    return [entry["window"] for entry in read_json(LANDING_LOG, [])]


def window_for(day):
    """The window a day belongs to. Every 2025 day is part of the history."""
    return HISTORY if date.fromisoformat(day) <= C.HISTORY_END else day


def get_spark():
    from pyspark.sql import SparkSession  # available in every Databricks notebook
    return SparkSession.getActiveSession()


# ============================================
# SETUP
# ============================================
def setup_solis_data(force=False):
    """Create the catalog, schemas and volumes, then generate and check Solis's files"""
    spark = get_spark()
    print(f"Setting up Solis's data, dataset version {C.DATASET_VERSION}")

    print("1. Creating the catalog, schemas and volumes")
    spark.sql(f"CREATE CATALOG IF NOT EXISTS {C.CATALOG}")
    for schema in C.SCHEMAS:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {C.CATALOG}.{schema}")
    for schema, volume in C.VOLUMES:
        spark.sql(f"CREATE VOLUME IF NOT EXISTS {C.CATALOG}.{schema}.{volume}")
    print(f"  created catalog {C.CATALOG}, {len(C.SCHEMAS)} schemas and {len(C.VOLUMES)} volumes")

    print("2. Generating Solis's data into landing.prepared")
    info = read_json(DATASET_INFO, {})
    if info.get("dataset_version") == C.DATASET_VERSION and not force:
        print("  already prepared, skipping (run setup_solis_data(force=True) to rebuild)")
    else:
        # Rebuilding only replaces the prepared files. Landed files and the landing log stay.
        for entry in os.listdir(PREPARED):
            if entry != "_course":
                shutil.rmtree(f"{PREPARED}/{entry}")
        write_landing_files(PREPARED)
        write_json(DATASET_INFO, {"dataset_version": C.DATASET_VERSION})

    print("3. Checking every prepared file against the reference checksums")
    checked, problems = compare_with_reference(PREPARED)
    if problems:
        print(f"  {len(problems)} of {checked} files don't match:")
        for problem in problems[:20]:
            print(f"    {problem}")
        print("  Run setup_solis_data(force=True) to rebuild them.")
    else:
        print(f"  all {checked} files match the reference checksums")

    print("Setup finished." if not problems else "Setup finished with problems.")


# ============================================
# LANDING
# ============================================
def land_window(window):
    """Copy one window's files into landing.source_files"""
    manifest = read_manifest(window)
    for file in manifest["files"]:
        target = f"{SOURCE_FILES}/{file['path']}"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(f"{PREPARED}/{window}/{file['path']}", target)

    # Record the window only once every file is in place
    log = read_json(LANDING_LOG, [])
    log.append({"window": window, "landed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    write_json(LANDING_LOG, log)
    return len(manifest["files"])


def load_history():
    """Land every file that arrived in 2025, once"""
    if read_manifest(HISTORY) is None:
        raise ValueError("Solis's data isn't prepared. Run setup_solis_data() first.")
    if HISTORY in landed_windows():
        print("The history has already landed. Nothing to do.")
        return

    count = land_window(HISTORY)
    print(f"Loaded the history: {count} files in landing.source_files")


def land_day(start_date, end_date=None):
    """Land the files that arrived for one day, or for every day from start_date to end_date.

    Our pipeline runs at 2 a.m. UTC, and that's the cut-off. land_day("2026-01-01") lands every file
    that arrived after 02:00 on January 1 and up to 02:00 on January 2. Days land in order.
    """
    first = date.fromisoformat(start_date)
    last = date.fromisoformat(end_date or start_date)
    if last < first:
        raise ValueError("end_date comes before start_date.")
    if first < C.FIRST_DAY or last > C.LAST_DAY:
        raise ValueError(f"The course lands days from {C.FIRST_DAY} to {C.LAST_DAY}.")
    if HISTORY not in landed_windows():
        raise ValueError("Run load_history() first.")

    for n in range((last - first).days + 1):
        day = (first + timedelta(days=n)).isoformat()
        landed = landed_windows()
        if day in landed:
            print(f"{day} has already landed. Nothing to do.")
            continue

        next_day = all_windows()[len(landed)]
        if day != next_day:
            raise ValueError(f"Days land in order. The next one is {next_day}.")

        count = land_window(day)
        print(f"Landed {day}: {count} {'file' if count == 1 else 'files'} in landing.source_files")


def landed():
    """List what has landed so far"""
    log = read_json(LANDING_LOG, [])
    if not log:
        print("Nothing has landed yet. Run load_history() first.")
        return

    print("Landed so far:")
    for entry in log:
        print(f"  {entry['window']:<12} landed {entry['landed_at']}")


def show_day(day):
    """List the files that arrive for a day and where they land. Any 2025 day shows the history."""
    window = window_for(day)
    manifest = read_manifest(window)
    if manifest is None:
        raise ValueError(f"{day} isn't prepared. Run setup_solis_data() first.")

    status = "landed" if window in landed_windows() else "not landed yet"
    print(f"{'The history' if window == HISTORY else window} ({status}), {len(manifest['files'])} files")
    for file in manifest["files"][:10]:
        print(f"  {file['system']:<4} {file['entity']:<18} landing/source_files/{file['path']}")
    if len(manifest["files"]) > 10:
        print(f"  ... and {len(manifest['files']) - 10} more files")
    for events in manifest["kafka_events"]:
        print(f"  kafka {events['records']} events for {events['topic']}")


def check_results(day):
    """Compare the learner's tables with what they should hold once everything up to day has landed"""
    window = window_for(day)
    if window not in landed_windows():
        raise ValueError(f"{day} hasn't landed yet.")

    compare_results(get_spark(), read_manifest(window))


# ============================================
# LAB 2.4: INGESTION SANDBOX
# ============================================
def prepare_ingestion_sandbox():
    """Copy the June 14 US export into an empty sandbox volume"""
    spark = get_spark()
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {C.CATALOG}.sandbox.order_files")
    if os.listdir(ORDER_FILES) or spark.catalog.tableExists(f"{C.CATALOG}.sandbox.order_events"):
        raise ValueError("The sandbox already contains files or an order_events table. Check your Lab 2.4 progress.")

    name = "orders_us_20250614_001.json"
    shutil.copyfile(f"{SOURCE_FILES}/oms/order_events/us/2025-06-14/{name}", f"{ORDER_FILES}/{name}")
    print(f"Copied {ORDER_FILES}/{name}")


def read_june_14_export():
    path = f"{ORDER_FILES}/orders_us_20250614_001.json"
    if not os.path.isfile(path):
        raise ValueError("Run prepare_ingestion_sandbox() first.")
    with open(path) as f:
        orders = [json.loads(line) for line in f]

    matches = [order for order in orders if order["order_id"] == 5471]
    if len(matches) != 1 or len(matches[0]["lines"]) != 1:
        raise ValueError("Expected one order line for order 5471 in the June 14 export.")

    return orders, matches[0]


def replace_june_14_export():
    """Correct the quantity and amounts for order 5471 in the sandbox copy"""
    orders, order = read_june_14_export()
    item = order["lines"][0]
    if item["product_id"] != "P0056" or item["quantity"] != 2:
        raise ValueError("Expected two units of P0056 before correcting order 5471.")

    item["quantity"] = 1
    item["line_amount"] = item["unit_price"]
    order["order_amount"] = item["line_amount"]

    path = f"{ORDER_FILES}/orders_us_20250614_001.json"
    with open(path, "w") as f:
        for record in orders:
            f.write(json.dumps(record) + "\n")
    print(f"Corrected order 5471 in {path}")


def add_june_15_export():
    """Copy the June 15 US export into the sandbox after the correction"""
    _, order = read_june_14_export()
    item = order["lines"][0]
    if item["quantity"] != 1 or item["line_amount"] != 9.99 or order["order_amount"] != 9.99:
        raise ValueError("Correct order 5471 in the June 14 export first.")

    name = "orders_us_20250615_001.json"
    if os.path.exists(f"{ORDER_FILES}/{name}"):
        raise ValueError("The June 15 export is already in the sandbox.")
    shutil.copyfile(f"{SOURCE_FILES}/oms/order_events/us/2025-06-15/{name}", f"{ORDER_FILES}/{name}")
    print(f"Copied {ORDER_FILES}/{name}")


# ============================================
# CHECKS AND RESETS
# ============================================
def verify_setup():
    """Check that Solis's catalog, schemas, volumes and files are ready"""
    spark = get_spark()
    results = []

    try:
        schemas = {row[0] for row in spark.sql(f"SHOW SCHEMAS IN {C.CATALOG}").collect()}
    except Exception:
        schemas = set()  # the catalog doesn't exist yet
    missing = [s for s in C.SCHEMAS if s not in schemas]
    results.append(("Catalog and schemas", not missing, f"missing {', '.join(missing)}. Run setup_solis_data()."))

    missing = [f"{s}.{v}" for s, v in C.VOLUMES if not os.path.isdir(f"{VOLUME_ROOT}/{s}/{v}")]
    results.append(("Storage volumes", not missing, f"missing {', '.join(missing)}. Run setup_solis_data()."))

    _, problems = compare_with_reference(PREPARED)
    results.append(("Prepared files", not problems,
                    f"{len(problems)} files don't match the reference. Run setup_solis_data(force=True)."))

    # landing.source_files should hold exactly the files that have landed
    expected = set()
    for window in landed_windows():
        manifest = read_manifest(window) or {"files": []}
        expected |= {file["path"] for file in manifest["files"]}
    landed_files = set()
    for root, _, files in os.walk(SOURCE_FILES):
        for name in files:
            landed_files.add(os.path.relpath(os.path.join(root, name), SOURCE_FILES))
    results.append(("Landed files", landed_files == expected,
                    "landing.source_files doesn't match what has landed. Run reset_lab('setup')."))

    print("Setup check")
    for name, passed, hint in results:
        line = f"  {name:<22}{'PASS' if passed else 'FAIL'}"
        if not passed:
            line += f"  {hint}"
        print(line)
    print("Ready." if all(passed for _, passed, _ in results) else "Fix the failed checks, then run verify_setup() again.")


def reset_lab(name):
    """Restore a lab's starting point. Each chapter adds its own reset."""
    if name != "setup":
        raise ValueError(f"There's no reset for {name} yet.")

    # Empty the volume, but keep the volume itself
    for entry in os.listdir(SOURCE_FILES):
        path = f"{SOURCE_FILES}/{entry}"
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    write_json(LANDING_LOG, [])
    print("Cleared landing.source_files and the landing log. Run load_history() to start again.")
