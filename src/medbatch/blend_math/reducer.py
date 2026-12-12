"""Order-independent weighted solute reduction."""
from ..lot_intake import LotError
from ..vessel_evidence import calibration_gate, vessel_key_map, vessel_snapshots
from .contracts import BlendReport
from .fingerprint import report_digest


def _recipe_of(observations):
    versions = {row.recipe_version for row in observations}
    if len(versions) > 1:
        raise LotError("observations contain multiple recipe versions")
    return next(iter(versions), None)


def reduce_observations(
    lot,
    observations,
    expected_vessels,
    recipe_version,
    minimum_samples=2,
):
    expected = tuple(sorted({str(item).upper() for item in expected_vessels}))
    if not expected:
        raise LotError("expected vessels cannot be empty")
    if not isinstance(minimum_samples, int) or isinstance(minimum_samples, bool):
        raise LotError("minimum samples must be an integer")
    if minimum_samples < 1:
        raise LotError("minimum samples must be positive")
    observed_recipe = _recipe_of(observations)
    if observed_recipe is not None and observed_recipe != int(recipe_version):
        raise LotError("observations belong to another recipe version")
    unexpected = tuple(
        sorted({row.vessel for row in observations}.difference(expected))
    )
    if unexpected:
        raise LotError("unexpected vessel: " + ",".join(unexpected))
    snapshots = vessel_snapshots(observations, minimum_samples)
    gate = calibration_gate(snapshots, expected, minimum_samples)
    isolated = tuple(
        sorted(
            row.payload()
            for row in getattr(observations, "isolated", ())
        )
    )
    observed_keys = tuple(sorted(row.key for row in observations))
    digest = report_digest(
        lot, int(recipe_version), snapshots, observed_keys, isolated
    )
    return BlendReport(
        lot=lot,
        recipe_version=int(recipe_version),
        minimum_samples=minimum_samples,
        snapshots=tuple(
            sorted(snapshots, key=lambda row: row.label)
        ),
        calibrated=gate.calibrated,
        pending=gate.pending,
        isolated=isolated,
        observed_keys=observed_keys,
        vessel_keys=vessel_key_map(observations),
        digest=digest,
    )


def reduce_intake(intake, lot, expected_vessels, recipe_version, minimum_samples=2):
    report = reduce_observations(
        lot,
        intake.observations,
        expected_vessels,
        recipe_version,
        minimum_samples,
    )
    isolated = tuple(
        sorted(row.payload() for row in intake.isolated)
    )
    if isolated != report.isolated:
        digest = report_digest(
            lot, report.recipe_version, report.snapshots,
            report.observed_keys, isolated,
        )
        return BlendReport(
            report.lot,
            report.recipe_version,
            report.minimum_samples,
            report.snapshots,
            report.calibrated,
            report.pending,
            isolated,
            report.observed_keys,
            report.vessel_keys,
            digest,
        )
    return report


def partition_equal(rows, partitions, lot, vessels, version, minimum=2):
    complete = reduce_intake(
        rows, lot, vessels, version, minimum
    ).payload()
    merged = []
    for part in partitions:
        merged.extend(part)
    replay = reduce_intake(
        merged, lot, vessels, version, minimum
    ).payload()
    return complete == replay

