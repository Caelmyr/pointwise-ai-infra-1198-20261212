"""Persist a closure decision and expose the resulting claim."""
from .planner import plan_closure


def close_lot(store, lot, report):
    plan = plan_closure(report)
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
    return {
        "plan": plan.payload(),
        "claim": None if claim is None else claim.payload(),
    }


def closure_snapshot(store, lot):
    return {
        "claims": [row.payload() for row in store.claims(lot)],
        "receipts": [row.payload() for row in store.receipts(lot)],
    }

