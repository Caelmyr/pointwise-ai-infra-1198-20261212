import unittest

from medbatch.blend_math import reduce_intake
from medbatch.lot_intake import LotError, normalize_rows

EARLY = [
    {"key": "a-1", "lot": "L", "vessel": "A", "volume": "10",
     "concentration": "0.8", "revision": 1, "recipe_version": 9},
    {"key": "a-2", "lot": "L", "vessel": "A", "volume": "20",
     "concentration": "0.8", "revision": 1, "recipe_version": 9},
    {"key": "b-1", "lot": "L", "vessel": "B", "volume": "30",
     "concentration": "0.6", "revision": 1, "recipe_version": 9},
]
LATE = {"key": "b-2", "lot": "L", "vessel": "B", "volume": "0",
        "concentration": "0.6", "revision": 1, "recipe_version": 9}


def report(rows):
    return reduce_intake(
        normalize_rows(rows, "L", 9), "L", ("A", "B"), 9, 2
    )


class TestBlendMath(unittest.TestCase):
    def test_early_report_uses_only_calibrated_vessel(self):
        value = report(EARLY).payload()
        self.assertEqual(value["calibrated_solute"], "24")
        self.assertEqual(value["calibrated"], ["A"])
        self.assertEqual(value["pending"], ["B"])
        self.assertFalse(value["whole_lot"])

    def test_supplement_completes_exact_total(self):
        value = report([*EARLY, LATE]).payload()
        self.assertEqual(value["calibrated_solute"], "42")
        self.assertEqual(value["vessels"]["B"]["solute"], "18")
        self.assertTrue(value["whole_lot"])

    def test_reversed_arrival_has_same_digest(self):
        self.assertEqual(report(EARLY).digest, report(list(reversed(EARLY))).digest)

    def test_duplicate_replay_has_same_digest(self):
        replay = [*EARLY, EARLY[0], EARLY[2], LATE]
        self.assertEqual(report([*EARLY, LATE]).digest, report(replay).digest)

    def test_other_recipe_is_rejected(self):
        with self.assertRaises(LotError):
            reduce_intake(
                normalize_rows(EARLY, "L", 9), "L", ("A", "B"), 8, 2
            )

    def test_unexpected_vessel_is_rejected(self):
        with self.assertRaises(LotError):
            reduce_intake(
                normalize_rows([*EARLY, {**LATE, "vessel": "C"}], "L", 9),
                "L", ("A", "B"), 9, 2,
            )

    def test_isolated_masked_slot_has_zero_contribution(self):
        masked = {**LATE, "key": "pad", "volume": "999",
                  "concentration": "9", "valid": False}
        clean = report([*EARLY, LATE]).payload()
        isolated = report([*EARLY, LATE, masked]).payload()
        self.assertEqual(clean["calibrated_solute"], isolated["calibrated_solute"])
        self.assertEqual(isolated["isolated"][0]["reason"], "masked")

