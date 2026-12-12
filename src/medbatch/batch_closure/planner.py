"""Decide whether the current evidence supports ordinary delivery."""
from decimal import Decimal
from hashlib import sha256
import json

from ..lot_intake import LotError
from .contracts import ClosurePlan

SETTLEMENTS = ("whole", "partial")


def awaiting_relation(pending):
    labels = [str(item).upper() for item in pending]
    if not labels:
        return "awaiting-evidence"
    return "awaiting-" + "-".join(labels)


def covered_scope(existing):
    """Union of vessel and key scopes already bound by issued claims."""
    vessels = set()
    keys = set()
    for claim in existing:
        scope = getattr(claim, "scope", None) or {}
        vessels.update(str(item).upper() for item in scope.get("vessels", ()))
        keys.update(str(item) for item in scope.get("keys", ()))
    return vessels, keys


def _wait_plan(report):
    return ClosurePlan(
        action="wait",
        kind=None,
        amount=None,
        relation=awaiting_relation(report.pending),
        accepted_targets=(),
        scope={
            "vessels": list(report.calibrated),
            "keys": list(report.observed_keys),
        },
        pending=report.pending,
        recipe_version=report.recipe_version,
    )


def _whole_plan(report):
    return ClosurePlan(
        action="whole",
        kind="whole",
        amount=report.calibrated_solute,
        relation="complete",
        accepted_targets=("whole",),
        scope={
            "vessels": list(report.calibrated),
            "keys": list(report.observed_keys),
        },
        pending=(),
        recipe_version=report.recipe_version,
    )


def _partial_plan(report, new_vessels, relation, kind, action):
    amount = sum(
        (row.solute for row in report.snapshots if row.label in new_vessels),
        Decimal(0),
    )
    new_keys = tuple(sorted({
        key
        for label in new_vessels
        for key in report.vessel_keys.get(label, ())
    }))
    return ClosurePlan(
        action=action,
        kind=kind,
        amount=amount,
        relation=relation,
        accepted_targets=tuple(new_vessels),
        scope={"vessels": list(new_vessels), "keys": list(new_keys)},
        pending=tuple(report.pending),
        recipe_version=report.recipe_version,
    )


def plan_closure(report, settlement="whole", existing=()):
    """Plan the next closure step for a report.

    ``settlement="whole"`` waits for complete evidence and issues a single
    whole-lot claim. ``settlement="partial"`` issues a claim for every newly
    calibrated vessel group as soon as it clears the sample gate, and a
    supplement claim once the remaining vessels complete; vessels already
    bound by an issued claim are never paid twice.
    """
    settlement = str(settlement).strip().lower()
    if settlement not in SETTLEMENTS:
        raise LotError("settlement must be 'whole' or 'partial'")
    if settlement == "whole":
        return _whole_plan(report) if report.whole_lot else _wait_plan(report)
    covered_vessels, _ = covered_scope(existing)
    new_vessels = tuple(
        label for label in report.calibrated if label not in covered_vessels
    )
    if not new_vessels:
        if report.pending:
            return _wait_plan(report)
        return ClosurePlan(
            action="complete",
            kind=None,
            amount=None,
            relation="complete",
            accepted_targets=(),
            scope={
                "vessels": list(report.calibrated),
                "keys": list(report.observed_keys),
            },
            pending=(),
            recipe_version=report.recipe_version,
        )
    if not report.pending and not covered_vessels:
        return _whole_plan(report)
    if report.pending:
        return _partial_plan(
            report, new_vessels, awaiting_relation(report.pending),
            "partial", "partial",
        )
    return _partial_plan(
        report, new_vessels, "supplement", "supplement", "supplement",
    )


def closure_record(lot, settlement, report, plan, claims):
    """Durable waiting/closed state persisted by every formal closure."""
    covered_vessels, _ = covered_scope(claims)
    complete = report.whole_lot and all(
        label in covered_vessels for label in report.calibrated
    )
    return {
        "lot": lot,
        "settlement": settlement,
        "status": "closed" if complete else "waiting",
        "closed": complete,
        "waiting_for": [] if complete else list(report.pending),
        "recipe_version": report.recipe_version,
        "observed_keys": list(report.observed_keys),
        "report_digest": report.digest,
        "relation": plan.relation,
        "action": plan.action,
        "claims": [row.claim_id for row in claims],
    }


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
