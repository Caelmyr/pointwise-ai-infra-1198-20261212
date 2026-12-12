"""Reconcile numeric report, claims, receipts, and persisted status."""
from hashlib import sha256
import json

from .contracts import ReconciliationResult


def _ledger_digest(store, lot):
    claims = [row.payload() for row in store.claims(lot)]
    receipts = [row.payload() for row in store.receipts(lot)]
    encoded = json.dumps(
        {"claims": claims, "receipts": receipts},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def reconcile(store, lot, report):
    claims = store.claims(lot)
    receipts = store.receipts(lot)
    receipts_by_claim = {row.claim_id for row in receipts}
    open_claims = [row for row in claims if row.status == "open"]
    record = store.closure(lot)
    issues = []
    for claim in claims:
        if claim.status == "released" and claim.claim_id not in receipts_by_claim:
            issues.append("released-claim-without-receipt")
        if claim.status == "open" and claim.claim_id in receipts_by_claim:
            issues.append("receipt-for-open-claim")
        if claim.recipe_version != report.recipe_version:
            issues.append("claim-recipe-version-mismatch")
    for receipt in receipts:
        if receipt.lot != lot:
            issues.append("receipt-lot-mismatch")
    key_holders = {}
    for claim in claims:
        for key in claim.scope.get("keys", ()):
            key_holders.setdefault(str(key), set()).add(claim.claim_id)
    if any(len(holders) > 1 for holders in key_holders.values()):
        issues.append("claim-scope-overlap")
    if record is not None:
        if record.get("recipe_version") != report.recipe_version:
            issues.append("closure-recipe-version-mismatch")
        if record.get("closed") and not claims:
            issues.append("closed-without-claim")
    result = ReconciliationResult(
        lot=lot,
        report_digest=report.digest,
        ledger_digest=_ledger_digest(store, lot),
        claim_count=len(claims),
        receipt_count=len(receipts),
        open_count=len(open_claims),
        released_count=sum(1 for row in claims if row.status == "released"),
        valid=not issues,
        issues=tuple(sorted(set(issues))),
        closure=record,
    )
    return result

