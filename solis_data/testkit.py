from . import config as C

# How each metric in a manifest is measured on the learner's table
METRIC_QUERIES = {
    "physical_rows": "SELECT COUNT(*) FROM {table}",
    "distinct_event_ids": "SELECT COUNT(DISTINCT event_id) FROM {table}",
    "distinct_orders": "SELECT COUNT(DISTINCT order_id) FROM {table}",
    "booked_order_value": ("SELECT ROUND(SUM(order_amount), 2) FROM "
                           "(SELECT DISTINCT order_id, order_amount FROM {table} WHERE order_amount IS NOT NULL)"),
    "distinct_payment_event_ids": "SELECT COUNT(DISTINCT payment_event_id) FROM {table}",
    "captured_value": ("SELECT ROUND(SUM(amount), 2) FROM "
                       "(SELECT DISTINCT payment_event_id, amount FROM {table} WHERE payment_status = 'captured')"),
}


def compare_results(spark, manifest):
    """Measure the learner's tables, compare them with the manifest, then reveal the planted cases"""
    window = "the history" if manifest["window"] == "history" else manifest["window"]
    print(f"Results up to {window}")

    # Every source lands from the start, so some tables are only built in later chapters
    not_built = []
    for row in manifest["expected_results"]:
        table = f"{C.CATALOG}.{row['target_table']}"
        if not spark.catalog.tableExists(table):
            if row["target_table"] not in not_built:
                not_built.append(row["target_table"])
            continue
        actual = spark.sql(METRIC_QUERIES[row["metric_name"]].format(table=table)).first()[0]
        passed = actual is not None and abs(float(actual) - row["expected_value"]) < 0.005
        print(f"  {row['target_table']:<32}{row['metric_name']:<28}expected {row['expected_value']}, "
              f"found {actual}  {'PASS' if passed else 'FAIL'}")
    if not_built:
        print(f"  Not built yet: {', '.join(not_built)}")

    if manifest["planted_cases"]:
        print(f"Planted cases that landed with {window}")
        # One line per case, listing the records it covers
        cases = {}
        for case in manifest["planted_cases"]:
            cases.setdefault((case["case_name"], case["entity_type"]), []).append(case["entity_id"])
        for (name, entity_type), ids in cases.items():
            label = entity_type if len(ids) == 1 else f"{entity_type}s"
            print(f"  {name}: {len(ids)} {label} ({', '.join(ids)})")
