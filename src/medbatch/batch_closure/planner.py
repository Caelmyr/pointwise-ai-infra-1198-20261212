"""Decide whether the current evidence supports ordinary delivery."""
from hashlib import sha256
import json

from .contracts import ClosurePlan


def plan_closure(report):
    keys = list(report.observed_keys)
    vessels = list(report.calibrated)
    if not report.whole_lot:
        return ClosurePlan(
            action="wait",
            kind=None,
            amount=None,
            relation="awaiting-vessels" if report.pending else "awaiting-evidence",
            accepted_targets=(),
            scope={"vessels": vessels, "keys": keys},
            pending=report.pending,
            recipe_version=report.recipe_version,
        )
    return ClosurePlan(
        action="whole",
        kind="whole",
        amount=report.calibrated_solute,
        relation="complete",
        accepted_targets=("whole",),
        scope={"vessels": vessels, "keys": keys},
        pending=(),
        recipe_version=report.recipe_version,
    )


def pending_labels(report):
    return tuple(sorted(report.pending))


def plan_matches_report(plan, report):
    if plan.recipe_version != report.recipe_version:
        return False
    if plan.scope.get("keys") != list(report.observed_keys):
        return False
    if plan.scope.get("vessels") != list(report.calibrated):
        return False
    if report.whole_lot:
        return (
            plan.action == "whole"
            and plan.kind == "whole"
            and plan.amount == report.calibrated_solute
        )
    return plan.action == "wait" and not plan.issues_claim


def receivable_targets(plan):
    return plan.accepted_targets if plan.issues_claim else ()


def waiting_record(report):
    plan = plan_closure(report)
    record = plan.record()
    if record is None or plan.issues_claim:
        return None
    return {
        **record,
        "waiting_for": list(report.pending),
        "observed_keys": list(report.observed_keys),
        "closed": False,
    }


def complete_record(report):
    plan = plan_closure(report)
    if not plan.issues_claim:
        return None
    return {
        "action": plan.action,
        "kind": plan.kind,
        "amount": plan.payload()["amount"],
        "relation": plan.relation,
        "recipe_version": plan.recipe_version,
        "scope": plan.scope,
        "closed": True,
    }


def closure_identity(report):
    value = {
        "lot": report.lot,
        "recipe_version": report.recipe_version,
        "keys": list(report.observed_keys),
        "calibrated": list(report.calibrated),
        "pending": list(report.pending),
        "digest": report.digest,
    }
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def supersedes(waiting, completed):
    if waiting is None or completed is None:
        return False
    if waiting["recipe_version"] != completed["recipe_version"]:
        return False
    if not waiting["waiting_for"]:
        return False
    return set(waiting["waiting_for"]).issubset(
        set(completed["scope"]["vessels"])
    )

