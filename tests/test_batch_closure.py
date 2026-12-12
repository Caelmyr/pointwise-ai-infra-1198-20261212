import unittest

from medbatch.batch_closure import close_lot, plan_closure
from medbatch.blend_math import reduce_intake
from medbatch.custody_ledger import CustodyStore, LedgerError
from medbatch.lot_intake import normalize_rows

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


class TestBatchClosure(unittest.TestCase):
    def test_incomplete_lot_waits_without_claim(self):
        plan = plan_closure(report(EARLY))
        self.assertEqual(plan.action, "wait")
        self.assertIsNone(plan.kind)
        self.assertEqual(plan.pending, ("B",))

    def test_complete_lot_issues_whole_amount(self):
        plan = plan_closure(report([*EARLY, LATE]))
        self.assertEqual(plan.action, "whole")
        self.assertEqual(plan.amount, 42)
        self.assertEqual(plan.accepted_targets, ("whole",))

    def test_store_receives_whole_claim(self):
        with CustodyStore(":memory:") as store:
            value = close_lot(store, "L", report([*EARLY, LATE]))
            self.assertEqual(value["claim"]["kind"], "whole")
            self.assertEqual(value["claim"]["amount"], "42")

    def test_second_close_is_idempotent(self):
        with CustodyStore(":memory:") as store:
            first = close_lot(store, "L", report([*EARLY, LATE]))
            second = close_lot(store, "L", report([*EARLY, LATE]))
            self.assertEqual(first["claim"], second["claim"])
            self.assertEqual(len(store.claims("L")), 1)

    def test_wait_is_not_persisted_as_claim(self):
        with CustodyStore(":memory:") as store:
            value = close_lot(store, "L", report(EARLY))
            self.assertIsNone(value["claim"])
            self.assertEqual(store.claims("L"), [])

    def test_claim_target_is_readable(self):
        with CustodyStore(":memory:") as store:
            value = close_lot(store, "L", report([*EARLY, LATE]))
            self.assertEqual(
                store.claim(value["claim"]["claim_id"]).scope["accepted_targets"],
                ["whole"],
            )

