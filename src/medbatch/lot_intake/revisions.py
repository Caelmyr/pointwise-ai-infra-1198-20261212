"""Revision selection for repeated observation identities."""
import json

from .contracts import Isolation, LotError, observation_from_row


def canonical_raw(row):
    return json.dumps(
        {key: value for key, value in row.items() if key != "revision"},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def choose_revision(candidates):
    ordered = sorted(candidates, key=lambda item: (item.revision, item.key))
    newest = ordered[-1]
    newest_content = canonical_raw(newest.raw)
    conflicting = [
        row for row in ordered
        if row.revision == newest.revision and canonical_raw(row.raw) != newest_content
    ]
    if conflicting:
        raise LotError(
            f"conflicting observation {newest.key} revision {newest.revision}"
        )
    isolated = [
        Isolation(row.key, row.vessel, "older-revision")
        for row in ordered[:-1]
        if row.revision < newest.revision
    ]
    duplicates = sum(
        1 for row in ordered[:-1]
        if row.revision == newest.revision
        and canonical_raw(row.raw) == newest_content
    )
    return newest, isolated, duplicates


def collapse_revisions(rows):
    grouped = {}
    isolated = []
    for raw in rows:
        observation = observation_from_row(raw)
        if not observation.raw["valid"]:
            isolated.append(Isolation(observation.key, observation.vessel, "masked"))
            continue
        grouped.setdefault(observation.key, []).append(observation)
    selected = []
    duplicates = 0
    for key in sorted(grouped):
        winner, replaced, repeated = choose_revision(grouped[key])
        selected.append(winner)
        isolated.extend(replaced)
        duplicates += repeated
    return tuple(selected), tuple(isolated), duplicates

