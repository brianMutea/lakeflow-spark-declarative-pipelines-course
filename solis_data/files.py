import csv
import io
import json
import os
from datetime import date, datetime, timedelta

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

# Everything that arrives in 2025 lands together with load_history()
HISTORY = "history"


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


def days(first, last):
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        f.write(content)


# ============================================
# LANDING WINDOWS
# ============================================
def landing_day(arrived_at):
    """The day a file lands with. Our pipeline runs at 2 a.m., so that's the cut-off:
    a file that arrives by 02:00 lands with the day before, a file after 02:00 with that day."""
    if arrived_at.time() <= C.PIPELINE_RUN:
        return arrived_at.date() - timedelta(days=1)
    return arrived_at.date()


def window_name(day):
    return HISTORY if day <= C.HISTORY_END else day.isoformat()


def all_windows():
    """The history, then every day from FIRST_DAY to LAST_DAY, in the order they land"""
    return [HISTORY] + [day.isoformat() for day in days(C.FIRST_DAY, C.LAST_DAY)]


# ============================================
# THE FILES SOLIS'S SYSTEMS SEND
# ============================================
class Landing:
    """Every file the source systems send during the course, and when each one arrives"""

    def __init__(self):
        self.files = []
        self.kafka_events = []
        self.planted_cases = []

    def add_file(self, path, system, entity, content, rows, records, arrived_at):
        self.files.append({"path": path, "system": system, "entity": entity, "content": content,
                           "rows": rows, "records": records, "arrived_at": arrived_at})

    def add_json_lines(self, path, system, entity, lines, arrived_at):
        """lines are already JSON text, so a test can plant a broken one"""
        records = []
        for line in lines:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                pass  # a malformed line, which no pipeline can read as a record
        self.add_file(path, system, entity, "\n".join(lines) + "\n", len(lines), records, arrived_at)

    def add_csv(self, path, system, entity, rows, arrived_at):
        content = io.StringIO()
        writer = csv.writer(content, lineterminator="\n")
        writer.writerow(list(rows[0]))
        for row in rows:
            writer.writerow([csv_value(v) for v in row.values()])
        self.add_file(path, system, entity, content.getvalue(), len(rows), rows, arrived_at)

    def add_kafka_events(self, day, name, topic, events):
        """Events a helper publishes to Kafka later. They aren't copied into landing.source_files."""
        self.kafka_events.append({"window": window_name(day), "path": f"kafka/{name}.json", "topic": topic,
                                  "content": "\n".join(to_json(e) for e in events) + "\n", "records": len(events),
                                  "events": [json.loads(to_json(e)) for e in events]})

    def plant(self, path, case_id, case_name, entity_type, entity_id, expected_outcome, chapter):
        """Record a planted case. path is the file that carries it, so the case lands with that file."""
        self.planted_cases.append({
            "path": path,
            "case_id": case_id,
            "case_name": case_name,
            "entity_type": entity_type,
            "entity_id": str(entity_id),
            "expected_outcome": expected_outcome,
            "chapter": chapter,
        })

    def write(self, folder):
        """Write every window's files and its manifest into folder/<window>/"""
        paths = [file["path"] for file in self.files]
        if len(paths) != len(set(paths)):
            raise ValueError("Two files share a path, so one would replace the other in landing.source_files.")

        windows = {}
        for file in self.files:
            windows.setdefault(window_name(landing_day(file["arrived_at"])), []).append(file)
        if set(windows) != set(all_windows()):
            raise ValueError(f"Every window needs files. Check: {sorted(set(windows) ^ set(all_windows()))}")

        landed = []
        published = []  # Kafka events, which also end up in bronze
        for window in all_windows():
            files = sorted(windows[window], key=lambda f: f["path"])
            for file in files:
                write_text(os.path.join(folder, window, file["path"]), file["content"])
            kafka_events = [e for e in self.kafka_events if e["window"] == window]
            for events in kafka_events:
                write_text(os.path.join(folder, window, events["path"]), events["content"])

            landed += files
            published += kafka_events
            paths = {f["path"] for f in files + kafka_events}
            write_manifest(folder, window, files, kafka_events, landed, published,
                           [c for c in self.planted_cases if c["path"] in paths])
            print(f"  prepared {window}: {len(files)} {'file' if len(files) == 1 else 'files'}")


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


def write_manifest(folder, window, files, kafka_events, landed, published, planted_cases):
    """A window's files, and what the tables should hold once everything up to this window has landed"""
    by_table = {}
    for file in landed:
        by_table.setdefault(TARGET_TABLES[file["entity"]], []).append(file)

    expected = []
    for table, table_files in by_table.items():
        # Bronze tables keep every file. A reference table holds only the latest one.
        if not table.startswith("bronze."):
            table_files = table_files[-1:]
        rows = sum(f["rows"] for f in table_files)
        records = [r for f in table_files for r in f["records"]]
        if table == "bronze.oms_order_events":
            rows += sum(e["records"] for e in published)
            records += [r for e in published for r in e["events"]]
        for metric, value in table_metrics(table, rows, records).items():
            expected.append({"target_table": table, "metric_name": metric, "expected_value": value})

    manifest = {
        "window": window,
        "dataset_version": C.DATASET_VERSION,
        "files": [{"path": f["path"], "system": f["system"], "entity": f["entity"], "records": f["rows"],
                   "arrived_at": f["arrived_at"]} for f in files],
        "kafka_events": [{"path": e["path"], "topic": e["topic"], "records": e["records"]} for e in kafka_events],
        "expected_results": expected,
        "planted_cases": planted_cases,
    }
    write_text(os.path.join(folder, window, "manifest.json"), json.dumps(manifest, indent=2, default=text))
