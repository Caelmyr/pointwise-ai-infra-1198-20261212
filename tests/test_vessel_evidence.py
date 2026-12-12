from decimal import Decimal
import unittest

from medbatch.lot_intake import normalize_rows
from medbatch.vessel_evidence import (
    calibration_gate,
    evidence_gap,
    vessel_snapshots,
)
from medbatch.vessel_evidence.gate import calibrate

ROWS = [
    {"key": "a-1", "lot": "L", "vessel": "A", "volume": "10",
     "concentration": "0.8", "revision": 1, "recipe_version": 9},
    {"key": "a-2", "lot": "L", "vessel": "A", "volume": "20",
     "concentration": "0.8", "revision": 1, "recipe_version": 9},
    {"key": "b-1", "lot": "L", "vessel": "B", "volume": "30",
     "concentration": "0.6", "revision": 1, "recipe_version": 9},
    {"key": "b-2", "lot": "L", "vessel": "B", "volume": "0",
     "concentration": "0.6", "revision": 1, "recipe_version": 9},
]


class TestVesselEvidence(unittest.TestCase):
    def setUp(self):
        self.observations = normalize_rows(ROWS, "L", 9).observations
        self.snapshots = vessel_snapshots(self.observations, 2)

    def test_threshold_is_inclusive(self):
        self.assertEqual(calibrate("A", 2, 2), (True, 0))
        self.assertEqual(calibrate("A", 1, 2), (False, 1))

    def test_zero_volume_observation_still_counts_as_sample(self):
        b = next(row for row in self.snapshots if row.label == "B")
        self.assertEqual(b.samples, 2)
        self.assertTrue(b.calibrated)
        self.assertEqual(b.volume, 30)

    def test_solute_uses_volume_weight(self):
        a = next(row for row in self.snapshots if row.label == "A")
        b = next(row for row in self.snapshots if row.label == "B")
        self.assertEqual(a.solute, Decimal("24"))
        self.assertEqual(b.solute, Decimal("18"))

    def test_gate_reports_pending_vessel(self):
        incomplete = vessel_snapshots(self.observations[:3], 2)
        gate = calibration_gate(incomplete, ("A", "B"), 2)
        self.assertEqual(gate.calibrated, ("A",))
        self.assertEqual(gate.pending, ("B",))
        self.assertFalse(gate.complete)

    def test_gap_counts_missing_samples(self):
        incomplete = vessel_snapshots(self.observations[:3], 2)
        self.assertEqual(
            evidence_gap(incomplete, ("A", "B"), 2),
            ({"vessel": "B", "have": 1, "need": 1},),
        )

    def test_payload_formats_exact_values(self):
        payload = self.snapshots[0].payload()
        self.assertEqual(payload["solute"], "24")
        self.assertEqual(payload["sample_gap"], 0)

