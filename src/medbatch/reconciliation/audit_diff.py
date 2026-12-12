"""Comparisons used to review reports and restart snapshots."""
from hashlib import sha256
import json


def report_delta(before, after):
    before_vessels = before.payload()["vessels"]
    after_vessels = after.payload()["vessels"]
    changed = []
    for label in sorted(set(before_vessels) | set(after_vessels)):
        if before_vessels.get(label) != after_vessels.get(label):
            changed.append({
                "vessel": label,
                "before": before_vessels.get(label),
                "after": after_vessels.get(label),
            })
    return {
        "changed_vessels": changed,
        "before_digest": before.digest,
        "after_digest": after.digest,
        "before_total": before.payload()["calibrated_solute"],
        "after_total": after.payload()["calibrated_solute"],
        "same_keys": before.observed_keys == after.observed_keys,
    }


def claim_delta(before, after):
    before_claims = {row["claim_id"]: row for row in before.get("claims", [])}
    after_claims = {row["claim_id"]: row for row in after.get("claims", [])}
    return {
        "added": sorted(set(after_claims) - set(before_claims)),
        "removed": sorted(set(before_claims) - set(after_claims)),
        "status_changed": sorted(
            claim_id for claim_id in set(before_claims) & set(after_claims)
            if before_claims[claim_id].get("status")
            != after_claims[claim_id].get("status")
        ),
    }


def receipt_delta(before, after):
    before_receipts = {
        row["receipt_id"] for row in before.get("receipts", [])
    }
    after_receipts = {
        row["receipt_id"] for row in after.get("receipts", [])
    }
    return {
        "added": sorted(after_receipts - before_receipts),
        "removed": sorted(before_receipts - after_receipts),
    }


def fingerprint(value):
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def restart_delta(before, after):
    return {
        "report_unchanged": before["report_digest"] == after["report_digest"],
        "claims": claim_delta(before, after),
        "receipts": receipt_delta(before, after),
        "snapshot_fingerprint": fingerprint(after),
    }
