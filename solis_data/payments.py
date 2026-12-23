import uuid
from datetime import timedelta

from . import config as C

# What happens when a customer pays: most payments go through first time,
# some fail and succeed on a retry, some fail for good, a few are refunded later
OUTCOMES = ["captured", "failed_then_captured", "failed", "refunded"]
OUTCOME_WEIGHTS = [94, 3, 2, 1]


def payment_event(rng, payment_id, order, status, occurred_at):
    return {
        "payment_event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
        "payment_id": payment_id,
        "order_id": order["order_id"],
        "payment_status": status,
        "amount": order["order_amount"],
        "currency_code": order["currency_code"],
        "occurred_at": occurred_at,
        "published_at": occurred_at + timedelta(minutes=rng.randint(1, 5)),
    }


# ============================================
# PAYMENTS
# ============================================
def generate_payments(rng, orders, clean_days=(), first_number=1):
    """The payment provider's events for every order.

    On clean_days every order is paid exactly once, so only the double charge
    separates that day's booked value from its captured value. first_number is the first
    payment's number, PAY0000001 by default.
    """
    events = []
    payment_count = first_number - 1

    for order in orders:
        start = order["placed_at"] + timedelta(seconds=rng.randint(5, 60))
        outcome = "captured" if order["business_date"] in clean_days else rng.choices(OUTCOMES, OUTCOME_WEIGHTS)[0]

        # Each attempt is a new payment: (when it starts, whether it goes through)
        if order["order_id"] == C.DOUBLE_CHARGE_ORDER_ID:
            # The checkout timed out, the customer clicked buy again, and both payments went through
            attempts = [(start, True), (start + timedelta(minutes=2), True)]
        elif outcome == "failed_then_captured":
            attempts = [(start, False), (start + timedelta(minutes=rng.randint(2, 10)), True)]
        elif outcome == "failed":
            attempts = [(start, False)]
        else:
            attempts = [(start, True)]

        for attempt_start, succeeds in attempts:
            payment_count += 1
            payment_id = f"PAY{payment_count:07d}"

            if not succeeds:
                events.append(payment_event(rng, payment_id, order, "failed", attempt_start))
                continue

            captured_at = attempt_start + timedelta(minutes=rng.randint(1, 30))
            events.append(payment_event(rng, payment_id, order, "authorized", attempt_start))
            events.append(payment_event(rng, payment_id, order, "captured", captured_at))

            if outcome == "refunded":
                refunded_at = captured_at + timedelta(days=rng.randint(3, 10), minutes=rng.randint(0, 600))
                events.append(payment_event(rng, payment_id, order, "refunded", refunded_at))

    return events


def first_capture_times(payment_events):
    """When each order was first paid for. Orders that were never paid are missing."""
    captured = {}
    for event in payment_events:
        if event["payment_status"] == "captured" and event["order_id"] not in captured:
            captured[event["order_id"]] = event["occurred_at"]
    return captured
