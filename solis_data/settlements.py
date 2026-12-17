from datetime import timedelta

# The provider pays out each captured payment two days later, minus its fee
SETTLEMENT_DELAY = timedelta(days=2)
FEE_RATE = 0.029
FIXED_FEE = 0.30


def settlement_row(event, extract_version, published_at, fee_amount=None):
    if fee_amount is None:
        fee_amount = round(event["amount"] * FEE_RATE + FIXED_FEE, 2)
    return {
        "settlement_id": f"STL{event['payment_id'][3:]}",
        "payment_id": event["payment_id"],
        "settlement_date": (event["occurred_at"] + SETTLEMENT_DELAY).date(),
        "settled_amount": event["amount"],
        "fee_amount": fee_amount,
        "currency_code": event["currency_code"],
        "extract_version": extract_version,
        "published_at": published_at,
    }


# ============================================
# SETTLEMENTS
# ============================================
def generate_settlements(payment_events, first_date, last_date, published_at):
    """Version 1 of the settlement extract: every captured payment settled between the two dates"""
    rows = [settlement_row(e, 1, published_at) for e in payment_events if e["payment_status"] == "captured"]
    return sorted([r for r in rows if first_date <= r["settlement_date"] <= last_date],
                  key=lambda r: (r["settlement_date"], r["settlement_id"]))


def revise_settlements(rng, rows, first_date, published_at):
    """Version 2: the provider resends recent dates, and corrects the fee on some of them"""
    revised = []
    for row in rows:
        if row["settlement_date"] >= first_date:
            fee = round(row["fee_amount"] + 0.15, 2) if rng.random() < 0.2 else row["fee_amount"]
            revised.append(dict(row, fee_amount=fee, extract_version=2, published_at=published_at))
    return revised


def correct_settlements(rng, rows, count, published_at):
    """Version 3: corrected settled amounts for a handful of settlements only"""
    chosen = rng.sample(rows, count)
    return [dict(row, settled_amount=round(row["settled_amount"] - 5.00, 2), extract_version=3,
                 published_at=published_at) for row in chosen]
