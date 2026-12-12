"""Durable material custody records."""
from dataclasses import dataclass
from decimal import Decimal
import json

from ..lot_intake import wire_number


class LedgerError(ValueError):
    """A custody transition cannot be applied."""


@dataclass(frozen=True, slots=True)
class ClaimRecord:
    claim_id: str
    lot: str
    kind: str
    amount: Decimal
    relation: str
    scope: dict
    recipe_version: int
    status: str

    def payload(self):
        targets = tuple(self.scope.get("accepted_targets", ()))
        return {
            "claim_id": self.claim_id,
            "lot": self.lot,
            "kind": self.kind,
            "amount": wire_number(self.amount),
            "relation": self.relation,
            "scope": self.scope,
            "recipe_version": self.recipe_version,
            "status": self.status,
            "accepted_targets": list(targets),
        }


@dataclass(frozen=True, slots=True)
class ReceiptRecord:
    receipt_id: str
    claim_id: str
    lot: str
    target_lot: str
    amount: Decimal
    recipe_version: int

    def payload(self):
        return {
            "receipt_id": self.receipt_id,
            "claim_id": self.claim_id,
            "lot": self.lot,
            "target_lot": self.target_lot,
            "amount": wire_number(self.amount),
            "recipe_version": self.recipe_version,
        }


def encode_scope(scope):
    if not isinstance(scope, dict):
        raise LedgerError("claim scope must be an object")
    return json.dumps(
        scope, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def decode_scope(text):
    try:
        value = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        raise LedgerError("claim scope is unreadable") from None
    if not isinstance(value, dict):
        raise LedgerError("claim scope must be an object")
    return value


def encoded_targets(scope):
    targets = scope.get("accepted_targets", ())
    if not isinstance(targets, (list, tuple)):
        raise LedgerError("claim targets must be a list")
    return tuple(str(item) for item in targets)

