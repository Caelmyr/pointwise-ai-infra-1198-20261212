"""Release policy for the currently supported whole-lot claim."""
from ..custody_ledger import LedgerError, encoded_targets
from ..lot_intake import wire_number
from .contracts import ReleaseDecision


def evaluate_release(claim, target_lot, recipe_version):
    target = str(target_lot).strip()
    if claim.status != "open":
        return ReleaseDecision(False, "claim-already-released", target,
                               claim.kind, wire_number(claim.amount))
    if int(recipe_version) != claim.recipe_version:
        return ReleaseDecision(False, "recipe-version-mismatch", target,
                               claim.kind, wire_number(claim.amount))
    if claim.kind != "whole":
        return ReleaseDecision(False, "claim-kind-not-supported", target,
                               claim.kind, wire_number(claim.amount))
    if target not in encoded_targets(claim.scope):
        return ReleaseDecision(False, "material-identity-mismatch", target,
                               claim.kind, wire_number(claim.amount))
    if target != "whole":
        return ReleaseDecision(False, "whole-claim-requires-whole-lot", target,
                               claim.kind, wire_number(claim.amount))
    return ReleaseDecision(True, "eligible", target, claim.kind,
                           wire_number(claim.amount))


def require_release(claim, target_lot, recipe_version):
    decision = evaluate_release(claim, target_lot, recipe_version)
    if not decision.allowed:
        raise LedgerError(decision.reason)
    return decision


def identity_matrix(claim):
    return {
        "claim_id": claim.claim_id,
        "kind": claim.kind,
        "relation": claim.relation,
        "status": claim.status,
        "targets": list(encoded_targets(claim.scope)),
        "recipe_version": claim.recipe_version,
        "amount": wire_number(claim.amount),
    }


def claim_is_terminal(claim):
    return claim.status == "released"


def remaining_targets(claim):
    return () if claim_is_terminal(claim) else encoded_targets(claim.scope)

