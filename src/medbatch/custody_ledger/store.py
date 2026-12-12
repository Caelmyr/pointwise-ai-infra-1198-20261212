"""SQLite custody store for observations, release claims, and receipts."""
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .contracts import (
    ClaimRecord,
    LedgerError,
    ReceiptRecord,
    decode_scope,
    encode_scope,
    encoded_targets,
)


SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS lots (
    lot TEXT PRIMARY KEY,
    recipe_version INTEGER NOT NULL,
    minimum_samples INTEGER NOT NULL,
    expected_vessels TEXT NOT NULL,
    settlement TEXT NOT NULL DEFAULT 'whole'
);
CREATE TABLE IF NOT EXISTS observations (
    lot TEXT NOT NULL,
    key TEXT NOT NULL,
    payload TEXT NOT NULL,
    revision INTEGER NOT NULL,
    PRIMARY KEY(lot, key)
);
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    lot TEXT NOT NULL,
    kind TEXT NOT NULL,
    amount TEXT NOT NULL,
    relation TEXT NOT NULL,
    scope TEXT NOT NULL,
    recipe_version INTEGER NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipts (
    receipt_id TEXT PRIMARY KEY,
    claim_id TEXT UNIQUE NOT NULL,
    lot TEXT NOT NULL,
    target_lot TEXT NOT NULL,
    amount TEXT NOT NULL,
    recipe_version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS closures (
    lot TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
"""

SETTLEMENTS = ("whole", "partial")


def normalize_settlement(value):
    text = str(value).strip().lower()
    if text not in SETTLEMENTS:
        raise LedgerError("settlement must be 'whole' or 'partial'")
    return text


class CustodyStore:
    def __init__(self, path=":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)
        self._migrate()

    def _migrate(self):
        columns = {
            row["name"]
            for row in self.connection.execute("PRAGMA table_info(lots)")
        }
        if "settlement" not in columns:
            with self.connection:
                self.connection.execute(
                    "ALTER TABLE lots "
                    "ADD COLUMN settlement TEXT NOT NULL DEFAULT 'whole'"
                )

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def configure(
        self,
        lot,
        recipe_version,
        minimum_samples,
        expected_vessels,
        settlement="whole",
    ):
        settlement = normalize_settlement(settlement)
        expected = sorted({str(item).upper() for item in expected_vessels})
        if not expected:
            raise LedgerError("expected vessels cannot be empty")
        if int(minimum_samples) < 1:
            raise LedgerError("minimum samples must be positive")
        encoded = json.dumps(expected, separators=(",", ":"))
        with self.connection:
            prior = self.connection.execute(
                "SELECT * FROM lots WHERE lot=?", (lot,)
            ).fetchone()
            if prior is not None:
                same = (
                    prior["recipe_version"] == int(recipe_version)
                    and prior["minimum_samples"] == int(minimum_samples)
                    and prior["expected_vessels"] == encoded
                    and prior["settlement"] == settlement
                )
                if not same:
                    raise LedgerError("lot configuration is already frozen")
            else:
                self.connection.execute(
                    "INSERT INTO lots VALUES(?,?,?,?,?)",
                    (
                        lot, int(recipe_version), int(minimum_samples),
                        encoded, settlement,
                    ),
                )
        return self.lot_config(lot)

    def lot_config(self, lot):
        row = self.connection.execute(
            "SELECT * FROM lots WHERE lot=?", (lot,)
        ).fetchone()
        if row is None:
            raise LedgerError("unknown lot")
        return {
            "lot": row["lot"],
            "recipe_version": row["recipe_version"],
            "minimum_samples": row["minimum_samples"],
            "expected_vessels": json.loads(row["expected_vessels"]),
            "settlement": row["settlement"],
        }

    def lot_settlement(self, lot, default="whole"):
        row = self.connection.execute(
            "SELECT settlement FROM lots WHERE lot=?", (lot,)
        ).fetchone()
        return default if row is None else row["settlement"]

    def lots(self):
        return [
            {
                "lot": row["lot"],
                "recipe_version": row["recipe_version"],
                "minimum_samples": row["minimum_samples"],
                "expected_vessels": json.loads(row["expected_vessels"]),
                "settlement": row["settlement"],
            }
            for row in self.connection.execute(
                "SELECT * FROM lots ORDER BY lot"
            )
        ]

    def put_observations(self, observations):
        count = 0
        with self.connection:
            for payload in observations:
                key = payload["key"]
                lot = payload["lot"]
                revision = int(payload["revision"])
                normalized = dict(payload)
                normalized["valid"] = True
                normalized.pop("solute", None)
                encoded = json.dumps(
                    normalized, sort_keys=True, separators=(",", ":"),
                    ensure_ascii=False,
                )
                prior = self.connection.execute(
                    "SELECT payload,revision FROM observations WHERE lot=? AND key=?",
                    (lot, key),
                ).fetchone()
                if prior is None or revision > prior["revision"]:
                    self.connection.execute(
                        "INSERT OR REPLACE INTO observations VALUES(?,?,?,?)",
                        (lot, key, encoded, revision),
                    )
                    count += 1
                elif revision == prior["revision"]:
                    if encoded != prior["payload"]:
                        raise LedgerError(
                            f"conflicting observation {key} revision {revision}"
                        )
                else:
                    raise LedgerError(
                        f"older observation {key} revision {revision}"
                    )
        return count

    def observations(self, lot):
        rows = self.connection.execute(
            "SELECT payload FROM observations WHERE lot=? ORDER BY key", (lot,)
        )
        return [json.loads(row["payload"]) for row in rows]

    def issue_claim(self, lot, kind, amount, relation, scope, recipe_version):
        text = encode_scope(scope)
        identity = "\0".join(
            (lot, kind, str(amount), relation, text, str(recipe_version))
        )
        claim_id = sha256(identity.encode("utf-8")).hexdigest()
        with self.connection:
            prior = self.connection.execute(
                "SELECT * FROM claims WHERE claim_id=?", (claim_id,)
            ).fetchone()
            if prior is None:
                self.connection.execute(
                    "INSERT INTO claims VALUES(?,?,?,?,?,?,?,?)",
                    (
                        claim_id, lot, kind, str(amount), relation, text,
                        int(recipe_version), "open",
                    ),
                )
                prior = self.connection.execute(
                    "SELECT * FROM claims WHERE claim_id=?", (claim_id,)
                ).fetchone()
        return self._claim(prior)

    def claims(self, lot=None):
        query = "SELECT * FROM claims"
        args = ()
        if lot is not None:
            query += " WHERE lot=?"
            args = (lot,)
        query += " ORDER BY rowid"
        return [
            self._claim(row)
            for row in self.connection.execute(query, args)
        ]

    def claim(self, claim_id):
        row = self.connection.execute(
            "SELECT * FROM claims WHERE claim_id=?", (claim_id,)
        ).fetchone()
        if row is None:
            raise LedgerError("unknown claim")
        return self._claim(row)

    def consume(self, claim_id, target_lot, recipe_version):
        with self.connection:
            row = self.connection.execute(
                "SELECT * FROM claims WHERE claim_id=?", (claim_id,)
            ).fetchone()
            if row is None:
                raise LedgerError("unknown claim")
            if row["status"] != "open":
                raise LedgerError("claim already released")
            if int(row["recipe_version"]) != int(recipe_version):
                raise LedgerError("claim recipe version is stale")
            scope = decode_scope(row["scope"])
            if target_lot not in encoded_targets(scope):
                raise LedgerError("claim does not cover this material")
            receipt_id = sha256(
                f"{claim_id}\0{target_lot}\0{recipe_version}".encode("utf-8")
            ).hexdigest()
            changed = self.connection.execute(
                "UPDATE claims SET status='released' "
                "WHERE claim_id=? AND status='open'",
                (claim_id,),
            )
            if changed.rowcount != 1:
                raise LedgerError("claim already released")
            self.connection.execute(
                "INSERT INTO receipts VALUES(?,?,?,?,?,?)",
                (
                    receipt_id, claim_id, row["lot"], target_lot,
                    row["amount"], int(row["recipe_version"]),
                ),
            )
        return ReceiptRecord(
            receipt_id, claim_id, row["lot"], target_lot,
            Decimal(row["amount"]), int(row["recipe_version"]),
        )

    def receipts(self, lot=None):
        query = "SELECT * FROM receipts"
        args = ()
        if lot is not None:
            query += " WHERE lot=?"
            args = (lot,)
        return [
            ReceiptRecord(
                row["receipt_id"], row["claim_id"], row["lot"],
                row["target_lot"], Decimal(row["amount"]),
                int(row["recipe_version"]),
            )
            for row in self.connection.execute(query, args)
        ]

    def save_closure(self, lot, record):
        if not isinstance(record, dict):
            raise LedgerError("closure record must be an object")
        encoded = json.dumps(
            record, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        with self.connection:
            self.connection.execute(
                "INSERT INTO closures(lot, payload) VALUES(?,?) "
                "ON CONFLICT(lot) DO UPDATE SET payload=excluded.payload",
                (lot, encoded),
            )
        return record

    def closure(self, lot):
        row = self.connection.execute(
            "SELECT payload FROM closures WHERE lot=?", (lot,)
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["payload"])

    def closures(self):
        return [
            json.loads(row["payload"])
            for row in self.connection.execute(
                "SELECT payload FROM closures ORDER BY lot"
            )
        ]

    @staticmethod
    def _claim(row):
        return ClaimRecord(
            row["claim_id"], row["lot"], row["kind"], Decimal(row["amount"]),
            row["relation"], decode_scope(row["scope"]),
            int(row["recipe_version"]), row["status"],
        )

