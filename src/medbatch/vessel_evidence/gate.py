"""Calibration thresholds and evidence gaps for each extraction vessel."""
from .contracts import CalibrationGate


def calibrate(label, samples, minimum):
    if not isinstance(samples, int) or isinstance(samples, bool):
        raise ValueError("sample count must be an integer")
    if samples < 0:
        raise ValueError("sample count cannot be negative")
    if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 1:
        raise ValueError("sample threshold must be positive")
    return samples >= minimum, max(0, minimum - samples)


def calibration_gate(snapshots, expected_vessels, minimum):
    expected = tuple(sorted({str(item).upper() for item in expected_vessels}))
    if not expected:
        raise ValueError("at least one vessel is required")
    by_label = {row.label: row for row in snapshots}
    calibrated = tuple(
        label for label in expected
        if label in by_label and by_label[label].calibrated
    )
    pending = tuple(label for label in expected if label not in calibrated)
    return CalibrationGate(minimum, calibrated, pending)


def evidence_gap(snapshots, expected_vessels, minimum):
    gate = calibration_gate(snapshots, expected_vessels, minimum)
    by_label = {row.label: row for row in snapshots}
    gaps = []
    for label in gate.pending:
        have = by_label[label].samples if label in by_label else 0
        gaps.append({
            "vessel": label,
            "have": have,
            "need": max(0, minimum - have),
        })
    return tuple(gaps)


def can_use_vessel(snapshot, minimum):
    calibrated, _ = calibrate(snapshot.label, snapshot.samples, minimum)
    return snapshot.calibrated == calibrated


def gate_digest_payload(gate):
    return {
        "expected_sample_count": gate.expected_sample_count,
        "calibrated": list(gate.calibrated),
        "pending": list(gate.pending),
    }

