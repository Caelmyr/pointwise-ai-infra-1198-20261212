"""Stable fingerprints for reports and observation sets."""
from hashlib import sha256
import json


def compact_digest(value):
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def observation_digest(observations):
    rows = []
    for row in sorted(observations, key=lambda item: item.key):
        rows.append([
            row.key,
            row.vessel,
            str(row.volume),
            str(row.concentration),
            row.revision,
            row.recipe_version,
        ])
    return compact_digest(rows)


def report_digest(lot, recipe_version, snapshots, observed_keys, isolated):
    value = {
        "lot": lot,
        "recipe_version": recipe_version,
        "vessels": {
            row.label: [
                row.samples,
                str(row.volume),
                str(row.solute),
                row.calibrated,
            ]
            for row in snapshots
        },
        "observed_keys": list(observed_keys),
        "isolated": list(isolated),
    }
    return compact_digest(value)

