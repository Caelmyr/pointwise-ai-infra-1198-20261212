from decimal import Decimal
import unittest

from medbatch.custody_ledger import CustodyStore, LedgerError

OBS = {
    "key": "a-1", "lot": "L", "vessel": "A", "volume": "10",
    "concentration": "0.8", "revision": 1, "recipe_version": 9,
}
SCOPE = {
    "vessels": ["A", "B"],
    "keys": ["a-1"],
    "accepted_targets": ["whole"],
}


class TestCustodyLedger(unittest.TestCase):
    def setUp(self):
        self.store = CustodyStore(":memory:")
        self.addCleanup(self.store.close)
        self.store.configure("L", 9, 2, ("A", "B"))

    def test_lot_configuration_is_frozen(self):
        with self.assertRaises(LedgerError):
            self.store.configure("L", 8, 2, ("A", "B"))

    def test_new_revision_replaces_observation(self):
        self.store.put_observations([OBS])
        self.store.put_observations([{**OBS, "volume": "12", "revision": 2}])
        self.assertEqual(self.store.observations("L")[0]["volume"], "12")

    def test_same_revision_conflict_is_rejected(self):
        self.store.put_observations([OBS])
        with self.assertRaises(LedgerError):
            self.store.put_observations([{**OBS, "volume": "11"}])

    def test_older_revision_cannot_overwrite(self):
        self.store.put_observations([{**OBS, "revision": 2}])
        with self.assertRaises(LedgerError):
            self.store.put_observations([OBS])

    def test_claim_issue_is_idempotent(self):
        first = self.store.issue_claim(
            "L", "whole", Decimal(42), "complete", SCOPE, 9
        )
        second = self.store.issue_claim(
            "L", "whole", Decimal(42), "complete", SCOPE, 9
        )
        self.assertEqual(first, second)

    def test_claim_consumes_exactly_once(self):
        claim = self.store.issue_claim(
            "L", "whole", Decimal(42), "complete", SCOPE, 9
        )
        self.store.consume(claim.claim_id, "whole", 9)
        with self.assertRaises(LedgerError):
            self.store.consume(claim.claim_id, "whole", 9)

    def test_wrong_material_is_rejected(self):
        claim = self.store.issue_claim(
            "L", "whole", Decimal(42), "complete", SCOPE, 9
        )
        with self.assertRaises(LedgerError):
            self.store.consume(claim.claim_id, "A", 9)

    def test_lots_are_readable_for_reconciliation(self):
        self.store.issue_claim(
            "L", "whole", Decimal(42), "complete", SCOPE, 9
        )
        self.assertEqual(len(self.store.lots()), 1)
        self.assertEqual(len(self.store.claims()), 1)

