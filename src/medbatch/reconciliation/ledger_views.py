"""Read models over authoritative custody claims and receipts."""
from collections import Counter
from decimal import Decimal

from ..lot_intake import wire_number


def claim_view(claim):
    return {
        **claim.payload(),
        "can_release": claim.status == "open",
    }


def open_claims(store, lot=None):
    return [row for row in store.claims(lot) if row.status == "open"]


def lot_view(store, lot):
    claims = store.claims(lot)
    receipts = store.receipts(lot)
    claim_total = sum((row.amount for row in claims), Decimal(0))
    receipt_total = sum((row.amount for row in receipts), Decimal(0))
    return {
        "lot": lot,
        "claims": [claim_view(row) for row in claims],
        "receipts": [row.payload() for row in receipts],
        "claim_total": wire_number(claim_total),
        "receipt_total": wire_number(receipt_total),
        "balanced": claim_total == receipt_total,
    }


def claim_kind_counts(claims):
    return dict(sorted(Counter(row.kind for row in claims).items()))


def latest_receipt(store, lot):
    rows = store.receipts(lot)
    return rows[-1].payload() if rows else None

