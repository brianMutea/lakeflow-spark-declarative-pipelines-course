"""Fixed settings for the Solis course data."""

from datetime import date, datetime

DATASET_VERSION = "0.2.0"

CATALOG = "solis_dev"

SCHEMAS = ["landing", "bronze", "silver", "gold", "governance", "exports", "testkit", "sandbox"]

VOLUMES = [
    ("landing", "prepared"),
    ("landing", "source_files"),
    ("exports", "sink_files"),
]

SEED = 10482

# ============================================
# BUSINESS HISTORY
# ============================================
NUM_CUSTOMERS = 500
FIRST_CUSTOMER_ID = 100001

ORDERS_2025 = 10000
FIRST_ORDER_ID = 1001
HISTORY_START = date(2025, 1, 1)
HISTORY_END = date(2025, 12, 31)

# Days of 2026 that the first deliveries cover
NEW_YEAR_DAYS = [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3), date(2026, 1, 4)]
NEW_YEAR_ORDERS = 120

# ============================================
# RUNNING EXAMPLES
# ============================================
DOUBLE_CHARGE_ORDER_ID = 10482
CHICAGO_CUSTOMER_ID = 100417
RUNNING_SHOES_PRODUCT_ID = "P0001"

DUPLICATE_EXPORT_DAY = date(2025, 12, 18)
LATE_EXPORT_DAY = date(2025, 12, 31)
LATE_EXPORT_ORDERS = 5
LATE_EXPORT_SENT_AT = datetime(2026, 1, 1, 3, 41, 12)

# ============================================
# DELIVERIES
# ============================================
# The order learners release them in. Later chapters add to this list.
RELEASE_ORDER = ["d000", "d001", "d002", "d003_01", "d003_02", "d003_03"]
