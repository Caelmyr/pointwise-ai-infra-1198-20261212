"""Build deterministic per-vessel summaries from normalized rows."""
from decimal import Decimal

from ..lot_intake import Observation, wire_number
from .contracts import VesselSnapshot
from .gate import calibrate


def _observation(row):
    if isinstance(row, Observation):
        return row
    raise TypeError("vessel summaries require normalized observations")


def vessel_snapshots(observations, minimum=2):
    if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 1:
        raise ValueError("minimum samples must be positive")
    buckets = {}
    for raw in observations:
        row = _observation(raw)
        buckets.setdefault(row.vessel, []).append(row)
    snapshots = []
    for label in sorted(buckets):
        rows = sorted(buckets[label], key=lambda item: item.key)
        volume = sum((row.volume for row in rows), Decimal(0))
        solute = sum((row.solute for row in rows), Decimal(0))
        calibrated, _ = calibrate(label, len(rows), minimum)
        snapshots.append(
            VesselSnapshot(label, len(rows), volume, solute, calibrated)
        )
    return tuple(snapshots)


def snapshot_map(observations, minimum=2):
    return {
        row.label: row.payload()
        for row in vessel_snapshots(observations, minimum)
    }


def calibrated_solute(snapshots):
    return sum(
        (row.solute for row in snapshots if row.calibrated),
        Decimal(0),
    )


def calibrated_volume(snapshots):
    return sum(
        (row.volume for row in snapshots if row.calibrated),
        Decimal(0),
    )


def vessel_digest_rows(observations):
    rows = []
    for row in sorted(observations, key=lambda item: (item.vessel, item.key)):
        rows.append([
            row.vessel,
            row.key,
            wire_number(row.volume),
            wire_number(row.concentration),
            row.revision,
        ])
    return rows


def vessel_status_rows(snapshots, expected_vessels, minimum):
    by_label = {row.label: row for row in snapshots}
    rows = []
    for label in sorted({str(item).upper() for item in expected_vessels}):
        snapshot = by_label.get(label)
        if snapshot is None:
            rows.append({
                "vessel": label,
                "samples": 0,
                "calibrated": False,
                "sample_gap": minimum,
                "volume": "0",
                "solute": "0",
            })
            continue
        rows.append({"vessel": label, **snapshot.payload()})
    return tuple(rows)


def coverage(snapshots, expected_vessels, minimum):
    expected = tuple(sorted({str(item).upper() for item in expected_vessels}))
    by_label = {row.label: row for row in snapshots}
    present = tuple(label for label in expected if label in by_label)
    calibrated = tuple(
        label for label in expected
        if label in by_label and by_label[label].calibrated
    )
    return {
        "expected": list(expected),
        "present": list(present),
        "calibrated": list(calibrated),
        "missing": [label for label in expected if label not in by_label],
        "pending": [label for label in expected if label not in calibrated],
        "calibration_ratio": f"{len(calibrated)}/{len(expected)}",
        "minimum_samples": minimum,
    }


def sample_order(observations):
    return tuple(
        sorted(
            ((row.vessel, row.key, row.revision) for row in observations),
            key=lambda item: (item[0], item[1], item[2]),
        )
    )


def vessel_key_map(observations):
    grouped = {}
    for row in observations:
        row = _observation(row)
        grouped.setdefault(row.vessel, set()).add(row.key)
    return {
        label: tuple(sorted(keys))
        for label, keys in sorted(grouped.items())
    }

