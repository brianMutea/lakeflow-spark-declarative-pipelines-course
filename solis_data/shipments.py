import uuid
from datetime import timedelta

STATUSES = ["packed", "shipped", "delivered"]


def shipment_event(rng, order_id, status, sequence_number, occurred_at):
    return {
        "shipment_event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
        "shipment_id": f"SHP{order_id}",
        "order_id": order_id,
        "shipment_status": status,
        "sequence_number": sequence_number,
        "occurred_at": occurred_at,
        "published_at": occurred_at + timedelta(minutes=rng.randint(5, 30)),
    }


# ============================================
# SHIPMENTS
# ============================================
def generate_shipments(rng, capture_times):
    """One shipment per paid order: packed, then shipped, then delivered"""
    events = []
    for order_id, captured_at in capture_times.items():
        packed_at = captured_at + timedelta(hours=rng.randint(2, 20), minutes=rng.randint(0, 59))
        shipped_at = packed_at + timedelta(hours=rng.randint(4, 30), minutes=rng.randint(0, 59))
        delivered_at = shipped_at + timedelta(days=rng.randint(1, 4), hours=rng.randint(0, 10))

        for number, (status, occurred_at) in enumerate(zip(STATUSES, [packed_at, shipped_at, delivered_at]), 1):
            events.append(shipment_event(rng, order_id, status, number, occurred_at))
    return events
