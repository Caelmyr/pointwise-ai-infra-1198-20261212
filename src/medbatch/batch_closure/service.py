"""Persist a closure decision and expose the resulting claim."""
from .planner import closure_record, plan_closure


def close_lot(store, lot, report, settlement=None):
    """Apply the lot's persisted settlement policy to the current report.

    The decision is durable: issued claims stay readable unchanged and the
    waiting/closed record is upserted so a restart can read which vessels
    the lot awaits, under which recipe version and observation set.
    """
    if settlement is None:
        settlement = store.lot_settlement(lot)
    plan = plan_closure(report, settlement, store.claims(lot))
    claim = None
    if plan.issues_claim:
        claim = store.issue_claim(
            lot=lot,
            kind=plan.kind,
            amount=plan.amount,
            relation=plan.relation,
            scope={
                **plan.scope,
                "accepted_targets": list(plan.accepted_targets),
                "pending": list(plan.pending),
            },
            recipe_version=plan.recipe_version,
        )
    claims = store.claims(lot)
    record = closure_record(lot, settlement, report, plan, claims)
    store.save_closure(lot, record)
    return {
        "plan": plan.payload(),
        "claim": None if claim is None else claim.payload(),
        "closure": record,
        "claims": [row.payload() for row in claims],
    }


def closure_snapshot(store, lot):
    return {
        "closure": store.closure(lot),
        "claims": [row.payload() for row in store.claims(lot)],
        "receipts": [row.payload() for row in store.receipts(lot)],
    }
