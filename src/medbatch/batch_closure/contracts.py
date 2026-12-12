"""Closure request and issued claim description."""
from dataclasses import dataclass
from decimal import Decimal

from ..lot_intake import wire_number


@dataclass(frozen=True, slots=True)
class ClosurePlan:
    action: str
    kind: str | None
    amount: Decimal | None
    relation: str
    accepted_targets: tuple[str, ...]
    scope: dict
    pending: tuple[str, ...]
    recipe_version: int

    @property
    def issues_claim(self):
        return self.kind is not None

    def payload(self):
        return {
            "action": self.action,
            "kind": self.kind,
            "amount": None if self.amount is None else wire_number(self.amount),
            "relation": self.relation,
            "accepted_targets": list(self.accepted_targets),
            "scope": self.scope,
            "pending": list(self.pending),
            "recipe_version": self.recipe_version,
        }

    def record(self):
        if not self.issues_claim and not self.pending:
            return None
        return {
            "action": self.action,
            "kind": self.kind,
            "amount": None if self.amount is None else wire_number(self.amount),
            "relation": self.relation,
            "pending": list(self.pending),
            "recipe_version": self.recipe_version,
            "scope": self.scope,
            "accepted_targets": list(self.accepted_targets),
        }

