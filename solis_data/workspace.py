import json
import os
import shutil
from datetime import datetime, timezone

from . import config as C
from .checksums import compare_with_reference
from .deliveries import write_deliveries
from .testkit import compare_results

VOLUME_ROOT = f"/Volumes/{C.CATALOG}"
PREPARED = f"{VOLUME_ROOT}/landing/prepared"
SOURCE_FILES = f"{VOLUME_ROOT}/landing/source_files"
ORDER_FILES = f"{VOLUME_ROOT}/sandbox/order_files"

# The course keeps its own records next to the prepared deliveries
DATASET_INFO = f"{PREPARED}/_course/dataset.json"
RELEASE_LOG = f"{PREPARED}/_course/release_log.json"


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(value, f, indent=2)


def read_manifest(release_id):
    return read_json(f"{PREPARED}/{release_id}/manifest.json")


def released_ids():
    return [entry["release_id"] for entry in read_json(RELEASE_LOG, [])]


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
        # Rebuilding only replaces the prepared files. Released files and the release log stay.
        for release_id in C.RELEASE_ORDER:
            shutil.rmtree(f"{PREPARED}/{release_id}", ignore_errors=True)
        write_deliveries(PREPARED)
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
# DELIVERIES
# ============================================
def release(release_id):
    """Copy one delivery's files into landing.source_files, in course order"""
    if release_id not in C.RELEASE_ORDER:
        raise ValueError(f"{release_id} isn't a course delivery.")

    log = read_json(RELEASE_LOG, [])
    if release_id in released_ids():
        print(f"{release_id} was already released. Nothing to do.")
        return

    next_id = C.RELEASE_ORDER[len(log)]
    if release_id != next_id:
        raise ValueError(f"Deliveries go out in order. The next one is {next_id}.")

    manifest = read_manifest(release_id)
    for file in manifest["files"]:
        target = f"{SOURCE_FILES}/{file['path']}"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(f"{PREPARED}/{release_id}/{file['path']}", target)

    # Record the release only once every file is in place
    log.append({"release_id": release_id, "released_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    write_json(RELEASE_LOG, log)

    count = len(manifest["files"])
    print(f"Released {release_id}: {count} {'file' if count == 1 else 'files'} delivered to landing.source_files")


def released():
    """List the deliveries released so far"""
    log = read_json(RELEASE_LOG, [])
    if not log:
        print("No deliveries released yet.")
        return

    print("Released deliveries:")
    for entry in log:
        print(f"  {entry['release_id']}  released {entry['released_at']}")


def show_release(release_id):
    """List the files a delivery brings and where they land"""
    manifest = read_manifest(release_id)
    if manifest is None:
        raise ValueError(f"{release_id} isn't prepared. Run setup_solis_data() first.")

    status = "released" if release_id in released_ids() else "not released yet"
    dates = manifest["first_business_date"]
    if manifest["last_business_date"] != dates:
        dates += f" to {manifest['last_business_date']}"

    print(f"{release_id} ({status}), business dates {dates}")
    for file in manifest["files"][:10]:
        print(f"  {file['system']:<4} {file['entity']:<18} landing/source_files/{file['path']}")
    if len(manifest["files"]) > 10:
        print(f"  ... and {len(manifest['files']) - 10} more files")
    for events in manifest["kafka_events"]:
        print(f"  kafka {events['records']} events for {events['topic']}")


def check_results(release_id):
    """Compare the learner's tables with the expected results for a released delivery"""
    if release_id not in released_ids():
        raise ValueError(f"{release_id} hasn't been released yet.")

    compare_results(get_spark(), read_manifest(release_id))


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

    # landing.source_files should hold exactly the files of the released deliveries
    expected = set()
    for release_id in released_ids():
        manifest = read_manifest(release_id) or {"files": []}
        expected |= {file["path"] for file in manifest["files"]}
    delivered = set()
    for root, _, files in os.walk(SOURCE_FILES):
        for name in files:
            delivered.add(os.path.relpath(os.path.join(root, name), SOURCE_FILES))
    results.append(("Delivered files", delivered == expected,
                    "landing.source_files doesn't match the released deliveries. Run reset_lab('setup')."))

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
    write_json(RELEASE_LOG, [])
    print("Cleared landing.source_files and the release history. Release d000 to start again.")
