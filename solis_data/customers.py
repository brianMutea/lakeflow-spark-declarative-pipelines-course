import uuid
from datetime import datetime, timedelta

from . import config as C

# ============================================
# NAMES AND PLACES
# ============================================
FIRST_NAMES = [
    "James", "Maria", "Daniel", "Sofia", "Michael", "Emma", "David", "Olivia", "Lucas", "Mia",
    "Thomas", "Anna", "Robert", "Laura", "Matteo", "Julia", "Kevin", "Chloe", "Ryan", "Elena",
    "Samuel", "Grace", "Jonas", "Lena", "Victor", "Hannah", "Marco", "Claire", "Aaron", "Nora",
]

LAST_NAMES = [
    "Smith", "Johnson", "Brown", "Garcia", "Miller", "Davis", "Wilson", "Moore", "Taylor", "Clark",
    "Lewis", "Walker", "Young", "Allen", "King", "Wright", "Scott", "Green", "Baker", "Adams",
    "Muller", "Schmidt", "Rossi", "Bianchi", "Dubois", "Martin", "Lopez", "Novak", "Jansen", "Silva",
]

US_CITIES = [
    ("Chicago", "IL"), ("New York", "NY"), ("Austin", "TX"), ("Seattle", "WA"), ("Denver", "CO"),
    ("Atlanta", "GA"), ("Boston", "MA"), ("Phoenix", "AZ"), ("Portland", "OR"), ("Miami", "FL"),
]

EU_CITIES = [
    ("Berlin", "DE"), ("Paris", "FR"), ("Madrid", "ES"), ("Amsterdam", "NL"), ("Milan", "IT"),
    ("Dublin", "IE"), ("Vienna", "AT"), ("Lisbon", "PT"), ("Stockholm", "SE"), ("Warsaw", "PL"),
]

APAC_CITIES = [
    ("Singapore", "SG"), ("Sydney", "AU"), ("Melbourne", "AU"), ("Tokyo", "JP"), ("Auckland", "NZ"),
]

# How often each kind of customer buys, and how common each kind is
BUYER_TYPES = {
    "never": {"share": 8, "order_weight": 0.0},
    "one_time": {"share": 30, "order_weight": 0.3},
    "occasional": {"share": 35, "order_weight": 1.0},
    "regular": {"share": 22, "order_weight": 3.0},
    "frequent": {"share": 5, "order_weight": 8.0},
}

FIRST_REGISTRATION = datetime(2023, 1, 1)
LAST_REGISTRATION = datetime(2025, 11, 30)


# ============================================
# CUSTOMERS
# ============================================
def new_customer(rng, customer_id, region):
    first_name = rng.choice(FIRST_NAMES)
    last_name = rng.choice(LAST_NAMES)

    if region == "us":
        city, state = rng.choice(US_CITIES)
        country = "US"
    else:
        city, country = rng.choice(EU_CITIES if region == "eu" else APAC_CITIES)
        state = ""

    buyer_types = list(BUYER_TYPES)
    buyer_type = rng.choices(buyer_types, weights=[BUYER_TYPES[t]["share"] for t in buyer_types])[0]
    registration_window = int((LAST_REGISTRATION - FIRST_REGISTRATION).total_seconds())

    return {
        "customer_id": customer_id,
        "first_name": first_name,
        "last_name": last_name,
        "email": f"{first_name}.{last_name}.{customer_id}@example.com".lower(),
        "city": city,
        "state": state,
        "country": country,
        "region": region,
        "registered_at": FIRST_REGISTRATION + timedelta(seconds=rng.randint(0, registration_window)),
        "order_weight": BUYER_TYPES[buyer_type]["order_weight"],
    }


def generate_customers(rng):
    """US and EU customers first, then the APAC customers who buy through the partner marketplace"""
    customers = []

    # About 60% of US and EU customers are in the US
    for i in range(C.NUM_CUSTOMERS):
        region = "us" if rng.random() < 0.6 else "eu"
        customers.append(new_customer(rng, C.FIRST_CUSTOMER_ID + i, region))

    for i in range(C.NUM_APAC_CUSTOMERS):
        customers.append(new_customer(rng, C.FIRST_CUSTOMER_ID + C.NUM_CUSTOMERS + i, "apac"))

    # The Chicago customer from order 10482
    chicago = customers[C.CHICAGO_CUSTOMER_ID - C.FIRST_CUSTOMER_ID]
    chicago.update({
        "city": "Chicago",
        "state": "IL",
        "country": "US",
        "region": "us",
        "registered_at": datetime(2024, 3, 14, 18, 22, 5),
        "order_weight": 1.0,
    })

    return customers


# ============================================
# CUSTOMER CHANGES
# ============================================
def change_event(rng, customer, operation, changed_at, sequence, sent_at):
    """A change from the customer system, carrying the customer's full record after the change"""
    record = {k: v for k, v in customer.items() if k != "order_weight"}
    record["registered_at"] = customer["registered_at"].strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "change_event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
        "operation": operation,
        **record,
        "changed_at": changed_at,
        "change_sequence": sequence,
        "published_at": sent_at,
    }


def generate_customer_changes(rng, customers):
    """The customer system's changes from February 10 to 16, 2026"""
    us_customers = [c for c in customers if c["region"] == "us" and c["customer_id"] != C.CHICAGO_CUSTOMER_ID]
    late, tie, deleted, email_only = rng.sample(us_customers, 4)
    changes = []
    cases = []

    def at(day, hour, minute=0):
        return datetime(2026, 2, day, hour, minute)

    # The Chicago customer moves to Denver
    chicago = dict(customers[C.CHICAGO_CUSTOMER_ID - C.FIRST_CUSTOMER_ID], city="Denver", state="CO")
    changes.append(change_event(rng, chicago, "upsert", C.MOVE_TO_DENVER_AT, 1, at(12, 10, 20)))
    cases.append(("move_to_denver", "Customer moves to Denver", chicago["customer_id"],
                  "The Chicago row closes and a Denver row opens"))

    # A newer change arrives first, then an older one arrives late
    changes.append(change_event(rng, dict(late, city="Boston", state="MA"), "upsert", at(13, 9), 1, at(13, 9, 5)))
    changes.append(change_event(rng, dict(late, city="Austin", state="TX"), "upsert", at(11, 16), 1, at(15, 8, 30)))
    cases.append(("late_change", "Older change arrives late", late["customer_id"],
                  "The late change is ignored and Boston stays current"))

    # Two changes with the same timestamp, ordered by change_sequence
    changes.append(change_event(rng, dict(tie, city="Seattle", state="WA"), "upsert", at(14, 12), 1, at(14, 12, 2)))
    changes.append(change_event(rng, dict(tie, city="Portland", state="OR"), "upsert", at(14, 12), 2, at(14, 12, 2)))
    cases.append(("same_timestamp", "Two changes with the same timestamp", tie["customer_id"],
                  "change_sequence 2 wins, so Portland is current"))

    # A customer closes their account
    changes.append(change_event(rng, deleted, "delete", at(15, 11), 1, at(15, 11, 4)))
    cases.append(("deleted_customer", "Customer deleted", deleted["customer_id"],
                  "The customer's current row is closed"))

    # Only the email changes, which history doesn't track
    new_email = f"{email_only['first_name']}.{email_only['last_name']}@example.com".lower()
    changes.append(change_event(rng, dict(email_only, email=new_email), "upsert", at(16, 14), 1, at(16, 14, 3)))
    cases.append(("email_only_change", "Only the email changes", email_only["customer_id"],
                  "The email updates without a new history row"))

    return changes, cases
