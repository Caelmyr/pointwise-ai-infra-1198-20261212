"""Canonical report for a multi-vessel extraction lot."""
from dataclasses import dataclass
from decimal import Decimal

from ..lot_intake import wire_number
from ..vessel_evidence import VesselSnapshot


@dataclass(frozen=True, slots=True)
class BlendReport:
    lot: str
    recipe_version: int
    minimum_samples: int
    snapshots: tuple[VesselSnapshot, ...]
    calibrated: tuple[str, ...]
    pending: tuple[str, ...]
    isolated: tuple[dict, ...]
    observed_keys: tuple[str, ...]
    vessel_keys: dict
    digest: str

    @property
    def whole_lot(self):
        return not self.pending

    @property
    def calibrated_solute(self):
        return sum(
            (row.solute for row in self.snapshots if row.calibrated),
            start=Decimal(0),
        )

    @property
    def calibrated_volume(self):
        return sum(
            (row.volume for row in self.snapshots if row.calibrated),
            start=Decimal(0),
        )

    def payload(self):
        return {
            "lot": self.lot,
            "recipe_version": self.recipe_version,
            "minimum_samples": self.minimum_samples,
            "vessels": {
                row.label: row.payload() for row in self.snapshots
            },
            "calibrated": list(self.calibrated),
            "pending": list(self.pending),
            "whole_lot": self.whole_lot,
            "calibrated_volume": wire_number(self.calibrated_volume),
            "calibrated_solute": wire_number(self.calibrated_solute),
            "observed_keys": list(self.observed_keys),
            "vessel_keys": {
                label: list(keys)
                for label, keys in self.vessel_keys.items()
            },
            "isolated": list(self.isolated),
            "digest": self.digest,
        }

