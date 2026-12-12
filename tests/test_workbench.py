from tempfile import TemporaryDirectory
import unittest

from medbatch.demo import EARLY, SUPPLEMENT, sample
from medbatch.http_api import ROUTES
from medbatch.workbench import Workbench


class TestWorkbench(unittest.TestCase):
    def test_demo_waits_then_delivers_whole_lot(self):
        with Workbench(":memory:") as workbench:
            result = sample(workbench)
            self.assertEqual(result["waiting"]["plan"]["action"], "wait")
            self.assertEqual(result["settled"]["plan"]["action"], "whole")
            self.assertEqual(result["complete_report"]["calibrated_solute"], "42")
            self.assertTrue(result["audit"]["valid"])

    def test_claims_and_receipts_survive_reopen(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/custody.db"
            with Workbench(path) as workbench:
                workbench.configure("LOT-H3", ("A", "B"), 9, 2)
                workbench.ingest([*EARLY, *SUPPLEMENT])
                closed = workbench.close_lot("LOT-H3")
                workbench.release(
                    closed["claim"]["claim_id"], "whole", 9
                )
            with Workbench(path) as reopened:
                self.assertEqual(reopened.report("LOT-H3").calibrated_solute, 42)
                self.assertEqual(len(reopened.claims("LOT-H3")), 1)
                self.assertEqual(reopened.counts("LOT-H3")["receipts"], 1)

    def test_early_ingest_isolates_mask_and_resend(self):
        with Workbench(":memory:") as workbench:
            workbench.configure("LOT-H3", ("A", "B"), 9, 2)
            result = workbench.ingest([dict(row) for row in EARLY])
            self.assertEqual(result["duplicates"], 1)
            self.assertEqual(result["isolated"][0]["reason"], "masked")

    def test_report_has_exact_calibrated_scope(self):
        with Workbench(":memory:") as workbench:
            workbench.configure("LOT-H3", ("A", "B"), 9, 2)
            workbench.ingest([dict(row) for row in EARLY])
            report = workbench.report("LOT-H3")
            self.assertEqual(report.calibrated_solute, 24)
            self.assertEqual(report.pending, ("B",))

    def test_complete_ingest_issues_single_claim(self):
        with Workbench(":memory:") as workbench:
            workbench.configure("LOT-H3", ("A", "B"), 9, 2)
            workbench.ingest([*EARLY, *SUPPLEMENT])
            closed = workbench.close_lot("LOT-H3")
            self.assertEqual(closed["claim"]["amount"], "42")
            self.assertEqual(len(workbench.claims("LOT-H3")), 1)

    def test_http_route_table_contains_business_entries(self):
        paths = {path for _, path in ROUTES}
        self.assertIn("/healthz", paths)
        self.assertIn("/v1/report", paths)
        self.assertIn("/v1/release", paths)
        self.assertGreaterEqual(len(paths), 5)

    def test_chunked_and_single_ingest_give_same_report(self):
        rows = [dict(row) for row in (*EARLY, *SUPPLEMENT)]
        with Workbench(":memory:") as single:
            single.configure("LOT-H3", ("A", "B"), 9, 2)
            single.ingest(rows)
            baseline = single.report("LOT-H3").payload()
        with Workbench(":memory:") as chunked:
            chunked.configure("LOT-H3", ("A", "B"), 9, 2)
            chunked.ingest(rows[:2])
            chunked.ingest(rows[2:4])
            chunked.ingest(rows[4:])
            chunked.ingest(rows[:3])
            replay = chunked.report("LOT-H3").payload()
        self.assertEqual(baseline, replay)
        self.assertEqual(baseline["calibrated_solute"], "42")

