from decimal import Decimal
import unittest

from medbatch.blend_math import reduce_intake
from medbatch.custody_ledger import CustodyStore
from medbatch.lot_intake import normalize_rows
from medbatch.reconciliation import checkpoint, reconcile
from medbatch.reconciliation.snapshot import with_result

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


class TestReconciliation(unittest.TestCase):
    def setUp(self):
        self.store = CustodyStore(":memory:")
        self.addCleanup(self.store.close)
        self.report = reduce_intake(
            normalize_rows(ROWS, "L", 9), "L", ("A", "B"), 9, 2
        )

    def test_empty_ledger_is_valid(self):
        result = reconcile(self.store, "L", self.report)
        self.assertTrue(result.valid)
        self.assertEqual(result.claim_count, 0)

    def test_open_claim_is_valid(self):
        self.store.issue_claim(
            "L", "whole", Decimal(42), "complete",
            {"accepted_targets": ["whole"]}, 9,
        )
        result = reconcile(self.store, "L", self.report)
        self.assertTrue(result.valid)
        self.assertEqual(result.open_count, 1)

    def test_released_claim_with_receipt_is_valid(self):
        claim = self.store.issue_claim(
            "L", "whole", Decimal(42), "complete",
            {"accepted_targets": ["whole"]}, 9,
        )
        self.store.consume(claim.claim_id, "whole", 9)
        result = reconcile(self.store, "L", self.report)
        self.assertTrue(result.valid)
        self.assertEqual(result.released_count, 1)

    def test_missing_receipt_is_detected(self):
        claim = self.store.issue_claim(
            "L", "whole", Decimal(42), "complete",
            {"accepted_targets": ["whole"]}, 9,
        )
        self.store.connection.execute(
            "UPDATE claims SET status='released' WHERE claim_id=?",
            (claim.claim_id,),
        )
        result = reconcile(self.store, "L", self.report)
        self.assertFalse(result.valid)
        self.assertIn("released-claim-without-receipt", result.issues)

    def test_checkpoint_reads_keys_and_ledger(self):
        value = checkpoint(self.store, "L", self.report)
        self.assertEqual(value["observed_keys"], ["a-1", "a-2", "b-1", "b-2"])
        self.assertEqual(value["store"]["claims"], [])

    def test_result_can_be_combined_with_checkpoint(self):
        result = reconcile(self.store, "L", self.report)
        combined = with_result(result, {"checkpoint": True})
        self.assertTrue(combined["valid"])
        self.assertTrue(combined["checkpoint"]["checkpoint"])

