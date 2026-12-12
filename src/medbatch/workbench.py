"""Application service joining intake, evidence, closure, and custody."""
from decimal import Decimal

from .batch_closure import close_lot
from .blend_math import reduce_intake
from .custody_ledger import CustodyStore
from .lot_intake import IntakeResult, Observation, merge_persisted, normalize_rows
from .reconciliation import checkpoint, lot_view, reconcile
from .release_gate import release_material


class Workbench:
    def __init__(self, path=":memory:"):
        self.store = CustodyStore(path)

    def close(self):
        self.store.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def configure(
        self,
        lot,
        expected_vessels,
        recipe_version=9,
        minimum_samples=2,
        settlement="whole",
    ):
        return self.store.configure(
            lot, recipe_version, minimum_samples, expected_vessels, settlement
        )

    def ingest(self, rows):
        if not rows:
            return {"stored": 0, "accepted": 0, "duplicates": 0, "isolated": []}
        lot = rows[0].get("lot") if isinstance(rows[0], dict) else None
        if not lot:
            raise ValueError("observations require a lot")
        config = self.store.lot_config(lot)
        intake = normalize_rows(
            rows,
            lot=lot,
            recipe_version=config["recipe_version"],
        )
        durable = self.store.observations(lot)
        merged = merge_persisted(durable, [row.raw for row in intake.observations])
        stored = self.store.put_observations(
            [row.payload() for row in merged.observations]
        )
        return {
            "stored": stored,
            "accepted": len(merged.observations),
            "duplicates": intake.duplicate_count + merged.duplicate_count,
            "isolated": [
                row.payload()
                for row in (*intake.isolated, *merged.isolated)
            ],
        }

    def report(self, lot):
        config = self.store.lot_config(lot)
        raw_rows = self.store.observations(lot)
        observations = tuple(
            Observation(
                key=row["key"],
                lot=row["lot"],
                vessel=row["vessel"],
                volume=Decimal(row["volume"]),
                concentration=Decimal(row["concentration"]),
                revision=int(row["revision"]),
                recipe_version=int(row["recipe_version"]),
                raw=row,
            )
            for row in raw_rows
        )
        intake = IntakeResult(observations, (), 0)
        return reduce_intake(
            intake,
            lot,
            config["expected_vessels"],
            config["recipe_version"],
            config["minimum_samples"],
        )

    def close_lot(self, lot):
        report = self.report(lot)
        return close_lot(self.store, lot, report)

    def closure(self, lot):
        return self.store.closure(lot)

    def release(self, claim_id, target_lot, recipe_version):
        return release_material(
            self.store, claim_id, target_lot, int(recipe_version)
        )

    def claims(self, lot=None):
        return [row.payload() for row in self.store.claims(lot)]

    def audit(self, lot):
        report = self.report(lot)
        return reconcile(self.store, lot, report).payload()

    def snapshot(self, lot):
        return checkpoint(self.store, lot, self.report(lot))

    def lot_view(self, lot):
        return lot_view(self.store, lot)

    def counts(self, lot):
        return {
            "observations": len(self.store.observations(lot)),
            "claims": len(self.store.claims(lot)),
            "receipts": len(self.store.receipts(lot)),
        }

