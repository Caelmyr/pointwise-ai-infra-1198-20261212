import unittest

from medbatch.lot_intake import LotError, normalize_rows, wire_number


def row(key="a-1", vessel="A", volume="10", concentration="0.8", revision=1, **extra):
    value = {
        "key": key,
        "lot": "LOT-H3",
        "vessel": vessel,
        "volume": volume,
        "concentration": concentration,
        "revision": revision,
        "recipe_version": 9,
    }
    value.update(extra)
    return value


class TestLotIntake(unittest.TestCase):
    def test_exact_resend_is_counted_once(self):
        result = normalize_rows([row(), row()], "LOT-H3", 9)
        self.assertEqual(result.keys, ("a-1",))
        self.assertEqual(result.duplicate_count, 1)
        self.assertEqual(result.isolated, ())

    def test_invalid_placeholder_is_isolated(self):
        result = normalize_rows(
            [row(), row(key="pad", volume="999", concentration="9", valid=False)],
            "LOT-H3", 9,
        )
        self.assertEqual(result.keys, ("a-1",))
        self.assertEqual(result.isolated[0].reason, "masked")

    def test_new_revision_replaces_old(self):
        result = normalize_rows(
            [row(volume="10"), row(volume="12", revision=2)],
            "LOT-H3", 9,
        )
        self.assertEqual(result.observations[0].volume, 12)
        self.assertEqual(result.isolated[0].reason, "older-revision")

    def test_same_revision_conflict_is_rejected(self):
        with self.assertRaises(LotError):
            normalize_rows(
                [row(volume="10"), row(volume="11")],
                "LOT-H3", 9,
            )

    def test_other_lot_is_rejected(self):
        with self.assertRaises(LotError):
            normalize_rows([{**row(), "lot": "OTHER"}], "LOT-H3", 9)

    def test_other_recipe_is_rejected(self):
        with self.assertRaises(LotError):
            normalize_rows([{**row(), "recipe_version": 8}], "LOT-H3", 9)

    def test_order_and_decimal_text_are_stable(self):
        forward = normalize_rows([row(), row(key="a-2", volume="20")], "LOT-H3", 9)
        reverse = normalize_rows([row(key="a-2", volume="20"), row()], "LOT-H3", 9)
        self.assertEqual(forward.keys, reverse.keys)
        self.assertEqual(wire_number(forward.observations[0].solute), "8")

