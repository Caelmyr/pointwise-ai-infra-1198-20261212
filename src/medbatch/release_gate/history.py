"""Custody identity audit over release claims and their receipts."""
from collections import Counter

from ..custody_ledger import encoded_targets
from ..lot_intake import wire_number
from .policy import identity_matrix, remaining_targets


def release_history(store, lot):
    receipts = {row.claim_id: row for row in store.receipts(lot)}
    rows = []
    for claim in store.claims(lot):
        receipt = receipts.get(claim.claim_id)
        rows.append({
            **identity_matrix(claim),
            "receipt": None if receipt is None else receipt.payload(),
            "remaining_targets": list(remaining_targets(claim)),
        })
    return rows


def coverage_ledger(store, lot):
    coverage = {}
    for claim in store.claims(lot):
        for target in encoded_targets(claim.scope):
            coverage.setdefault(target, []).append({
                "claim_id": claim.claim_id,
                "kind": claim.kind,
                "status": claim.status,
                "amount": wire_number(claim.amount),
            })
    return coverage


def overlapping_targets(store, lot):
    coverage = coverage_ledger(store, lot)
    return {
        target: rows for target, rows in coverage.items()
        if len(rows) > 1
    }


def release_counts(store, lot):
    claims = store.claims(lot)
    return {
        "claims": len(claims),
        "open": sum(1 for row in claims if row.status == "open"),
        "released": sum(1 for row in claims if row.status == "released"),
        "kinds": dict(sorted(Counter(row.kind for row in claims).items())),
        "receipts": len(store.receipts(lot)),
    }


def unclaimed_targets(store, lot):
    return sorted(
        target for target, rows in coverage_ledger(store, lot).items()
        if all(row["status"] == "open" for row in rows)
    )


def history_cardinality(store, lot):
    claims = store.claims(lot)
    targets = Counter()
    for claim in claims:
        targets.update(encoded_targets(claim.scope))
    return {
        "claim_targets": dict(sorted(targets.items())),
        "receipts": len(store.receipts(lot)),
        "distinct_claims": len({row.claim_id for row in claims}),
    }


def release_audit(store, lot):
    overlaps = overlapping_targets(store, lot)
    counts = release_counts(store, lot)
    return {
        "lot": lot,
        "counts": counts,
        "overlaps": overlaps,
        "balanced": counts["open"] + counts["released"] == counts["claims"],
        "has_overlap": bool(overlaps),
        "history": release_history(store, lot),
    }
