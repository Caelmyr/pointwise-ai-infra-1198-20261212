"""Vessel-level evidence contracts."""
from dataclasses import dataclass
from decimal import Decimal

from ..lot_intake import wire_number


@dataclass(frozen=True, slots=True)
class VesselSnapshot:
    label: str
    samples: int
    volume: Decimal
    solute: Decimal
    calibrated: bool

    def payload(self):
        return {
            "samples": self.samples,
            "volume": wire_number(self.volume),
            "solute": wire_number(self.solute),
            "calibrated": self.calibrated,
            "sample_gap": max(0, 2 - self.samples),
        }


@dataclass(frozen=True, slots=True)
class CalibrationGate:
    expected_sample_count: int
    calibrated: tuple[str, ...]
    pending: tuple[str, ...]

    @property
    def complete(self):
        return not self.pending

    def payload(self):
        return {
            "expected_sample_count": self.expected_sample_count,
            "calibrated": list(self.calibrated),
            "pending": list(self.pending),
            "complete": self.complete,
        }

