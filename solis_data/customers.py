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
def generate_customers(rng):
    customers = []
    registration_window = int((LAST_REGISTRATION - FIRST_REGISTRATION).total_seconds())
    buyer_types = list(BUYER_TYPES)
    shares = [BUYER_TYPES[t]["share"] for t in buyer_types]

    for i in range(C.NUM_CUSTOMERS):
        customer_id = C.FIRST_CUSTOMER_ID + i
        first_name = rng.choice(FIRST_NAMES)
        last_name = rng.choice(LAST_NAMES)

        # About 60% of customers are in the US and 40% in Europe
        if rng.random() < 0.6:
            region = "us"
            city, state = rng.choice(US_CITIES)
            country = "US"
        else:
            region = "eu"
            city, country = rng.choice(EU_CITIES)
            state = ""

        buyer_type = rng.choices(buyer_types, weights=shares)[0]

        customers.append({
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
        })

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
