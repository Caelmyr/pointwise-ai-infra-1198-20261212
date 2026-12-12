from decimal import Decimal
import unittest

from medbatch.custody_ledger import CustodyStore, LedgerError
from medbatch.release_gate import evaluate_release, release_material

SCOPE = {
    "vessels": ["A", "B"],
    "keys": ["a-1", "b-1"],
    "accepted_targets": ["whole"],
}


class TestReleaseGate(unittest.TestCase):
    def setUp(self):
        self.store = CustodyStore(":memory:")
        self.addCleanup(self.store.close)
        self.claim = self.store.issue_claim(
            "L", "whole", Decimal(42), "complete", SCOPE, 9
        )

    def test_whole_claim_allows_whole_material(self):
        decision = evaluate_release(self.claim, "whole", 9)
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.amount, "42")

    def test_wrong_material_identity_is_rejected(self):
        decision = evaluate_release(self.claim, "A", 9)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "material-identity-mismatch")

    def test_stale_recipe_is_rejected(self):
        decision = evaluate_release(self.claim, "whole", 8)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "recipe-version-mismatch")

    def test_unsupported_claim_kind_is_rejected(self):
        partial = self.store.issue_claim(
            "L", "partial", Decimal(24), "awaiting-B",
            {**SCOPE, "accepted_targets": ["A"]}, 9,
        )
        decision = evaluate_release(partial, "A", 9)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "claim-kind-not-supported")

    def test_release_creates_receipt(self):
        result = release_material(self.store, self.claim.claim_id, "whole", 9)
        self.assertEqual(result["receipt"]["amount"], "42")
        self.assertEqual(result["claim"]["status"], "released")

    def test_second_release_is_rejected(self):
        release_material(self.store, self.claim.claim_id, "whole", 9)
        with self.assertRaises(LedgerError):
            release_material(self.store, self.claim.claim_id, "whole", 9)

    def test_released_state_survives_claim_readback(self):
        release_material(self.store, self.claim.claim_id, "whole", 9)
        self.assertEqual(
            self.store.claim(self.claim.claim_id).status, "released"
        )

