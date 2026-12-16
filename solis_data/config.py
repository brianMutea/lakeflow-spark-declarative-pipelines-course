"""Fixed settings for the Solis course dataset.

Everything that shapes the data lives here, so every learner who runs the
generator gets byte-identical files.
"""

from datetime import date

DATASET_VERSION = "0.1.0"
SEED = 10482

DEFAULT_CATALOG = "solis_dev"
SCHEMAS = ["landing", "bronze", "silver", "gold", "governance", "exports", "testkit", "sandbox"]
VOLUMES = [("landing", "prepared"), ("landing", "source_files"), ("exports", "sink_files")]

HISTORY_START = date(2025, 1, 1)
HISTORY_END = date(2025, 12, 31)
ORDERS_2025 = 10_000          # US and EU orders placed in 2025, late export included
FIRST_ORDER_ID = 1001
FIRST_ORDER_ID_2026 = 11001
DAILY_DAYS_2026 = [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3), date(2026, 1, 4)]

NUM_CUSTOMERS = 500
FIRST_CUSTOMER_ID = 100001
NUM_PRODUCTS = 150

# Running examples and planted cases
ORDER_10482 = 10482
CHICAGO_CUSTOMER_ID = 100417
RUNNING_SHOES_PRODUCT_ID = "P0042"
RUNNING_SHOES_PRICE = "129.99"
DUPLICATE_EXPORT_DAY = date(2025, 12, 18)     # US export written twice
DUPLICATE_EXPORT_ORDERS = 14
LATE_EXPORT_DAY = date(2025, 12, 31)          # EU export split, second file late
LATE_EXPORT_ORDERS = 5

# Every delivery the course will use, in order. Version 0.1.0 prepares d000 to d003_03.
RELEASE_ORDER = [
    "d000", "d001", "d002", "d003_01", "d003_02", "d003_03",
    "d004_01", "d004_02", "d004_03", "d004_04", "d005_01", "d005_02",
    "d006_01", "d006_02", "d007_01", "d007_02", "d008", "d009",
    "d010", "d011_01", "d011_02", "d012_01", "d012_02", "d013",
    "d014_01", "d014_02",
]
