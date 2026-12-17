import csv
import json
import os
from datetime import date, datetime

from . import config as C

# The table each kind of file is loaded into, used for the manifest's expected results
TARGET_TABLES = {
    "order_events": "bronze.oms_order_events",
    "order_controls": "bronze.oms_order_controls",
    "payment_events": "bronze.psp_payment_events",
    "settlements": "bronze.psp_settlements",
    "shipment_events": "bronze.wms_shipment_events",
    "customer_extract": "bronze.crm_customer_extract",
    "customer_changes": "bronze.crm_customer_changes",
    "product_reference": "silver.ref_products",
    "product_snapshots": "bronze.pim_product_snapshots",
}


def text(value):
    """Dates and times are written as ISO text, times in UTC"""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"Can't write {value!r}")


def csv_value(value):
    """Amounts keep two decimals in CSV files, as the source systems write them"""
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, (date, datetime)):
        return text(value)
    return value


def to_json(record):
    return json.dumps(record, default=text)


# ============================================
# DELIVERIES AND THEIR FILES
# ============================================
def new_delivery(release_id, first_business_date, last_business_date):
    return {
        "release_id": release_id,
        "first_business_date": first_business_date.isoformat(),
        "last_business_date": last_business_date.isoformat(),
        "files": [],
        "kafka_events": [],
        "rows": {},           # rows written per target table, readable or not
        "records": {},        # the records a pipeline can read, per target table
        "planted_cases": [],
    }


def write_file(folder, delivery, path, content):
    full_path = os.path.join(folder, delivery["release_id"], path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", newline="\n") as f:
        f.write(content)


def add_file(delivery, path, system, entity, rows, records):
    table = TARGET_TABLES[entity]
    delivery["files"].append({"path": path, "system": system, "entity": entity, "records": rows})
    delivery["rows"][table] = delivery["rows"].get(table, 0) + rows
    delivery["records"].setdefault(table, []).extend(records)


def write_json_lines(folder, delivery, path, system, entity, lines):
    """Write a JSON Lines file. lines are already JSON text, so a test can plant a broken one."""
    write_file(folder, delivery, path, "\n".join(lines) + "\n")

    records = []
    for line in lines:
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # a malformed line, which no pipeline can read as a record
    add_file(delivery, path, system, entity, len(lines), records)


def write_csv(folder, delivery, path, system, entity, rows):
    columns = list(rows[0])
    full_path = os.path.join(folder, delivery["release_id"], path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([csv_value(v) for v in row.values()])
    add_file(delivery, path, system, entity, len(rows), rows)


def write_kafka_events(folder, delivery, name, topic, events):
    """Events a helper publishes to Kafka later. They aren't copied into landing.source_files."""
    path = f"kafka/{name}.json"
    write_file(folder, delivery, path, "\n".join(to_json(e) for e in events) + "\n")
    delivery["kafka_events"].append({"path": path, "topic": topic, "records": len(events)})


def planted_case(delivery, case_id, case_name, entity_type, entity_id, expected_outcome, chapter):
    delivery["planted_cases"].append({
        "release_id": delivery["release_id"],
        "case_id": case_id,
        "case_name": case_name,
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "expected_outcome": expected_outcome,
        "chapter": chapter,
    })


# ============================================
# MANIFEST
# ============================================
def table_metrics(table, rows, records):
    """The answer key a lab compares a table with"""
    metrics = {"physical_rows": rows}

    if table == "bronze.oms_order_events":
        amounts = {r["order_id"]: r["order_amount"] for r in records}
        metrics["distinct_event_ids"] = len({r["event_id"] for r in records})
        metrics["distinct_orders"] = len(amounts)
        metrics["booked_order_value"] = round(sum(a for a in amounts.values() if isinstance(a, (int, float))), 2)

    if table == "bronze.psp_payment_events":
        captured = {r["payment_event_id"]: r["amount"] for r in records if r["payment_status"] == "captured"}
        metrics["distinct_payment_event_ids"] = len({r["payment_event_id"] for r in records})
        metrics["captured_value"] = round(sum(captured.values()), 2)

    return metrics


def write_manifest(folder, delivery, released_before):
    expected = []

    for table in delivery["rows"]:
        scopes = {"release": [delivery]}
        # Bronze tables only ever add rows, so they're also checked against everything released so far
        if table.startswith("bronze."):
            scopes["cumulative"] = released_before + [delivery]

        for scope, deliveries in scopes.items():
            rows = sum(d["rows"].get(table, 0) for d in deliveries)
            records = [r for d in deliveries for r in d["records"].get(table, [])]
            for metric, value in table_metrics(table, rows, records).items():
                expected.append({
                    "release_id": delivery["release_id"],
                    "scenario_id": f"{delivery['release_id']}_{table.split('.')[1]}",
                    "target_table": table,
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
        "kafka_events": delivery["kafka_events"],
        "expected_results": expected,
        "planted_cases": delivery["planted_cases"],
    }
    write_file(folder, delivery, "manifest.json", json.dumps(manifest, indent=2, default=text))
