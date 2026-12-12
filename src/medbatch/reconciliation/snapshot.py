"""Read-back checkpoint for process restarts."""
from .contracts import ReconciliationResult


def checkpoint(store, lot, report):
    claims = store.claims(lot)
    receipts = store.receipts(lot)
    return {
        "lot": lot,
        "recipe_version": report.recipe_version,
        "report_digest": report.digest,
        "observed_keys": list(report.observed_keys),
        "closure": store.closure(lot),
        "claims": [row.payload() for row in claims],
        "receipts": [row.payload() for row in receipts],
        "store": store_snapshot(store),
    }


def with_result(result, checkpoint_value):
    if not isinstance(result, ReconciliationResult):
        raise TypeError("result must be a reconciliation result")
    value = result.payload()
    value["checkpoint"] = checkpoint_value
    return value


def store_snapshot(store):
    lots = []
    observations = []
    for row in store.lots():
        lot = row["lot"]
        lots.append(row)
        observations.extend(store.observations(lot))
    return {
        "lots": lots,
        "observations": observations,
        "claims": [row.payload() for row in store.claims()],
        "receipts": [row.payload() for row in store.receipts()],
        "closures": store.closures(),
    }

