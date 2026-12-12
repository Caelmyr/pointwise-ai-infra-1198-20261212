"""Representative lot walkthrough, replay checks, and bounded benchmark."""
from time import perf_counter
import tracemalloc

from .blend_math import reduce_intake
from .lot_intake import normalize_rows


EARLY = (
    {"key": "a-1", "lot": "LOT-H3", "vessel": "A", "volume": "10",
     "concentration": "0.8", "revision": 1, "recipe_version": 9},
    {"key": "a-2", "lot": "LOT-H3", "vessel": "A", "volume": "20",
     "concentration": "0.8", "revision": 1, "recipe_version": 9},
    {"key": "a-1", "lot": "LOT-H3", "vessel": "A", "volume": "10",
     "concentration": "0.8", "revision": 1, "recipe_version": 9},
    {"key": "b-1", "lot": "LOT-H3", "vessel": "B", "volume": "30",
     "concentration": "0.6", "revision": 1, "recipe_version": 9},
    {"key": "pad", "lot": "LOT-H3", "vessel": "B", "volume": "999",
     "concentration": "9", "valid": False, "revision": 1,
     "recipe_version": 9},
)
SUPPLEMENT = (
    {"key": "b-2", "lot": "LOT-H3", "vessel": "B", "volume": "0",
     "concentration": "0.6", "revision": 1, "recipe_version": 9},
)


def sample(workbench):
    configured = workbench.configure("LOT-H3", ("A", "B"), 9, 2)
    early_ingest = workbench.ingest([dict(row) for row in EARLY])
    early_report = workbench.report("LOT-H3").payload()
    waiting = workbench.close_lot("LOT-H3")
    supplement = workbench.ingest([dict(row) for row in SUPPLEMENT])
    complete_report = workbench.report("LOT-H3").payload()
    settled = workbench.close_lot("LOT-H3")
    claim_id = settled["claim"]["claim_id"]
    delivered = workbench.release(claim_id, "whole", 9)
    return {
        "configured": configured,
        "early_ingest": early_ingest,
        "early_report": early_report,
        "waiting": waiting,
        "supplement": supplement,
        "complete_report": complete_report,
        "settled": settled,
        "delivered": delivered,
        "audit": workbench.audit("LOT-H3"),
        "lot": workbench.lot_view("LOT-H3"),
    }


def generated_rows(count, seed):
    from random import Random
    rng = Random(seed)
    rows = []
    for index in range(count):
        rows.append({
            "key": f"g-{index:05d}",
            "lot": "BENCH",
            "vessel": f"V{index % 4}",
            "volume": str(rng.randrange(0, 500)),
            "concentration": f"0.{rng.randrange(1, 10)}",
            "revision": 1,
            "recipe_version": 9,
        })
    return rows


def fuzz(count, turns, seed):
    from random import Random
    rows = generated_rows(count, seed)
    baseline = reduce_intake(
        normalize_rows(rows, "BENCH", 9),
        "BENCH", ("V0", "V1", "V2", "V3"), 9, 2,
    ).payload()
    rng = Random(seed)
    for _ in range(turns):
        shuffled = [dict(row) for row in rows]
        rng.shuffle(shuffled)
        replay = shuffled + shuffled[::max(1, count // 7)]
        report = reduce_intake(
            normalize_rows(replay, "BENCH", 9),
            "BENCH", ("V0", "V1", "V2", "V3"), 9, 2,
        ).payload()
        if report != baseline:
            raise AssertionError("partition or replay changed the blend report")
    return {
        "observations": count,
        "turns": turns,
        "stable": True,
        "digest": baseline["digest"],
    }


def benchmark(count, runs):
    from random import Random
    rows = generated_rows(count, 29)
    rng = Random(29)
    tracemalloc.start()
    started = perf_counter()
    digests = []
    for _ in range(runs):
        replay = [dict(row) for row in rows]
        rng.shuffle(replay)
        digests.append(
            reduce_intake(
                normalize_rows(replay, "BENCH", 9),
                "BENCH", ("V0", "V1", "V2", "V3"), 9, 2,
            ).payload()["digest"]
        )
    elapsed = perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if len(set(digests)) != 1:
        raise AssertionError("benchmark report was not deterministic")
    return {
        "observations": count,
        "runs": runs,
        "seconds": round(elapsed, 6),
        "observations_per_second": round(
            count * runs / max(elapsed, 1e-9), 2
        ),
        "peak_bytes": peak,
    }

