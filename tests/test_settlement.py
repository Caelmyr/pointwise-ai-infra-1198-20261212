"""Settlement strategies: partial-first delivery and whole-lot waiting."""
from decimal import Decimal
import http.client
from http.server import ThreadingHTTPServer
import json
import sqlite3
from tempfile import TemporaryDirectory
import threading
import unittest

from medbatch.demo import EARLY, SUPPLEMENT
from medbatch.http_api import handler_for
from medbatch.workbench import Workbench


def rows(lot, source):
    return [dict(row, lot=lot) for row in source]


class TestPartialSettlement(unittest.TestCase):
    def setUp(self):
        self.workbench = Workbench(":memory:")
        self.addCleanup(self.workbench.close)
        self.workbench.configure(
            "LOT-H3", ("A", "B"), 9, 2, settlement="partial"
        )
        self.workbench.ingest(rows("LOT-H3", EARLY))

    def close(self):
        return self.workbench.close_lot("LOT-H3")

    def test_first_close_issues_partial_claim_and_persists_wait(self):
        closed = self.close()
        claim = closed["claim"]
        self.assertEqual(claim["kind"], "partial")
        self.assertEqual(claim["amount"], "24")
        self.assertEqual(claim["relation"], "awaiting-B")
        self.assertEqual(claim["accepted_targets"], ["A"])
        self.assertEqual(claim["scope"]["vessels"], ["A"])
        self.assertEqual(claim["scope"]["keys"], ["a-1", "a-2"])
        self.assertEqual(claim["recipe_version"], 9)
        record = closed["closure"]
        self.assertEqual(record["status"], "waiting")
        self.assertFalse(record["closed"])
        self.assertEqual(record["waiting_for"], ["B"])
        self.assertEqual(record["settlement"], "partial")
        self.assertEqual(record["recipe_version"], 9)
        self.assertEqual(record["observed_keys"], ["a-1", "a-2", "b-1"])
        self.assertEqual(record["claims"], [claim["claim_id"]])
        report = self.workbench.report("LOT-H3").payload()
        self.assertEqual(report["calibrated_solute"], "24")
        self.assertFalse(report["whole_lot"])

    def test_reclose_before_supplement_does_not_duplicate_claim(self):
        first = self.close()
        second = self.close()
        self.assertIsNone(second["claim"])
        self.assertEqual(second["plan"]["action"], "wait")
        self.assertEqual(len(self.workbench.claims("LOT-H3")), 1)
        self.assertEqual(
            second["closure"]["claims"], first["closure"]["claims"]
        )

    def test_partial_claim_rejects_wrong_targets_and_stale_recipe(self):
        claim_id = self.close()["claim"]["claim_id"]
        with self.assertRaisesRegex(ValueError, "material-identity-mismatch"):
            self.workbench.release(claim_id, "B", 9)
        with self.assertRaisesRegex(ValueError, "material-identity-mismatch"):
            self.workbench.release(claim_id, "whole", 9)
        with self.assertRaisesRegex(ValueError, "recipe-version-mismatch"):
            self.workbench.release(claim_id, "A", 8)
        self.assertEqual(
            self.workbench.store.claim(claim_id).status, "open"
        )

    def test_close_and_report_do_not_consume_claim(self):
        claim_id = self.close()["claim"]["claim_id"]
        self.workbench.report("LOT-H3")
        self.close()
        self.assertEqual(
            self.workbench.store.claim(claim_id).status, "open"
        )

    def test_supplement_issues_non_overlapping_b_claim(self):
        a_claim = self.close()["claim"]
        self.workbench.release(a_claim["claim_id"], "A", 9)
        self.workbench.ingest(rows("LOT-H3", SUPPLEMENT))
        settled = self.close()
        b_claim = settled["claim"]
        self.assertEqual(b_claim["kind"], "supplement")
        self.assertEqual(b_claim["amount"], "18")
        self.assertEqual(b_claim["relation"], "supplement")
        self.assertEqual(b_claim["accepted_targets"], ["B"])
        self.assertEqual(b_claim["scope"]["vessels"], ["B"])
        self.assertEqual(b_claim["scope"]["keys"], ["b-1", "b-2"])
        reread = self.workbench.store.claim(a_claim["claim_id"])
        self.assertEqual(reread.amount, Decimal(24))
        self.assertEqual(reread.status, "released")
        self.assertEqual(reread.scope["keys"], ["a-1", "a-2"])
        self.assertFalse(
            set(a_claim["scope"]["keys"]) & set(b_claim["scope"]["keys"])
        )
        self.assertEqual(settled["closure"]["status"], "closed")
        self.assertEqual(settled["closure"]["waiting_for"], [])
        self.assertEqual(len(settled["closure"]["claims"]), 2)
        with self.assertRaisesRegex(ValueError, "material-identity-mismatch"):
            self.workbench.release(b_claim["claim_id"], "A", 9)
        delivered = self.workbench.release(b_claim["claim_id"], "B", 9)
        self.assertEqual(delivered["receipt"]["amount"], "18")
        view = self.workbench.lot_view("LOT-H3")
        self.assertEqual(view["receipt_total"], "42")
        self.assertTrue(self.workbench.audit("LOT-H3")["valid"])

    def test_supplement_does_not_rewrite_receipt_or_reissue_a_scope(self):
        a_claim = self.close()["claim"]
        delivered = self.workbench.release(a_claim["claim_id"], "A", 9)
        receipt_id = delivered["receipt"]["receipt_id"]
        self.workbench.ingest(rows("LOT-H3", SUPPLEMENT))
        self.close()
        receipts = self.workbench.store.receipts("LOT-H3")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0].receipt_id, receipt_id)
        self.assertEqual(receipts[0].amount, Decimal(24))
        claims = self.workbench.claims("LOT-H3")
        self.assertEqual(len(claims), 2)
        a_scopes = [
            row for row in claims if "a-1" in row["scope"]["keys"]
        ]
        self.assertEqual(len(a_scopes), 1)
        self.assertEqual(a_scopes[0]["claim_id"], a_claim["claim_id"])

    def test_reclose_after_completion_is_idempotent(self):
        self.close()
        self.workbench.ingest(rows("LOT-H3", SUPPLEMENT))
        self.close()
        again = self.close()
        self.assertIsNone(again["claim"])
        self.assertEqual(again["plan"]["action"], "complete")
        self.assertEqual(len(self.workbench.claims("LOT-H3")), 2)

    def test_state_survives_reopen(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/custody.db"
            with Workbench(path) as workbench:
                workbench.configure(
                    "LOT-H3", ("A", "B"), 9, 2, settlement="partial"
                )
                workbench.ingest(rows("LOT-H3", EARLY))
                a_claim = workbench.close_lot("LOT-H3")["claim"]
                workbench.release(a_claim["claim_id"], "A", 9)
            with Workbench(path) as reopened:
                record = reopened.closure("LOT-H3")
                self.assertEqual(record["status"], "waiting")
                self.assertEqual(record["waiting_for"], ["B"])
                self.assertEqual(record["recipe_version"], 9)
                self.assertEqual(
                    record["observed_keys"], ["a-1", "a-2", "b-1"]
                )
                reread = reopened.store.claim(a_claim["claim_id"])
                self.assertEqual(reread.status, "released")
                self.assertEqual(reread.amount, Decimal(24))
                reopened.ingest(rows("LOT-H3", SUPPLEMENT))
                b_claim = reopened.close_lot("LOT-H3")["claim"]
                self.assertEqual(b_claim["amount"], "18")
                reopened.release(b_claim["claim_id"], "B", 9)
            with Workbench(path) as again:
                self.assertEqual(
                    again.closure("LOT-H3")["status"], "closed"
                )
                statuses = {
                    row["claim_id"]: row["status"]
                    for row in again.claims("LOT-H3")
                }
                self.assertEqual(
                    statuses,
                    {
                        a_claim["claim_id"]: "released",
                        b_claim["claim_id"]: "released",
                    },
                )
                self.assertEqual(
                    again.lot_view("LOT-H3")["receipt_total"], "42"
                )


class TestWholeSettlement(unittest.TestCase):
    def setUp(self):
        self.workbench = Workbench(":memory:")
        self.addCleanup(self.workbench.close)
        self.workbench.configure("LOT-H3", ("A", "B"), 9, 2)
        self.workbench.ingest(rows("LOT-H3", EARLY))

    def test_close_persists_waiting_relation_without_claim(self):
        closed = self.workbench.close_lot("LOT-H3")
        self.assertIsNone(closed["claim"])
        self.assertEqual(self.workbench.claims("LOT-H3"), [])
        record = closed["closure"]
        self.assertEqual(record["status"], "waiting")
        self.assertEqual(record["waiting_for"], ["B"])
        self.assertEqual(record["relation"], "awaiting-B")
        self.assertEqual(record["settlement"], "whole")
        self.assertEqual(record["recipe_version"], 9)
        self.assertEqual(record["observed_keys"], ["a-1", "a-2", "b-1"])

    def test_waiting_state_survives_reopen(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/custody.db"
            with Workbench(path) as workbench:
                workbench.configure("LOT-H3", ("A", "B"), 9, 2)
                workbench.ingest(rows("LOT-H3", EARLY))
                workbench.close_lot("LOT-H3")
            with Workbench(path) as reopened:
                record = reopened.closure("LOT-H3")
                self.assertEqual(record["status"], "waiting")
                self.assertEqual(record["waiting_for"], ["B"])
                self.assertEqual(record["recipe_version"], 9)
                self.assertEqual(
                    record["observed_keys"], ["a-1", "a-2", "b-1"]
                )
                self.assertEqual(reopened.claims("LOT-H3"), [])

    def test_release_before_supplement_is_rejected(self):
        self.workbench.close_lot("LOT-H3")
        with self.assertRaisesRegex(ValueError, "unknown claim"):
            self.workbench.release("0" * 64, "whole", 9)
        with self.assertRaisesRegex(ValueError, "unknown claim"):
            self.workbench.release("f" * 64, "A", 9)

    def test_supplement_replaces_wait_with_single_whole_claim(self):
        self.workbench.close_lot("LOT-H3")
        self.workbench.ingest(rows("LOT-H3", SUPPLEMENT))
        settled = self.workbench.close_lot("LOT-H3")
        claims = self.workbench.claims("LOT-H3")
        self.assertEqual(len(claims), 1)
        claim = settled["claim"]
        self.assertEqual(claim["kind"], "whole")
        self.assertEqual(claim["amount"], "42")
        self.assertEqual(claim["relation"], "complete")
        self.assertEqual(claim["accepted_targets"], ["whole"])
        self.assertEqual(claim["scope"]["vessels"], ["A", "B"])
        self.assertEqual(
            claim["scope"]["keys"], ["a-1", "a-2", "b-1", "b-2"]
        )
        self.assertEqual(settled["closure"]["status"], "closed")
        self.assertEqual(settled["closure"]["waiting_for"], [])

    def test_whole_claim_release_checks(self):
        self.workbench.ingest(rows("LOT-H3", SUPPLEMENT))
        claim_id = self.workbench.close_lot("LOT-H3")["claim"]["claim_id"]
        with self.assertRaisesRegex(ValueError, "material-identity-mismatch"):
            self.workbench.release(claim_id, "A", 9)
        with self.assertRaisesRegex(ValueError, "recipe-version-mismatch"):
            self.workbench.release(claim_id, "whole", 8)
        delivered = self.workbench.release(claim_id, "whole", 9)
        self.assertEqual(delivered["receipt"]["amount"], "42")
        with self.assertRaisesRegex(ValueError, "claim-already-released"):
            self.workbench.release(claim_id, "whole", 9)

    def test_released_state_survives_reopen(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/custody.db"
            with Workbench(path) as workbench:
                workbench.configure("LOT-H3", ("A", "B"), 9, 2)
                workbench.ingest(rows("LOT-H3", EARLY))
                workbench.ingest(rows("LOT-H3", SUPPLEMENT))
                claim = workbench.close_lot("LOT-H3")["claim"]
                workbench.release(claim["claim_id"], "whole", 9)
            with Workbench(path) as reopened:
                reread = reopened.store.claim(claim["claim_id"])
                self.assertEqual(reread.status, "released")
                self.assertEqual(reopened.closure("LOT-H3")["status"], "closed")
                self.assertEqual(
                    reopened.lot_view("LOT-H3")["receipt_total"], "42"
                )
                with self.assertRaisesRegex(
                    ValueError, "claim-already-released"
                ):
                    reopened.release(claim["claim_id"], "whole", 9)


class TestSettlementConfig(unittest.TestCase):
    def test_settlement_is_frozen_with_lot_config(self):
        with Workbench(":memory:") as workbench:
            workbench.configure(
                "LOT-H3", ("A", "B"), 9, 2, settlement="partial"
            )
            with self.assertRaisesRegex(ValueError, "frozen"):
                workbench.configure(
                    "LOT-H3", ("A", "B"), 9, 2, settlement="whole"
                )
            again = workbench.configure(
                "LOT-H3", ("A", "B"), 9, 2, settlement="partial"
            )
            self.assertEqual(again["settlement"], "partial")

    def test_invalid_settlement_is_rejected(self):
        with Workbench(":memory:") as workbench:
            with self.assertRaisesRegex(ValueError, "settlement"):
                workbench.configure(
                    "LOT-H3", ("A", "B"), 9, 2, settlement="split"
                )

    def test_legacy_database_gains_settlement_column(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/custody.db"
            connection = sqlite3.connect(path)
            connection.executescript(
                """
                CREATE TABLE lots (
                    lot TEXT PRIMARY KEY,
                    recipe_version INTEGER NOT NULL,
                    minimum_samples INTEGER NOT NULL,
                    expected_vessels TEXT NOT NULL
                );
                INSERT INTO lots VALUES('LOT-H3', 9, 2, '["A","B"]');
                """
            )
            connection.commit()
            connection.close()
            with Workbench(path) as workbench:
                config = workbench.configure("LOT-H3", ("A", "B"), 9, 2)
                self.assertEqual(config["settlement"], "whole")
                workbench.ingest(rows("LOT-H3", EARLY))
                closed = workbench.close_lot("LOT-H3")
                self.assertEqual(closed["closure"]["status"], "waiting")


class TestSettlementHttp(unittest.TestCase):
    def setUp(self):
        self.workbench = Workbench(":memory:")
        self.addCleanup(self.workbench.close)
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), handler_for(self.workbench)
        )
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(
            target=self.server.serve_forever, daemon=True
        ).start()
        self.port = self.server.server_address[1]

    def request(self, method, path, payload=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.port, timeout=5
        )
        body = None if payload is None else json.dumps(payload)
        connection.request(
            method, path, body=body,
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        data = json.loads(response.read() or b"{}")
        connection.close()
        return response.status, data

    def test_partial_strategy_over_http(self):
        status, lot = self.request("POST", "/v1/lots", {
            "lot": "LOT-H3", "expected_vessels": ["A", "B"],
            "recipe_version": 9, "minimum_samples": 2,
            "settlement": "partial",
        })
        self.assertEqual(status, 200)
        self.assertEqual(lot["settlement"], "partial")
        status, _ = self.request(
            "POST", "/v1/observations",
            {"observations": rows("LOT-H3", EARLY)},
        )
        self.assertEqual(status, 200)
        status, closed = self.request(
            "POST", "/v1/close", {"lot": "LOT-H3"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(closed["claim"]["kind"], "partial")
        self.assertEqual(closed["claim"]["amount"], "24")
        status, record = self.request("GET", "/v1/closure?lot=LOT-H3")
        self.assertEqual(record["closure"]["waiting_for"], ["B"])
        claim_id = closed["claim"]["claim_id"]
        status, error = self.request("POST", "/v1/release", {
            "claim_id": claim_id, "target_lot": "B", "recipe_version": 9,
        })
        self.assertEqual(status, 400)
        self.assertIn("material-identity-mismatch", error["error"])
        status, error = self.request("POST", "/v1/release", {
            "claim_id": claim_id, "target_lot": "A", "recipe_version": 8,
        })
        self.assertEqual(status, 400)
        self.assertIn("recipe-version-mismatch", error["error"])
        status, delivered = self.request("POST", "/v1/release", {
            "claim_id": claim_id, "target_lot": "A", "recipe_version": 9,
        })
        self.assertEqual(status, 200)
        self.assertEqual(delivered["receipt"]["amount"], "24")
        status, error = self.request("POST", "/v1/release", {
            "claim_id": claim_id, "target_lot": "A", "recipe_version": 9,
        })
        self.assertEqual(status, 400)
        self.assertIn("claim-already-released", error["error"])
        self.request(
            "POST", "/v1/observations",
            {"observations": rows("LOT-H3", SUPPLEMENT)},
        )
        status, settled = self.request(
            "POST", "/v1/close", {"lot": "LOT-H3"}
        )
        self.assertEqual(settled["claim"]["kind"], "supplement")
        self.assertEqual(settled["claim"]["amount"], "18")
        status, record = self.request("GET", "/v1/closure?lot=LOT-H3")
        self.assertEqual(record["closure"]["status"], "closed")
        b_id = settled["claim"]["claim_id"]
        status, delivered = self.request("POST", "/v1/release", {
            "claim_id": b_id, "target_lot": "B", "recipe_version": 9,
        })
        self.assertEqual(delivered["receipt"]["amount"], "18")
        status, audit = self.request("GET", "/v1/audit?lot=LOT-H3")
        self.assertTrue(audit["valid"])
        status, snapshot = self.request("GET", "/v1/snapshot?lot=LOT-H3")
        self.assertEqual(snapshot["closure"]["status"], "closed")
        self.assertEqual(len(snapshot["claims"]), 2)
        self.assertEqual(len(snapshot["receipts"]), 2)

    def test_whole_strategy_waits_over_http(self):
        status, lot = self.request("POST", "/v1/lots", {
            "lot": "LOT-H3", "expected_vessels": ["A", "B"],
            "recipe_version": 9, "minimum_samples": 2,
        })
        self.assertEqual(status, 200)
        self.assertEqual(lot["settlement"], "whole")
        self.request(
            "POST", "/v1/observations",
            {"observations": rows("LOT-H3", EARLY)},
        )
        status, closed = self.request(
            "POST", "/v1/close", {"lot": "LOT-H3"}
        )
        self.assertIsNone(closed["claim"])
        status, record = self.request("GET", "/v1/closure?lot=LOT-H3")
        self.assertEqual(record["closure"]["status"], "waiting")
        self.assertEqual(record["closure"]["waiting_for"], ["B"])
        status, error = self.request("POST", "/v1/release", {
            "claim_id": "0" * 64, "target_lot": "whole",
            "recipe_version": 9,
        })
        self.assertEqual(status, 400)
        self.assertIn("unknown claim", error["error"])
        self.request(
            "POST", "/v1/observations",
            {"observations": rows("LOT-H3", SUPPLEMENT)},
        )
        status, settled = self.request(
            "POST", "/v1/close", {"lot": "LOT-H3"}
        )
        self.assertEqual(settled["claim"]["kind"], "whole")
        self.assertEqual(settled["claim"]["amount"], "42")
        status, record = self.request("GET", "/v1/closure?lot=LOT-H3")
        self.assertEqual(record["closure"]["status"], "closed")
