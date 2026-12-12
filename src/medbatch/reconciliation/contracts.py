"""Audit result for a material custody lot."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReconciliationResult:
    lot: str
    report_digest: str
    ledger_digest: str
    claim_count: int
    receipt_count: int
    open_count: int
    released_count: int
    valid: bool
    issues: tuple[str, ...]
    closure: dict | None = None

    def payload(self):
        return {
            "lot": self.lot,
            "report_digest": self.report_digest,
            "ledger_digest": self.ledger_digest,
            "claim_count": self.claim_count,
            "receipt_count": self.receipt_count,
            "open_count": self.open_count,
            "released_count": self.released_count,
            "valid": self.valid,
            "issues": list(self.issues),
            "closure": self.closure,
        }

