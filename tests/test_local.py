"""Local checks for the generator and helpers. Run from the repository root:

    python tests/test_local.py
"""

import json
import os
import sys
import tempfile
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from solis_data import config as C  # noqa: E402
from solis_data.generator import write_releases  # noqa: E402


def read_lines(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read().splitlines()


def main():
    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        info_a, manifests = write_releases(first, log=lambda _: None)
        info_b, _ = write_releases(second, log=lambda _: None)
        assert info_a["dataset_checksum"] == info_b["dataset_checksum"], "two runs differ"
        print(f"deterministic: dataset checksum {info_a['dataset_checksum'][:16]}")

        d001 = os.path.join(first, "d001", "oms", "order_events")
        records = []
        for folder, _, files in os.walk(d001):
            for name in sorted(files):
                records += [json.loads(line) for line in read_lines(os.path.join(folder, name))]
        d002_late = os.path.join(first, "d002", "oms", "order_events", "eu", "2025-12-31",
                                 "orders_eu_20251231_002.json")
        late = [json.loads(line) for line in read_lines(d002_late)]

        orders_2025 = {r["order_id"] for r in records} | {r["order_id"] for r in late}
        assert len(orders_2025) == C.ORDERS_2025, len(orders_2025)
        assert min(orders_2025) == 1001 and max(orders_2025) == 11000
        print(f"2025 orders: {len(orders_2025)}, ids 1001 to 11000")

        o = next(r for r in records if r["order_id"] == C.ORDER_10482)
        assert o["customer_id"] == C.CHICAGO_CUSTOMER_ID and o["region"] == "us"
        assert o["order_amount"] == 129.99 and len(o["lines"]) == 1
        print(f"order 10482: {o['business_date']}, customer {o['customer_id']}, ${o['order_amount']}")

        dup = os.path.join(d001, "us", "2025-12-18")
        a, b = (read_lines(os.path.join(dup, f"orders_us_20251218_00{n}.json")) for n in (1, 2))
        assert a == b and len(a) == C.DUPLICATE_EXPORT_ORDERS
        print(f"duplicate export: {len(a)} orders repeated in _002")

        assert len(late) == C.LATE_EXPORT_ORDERS
        assert all(r["business_date"] == "2025-12-31" and r["placed_at"] > "2025-12-31T23:" for r in late)
        assert not ({r["order_id"] for r in late} & {r["order_id"] for r in records})
        print(f"late export: {len(late)} orders, placed late on Dec 31, not in d001")

        ids = Counter(r["event_id"] for r in records)
        assert sum(1 for c in ids.values() if c > 1) == C.DUPLICATE_EXPORT_ORDERS

        for line in read_lines(os.path.join(first, "d003_03", "oms", "order_events", "eu", "2026-01-04",
                                            "orders_eu_20260104_001.json")):
            try:
                json.loads(line)
            except json.JSONDecodeError:
                print("malformed line: present in d003_03")
                break
        else:
            raise AssertionError("no malformed line")

        # Helpers, with a local folder standing in for /Volumes/<catalog>
        os.environ["SOLIS_VOLUME_ROOT"] = os.path.join(second, "volume_root")
        import solis_data as sd
        from solis_data import workspace
        sd.setup_course()
        checked, problems, _ = workspace._check_files()
        assert checked and not problems, problems
        sd.release("d000")
        sd.release("d000")
        assert len(workspace._log()) == 1, "a second release added a duplicate record"
        try:
            sd.release("d002")
        except ValueError as error:
            print(f"out of order refused: {error}")
        sd.released()
        sd.show_release("d000")
        sd.verify_setup()
        assert all(ok is not False for _, ok, _ in workspace._verify_results())

        # Running the setup again keeps what the learner has already released
        sd.setup_course()
        sd.setup_course(force=True)
        assert [e["release_id"] for e in workspace._log()] == ["d000"]
        assert all(ok is not False for _, ok, _ in workspace._verify_results())

        # A release interrupted before it's logged can simply be run again
        sd.release("d001")
        log = workspace._log()
        workspace._write_json(workspace._log_path(), log[:-1])
        sd.release("d001")
        assert [e["release_id"] for e in workspace._log()] == ["d000", "d001"]
        assert all(ok is not False for _, ok, _ in workspace._verify_results())

        sd.reset_lab("setup")
        print("\nAll local checks passed.")


if __name__ == "__main__":
    main()
