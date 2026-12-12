"""Checks applied before physical material is handed to a consumer."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReleaseDecision:
    allowed: bool
    reason: str
    target_lot: str
    claim_kind: str | None
    amount: str | None

    def payload(self):
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "target_lot": self.target_lot,
            "claim_kind": self.claim_kind,
            "amount": self.amount,
        }

