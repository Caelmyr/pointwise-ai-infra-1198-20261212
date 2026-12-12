"""Commit a checked claim into a durable custody receipt."""
from .policy import require_release


def release_material(store, claim_id, target_lot, recipe_version):
    claim = store.claim(claim_id)
    decision = require_release(claim, target_lot, recipe_version)
    receipt = store.consume(claim_id, target_lot, recipe_version)
    return {
        "decision": decision.payload(),
        "receipt": receipt.payload(),
        "claim": store.claim(claim_id).payload(),
    }


def inspect_release(store, claim_id, target_lot, recipe_version):
    claim = store.claim(claim_id)
    return require_release(claim, target_lot, recipe_version).payload()

