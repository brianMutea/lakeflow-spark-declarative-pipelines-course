import uuid
from datetime import datetime, time, timedelta

from . import config as C

# Weekends are busier than an ordinary weekday
WEEKEND_BOOST = 1.3

LINES_PER_ORDER = [1, 2, 3]
LINES_WEIGHTS = [60, 30, 10]


def day_weight(day):
    return WEEKEND_BOOST if day.weekday() >= 5 else 1.0


def product_popularity(rng, products):
    """A few products sell far more than the rest"""
    ranks = list(range(len(products)))
    rng.shuffle(ranks)
    return {p["product_id"]: 1 / (rank + 1) for p, rank in zip(products, ranks)}


def daily_order_counts(rng, days, total):
    """Spread the orders over the days, so the counts add up to exactly total"""
    counts = {day: 0 for day in days}
    for day in rng.choices(days, weights=[day_weight(d) for d in days], k=total):
        counts[day] += 1
    return counts


def build_lines(rng, products, popularity):
    num_lines = rng.choices(LINES_PER_ORDER, weights=LINES_WEIGHTS)[0]
    weights = [popularity[p["product_id"]] for p in products]

    # Pick different products for each line
    chosen = []
    while len(chosen) < num_lines:
        product = rng.choices(products, weights=weights)[0]
        if product not in chosen:
            chosen.append(product)

    lines = []
    for number, product in enumerate(chosen, start=1):
        quantity = 1 if rng.random() < 0.8 else 2
        lines.append({
            "line_number": number,
            "product_id": product["product_id"],
            "quantity": quantity,
            "unit_price": product["unit_price"],
            "line_amount": round(product["unit_price"] * quantity, 2),
        })
    return lines


def pick_customer(rng, customers, placed_at):
    """Only customers who registered before the order can place it"""
    eligible = [c for c in customers if c["registered_at"] < placed_at and c["order_weight"] > 0]
    return rng.choices(eligible, weights=[c["order_weight"] for c in eligible])[0]


# ============================================
# ORDERS
# ============================================
def generate_orders(rng, customers, products, popularity, days, total, first_order_id):
    """Generate the orders placed on the given days, numbered in the order they were placed"""
    counts = daily_order_counts(rng, days, total)

    orders = []
    for day in days:
        # Random times during the day, earliest first
        seconds = sorted(rng.randint(0, 86399) for _ in range(counts[day]))
        for second in seconds:
            placed_at = datetime.combine(day, time()) + timedelta(seconds=second)
            customer = pick_customer(rng, customers, placed_at)
            lines = build_lines(rng, products, popularity)

            orders.append({
                "event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                "order_id": first_order_id + len(orders),
                "customer_id": customer["customer_id"],
                "region": customer["region"],
                "business_date": day,
                "placed_at": placed_at,
                "lines": lines,
                "order_amount": round(sum(line["line_amount"] for line in lines), 2),
                "currency_code": "USD",
            })

    return orders


def make_double_charge_order(orders, products):
    """Order 10482: the Chicago customer buys one pair of running shoes"""
    shoes = next(p for p in products if p["product_id"] == C.RUNNING_SHOES_PRODUCT_ID)
    order = next(o for o in orders if o["order_id"] == C.DOUBLE_CHARGE_ORDER_ID)

    order["customer_id"] = C.CHICAGO_CUSTOMER_ID
    order["region"] = "us"
    order["lines"] = [{
        "line_number": 1,
        "product_id": shoes["product_id"],
        "quantity": 1,
        "unit_price": shoes["unit_price"],
        "line_amount": shoes["unit_price"],
    }]
    order["order_amount"] = shoes["unit_price"]
    return order


def make_denver_order(orders):
    """After the move, the Chicago customer orders again, now from Denver"""
    order = next(o for o in orders if o["region"] == "us" and o["placed_at"] > C.MOVE_TO_DENVER_AT)
    order["customer_id"] = C.CHICAGO_CUSTOMER_ID
    return order


def order_event(order, published_at):
    """The order system's "order placed" event, as it appears in an export file"""
    return {
        "event_id": order["event_id"],
        "order_id": order["order_id"],
        "customer_id": order["customer_id"],
        "region": order["region"],
        "business_date": order["business_date"].isoformat(),
        "placed_at": order["placed_at"].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "published_at": published_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "order_amount": order["order_amount"],
        "currency_code": order["currency_code"],
        "lines": order["lines"],
    }
