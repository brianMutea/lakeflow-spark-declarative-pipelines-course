"""Fixed settings for the Solis course data."""

from datetime import date, datetime

DATASET_VERSION = "1.0.0"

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
NUM_APAC_CUSTOMERS = 40
FIRST_CUSTOMER_ID = 100001

# US and EU orders: a year of history, then the days the course covers in 2026
ORDERS_2025 = 10000
ORDERS_PER_DAY_2026 = 30
FIRST_ORDER_ID = 1001
HISTORY_START = date(2025, 1, 1)
HISTORY_END = date(2025, 12, 31)
COURSE_END = date(2026, 2, 19)

# APAC orders from the partner marketplace, numbered in their own block
APAC_ORDERS_PER_DAY = 8
FIRST_APAC_ORDER_ID = 700001
APAC_PILOT_START = date(2025, 11, 1)
APAC_LAUNCH_DAY = date(2026, 2, 2)

# ============================================
# RUNNING EXAMPLES
# ============================================
DOUBLE_CHARGE_ORDER_ID = 10482
CHICAGO_CUSTOMER_ID = 100417
RUNNING_SHOES_PRODUCT_ID = "P0001"

DUPLICATE_EXPORT_DAY = date(2025, 12, 18)
LATE_EXPORT_DAY = date(2025, 12, 31)
LATE_EXPORT_ORDERS = 3
LATE_EXPORT_SENT_AT = datetime(2026, 1, 1, 3, 41, 12)

MOVE_TO_DENVER_AT = datetime(2026, 2, 12, 10, 15, 0)

# Catalog corrections: (product_id, new category)
CATEGORY_CORRECTION = ("P0006", "Outdoor")
SECOND_CATEGORY_CHANGE = ("P0010", "Accessories")

# ============================================
# KAFKA ON CONFLUENT CLOUD
# ============================================
KAFKA_SECRET_SCOPE = "solis_kafka"
CHECKOUT_TOPIC = "solis.dev.checkout.events.v1"
APAC_ORDERS_TOPIC = "solis.dev.apac.orders.v1"
FRAUD_TOPIC = "solis.dev.fraud.order-events.v1"
RETENTION_TOPIC = "solis.dev.orders.retention-test.v1"

# ============================================
# DELIVERIES
# ============================================
# The order learners release them in
RELEASE_ORDER = [
    "d000", "d001", "d002", "d003_01", "d003_02", "d003_03",
    "d004_01", "d004_02", "d004_03", "d005_01", "d005_02",
    "d006_01", "d006_02", "d007_01", "d007_02", "d008", "d009",
    "d010", "d011_01", "d011_02", "d012_01", "d012_02", "d013",
    "d014_01", "d014_02",
]
