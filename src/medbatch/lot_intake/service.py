"""Normalize observation batches without relying on arrival order."""
from .contracts import IntakeResult, Isolation, LotError, observation_from_row
from .revisions import collapse_revisions


def normalize_rows(rows, lot=None, recipe_version=None):
    if not isinstance(rows, (list, tuple)):
        raise LotError("observations must be a list")
    if lot is not None:
        for row in rows:
            if not isinstance(row, dict):
                raise LotError("observation must be an object")
            if str(row.get("lot", "")).strip() != str(lot).strip():
                raise LotError("observation belongs to another lot")
    if recipe_version is not None:
        for row in rows:
            if not isinstance(row, dict):
                raise LotError("observation must be an object")
            try:
                current = int(row.get("recipe_version"))
            except (TypeError, ValueError):
                raise LotError("recipe_version must be an integer") from None
            if current != int(recipe_version):
                raise LotError("observation belongs to another recipe version")
    selected, isolated, duplicates = collapse_revisions(rows)
    return IntakeResult(selected, isolated, duplicates)


def merge_persisted(existing_rows, incoming_rows):
    """Combine durable and newly arriving rows before revision selection."""
    combined = {}
    for raw in [*existing_rows, *incoming_rows]:
        observation = observation_from_row(raw)
        combined.setdefault(observation.key, []).append(observation)
    selected = []
    isolated = []
    duplicates = 0
    for key in sorted(combined):
        candidates = combined[key]
        valid = [row for row in candidates if row.raw["valid"]]
        isolated.extend(
            Isolation(row.key, row.vessel, "masked")
            for row in candidates if not row.raw["valid"]
        )
        if not valid:
            continue
        ordered = sorted(valid, key=lambda item: item.revision)
        newest = ordered[-1]
        content = {k: v for k, v in newest.raw.items() if k != "revision"}
        for row in ordered[:-1]:
            prior = {k: v for k, v in row.raw.items() if k != "revision"}
            if row.revision < newest.revision:
                isolated.append(Isolation(row.key, row.vessel, "older-revision"))
            elif prior == content:
                duplicates += 1
            else:
                raise LotError(
                    f"conflicting observation {key} revision {row.revision}"
                )
        selected.append(newest)
    return IntakeResult(tuple(selected), tuple(isolated), duplicates)


def revision_map(rows):
    result = {}
    for raw in rows:
        observation = observation_from_row(raw)
        prior = result.get(observation.key)
        if prior is None or observation.revision > prior.revision:
            result[observation.key] = observation
    return {key: row.payload() for key, row in sorted(result.items())}


def vessel_labels(observations):
    labels = set()
    for row in observations:
        if isinstance(row, dict):
            labels.add(str(row.get("vessel", "")).strip().upper())
        else:
            labels.add(row.vessel)
    labels.discard("")
    return tuple(sorted(labels))

