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


def _rows(lot, rows):
    return [dict(row, lot=lot) for row in rows]


def _rejection(action):
    try:
        action()
    except Exception as error:  # noqa: BLE001 - demo records the contrast
        return str(error)
    return "not-rejected"


def whole_flow(workbench, lot="LOT-H3"):
    """Whole-lot strategy: persist the wait, then one whole-lot claim."""
    configured = workbench.configure(
        lot, ("A", "B"), 9, 2, settlement="whole"
    )
    early_ingest = workbench.ingest(_rows(lot, EARLY))
    early_report = workbench.report(lot).payload()
    waiting = workbench.close_lot(lot)
    premature_release = _rejection(
        lambda: workbench.release("0" * 64, "whole", 9)
    )
    supplement = workbench.ingest(_rows(lot, SUPPLEMENT))
    complete_report = workbench.report(lot).payload()
    settled = workbench.close_lot(lot)
    claim_id = settled["claim"]["claim_id"]
    rejections = {
        "premature_release": premature_release,
        "wrong_material": _rejection(
            lambda: workbench.release(claim_id, "A", 9)
        ),
        "stale_recipe": _rejection(
            lambda: workbench.release(claim_id, "whole", 8)
        ),
    }
    delivered = workbench.release(claim_id, "whole", 9)
    rejections["replay_release"] = _rejection(
        lambda: workbench.release(claim_id, "whole", 9)
    )
    return {
        "configured": configured,
        "early_ingest": early_ingest,
        "early_report": early_report,
        "waiting": waiting,
        "supplement": supplement,
        "complete_report": complete_report,
        "settled": settled,
        "delivered": delivered,
        "rejections": rejections,
        "audit": workbench.audit(lot),
        "lot": workbench.lot_view(lot),
    }


def partial_flow(workbench, lot="LOT-H3P"):
    """Partial strategy: calibrated vessel A settles before the supplement."""
    configured = workbench.configure(
        lot, ("A", "B"), 9, 2, settlement="partial"
    )
    early_ingest = workbench.ingest(_rows(lot, EARLY))
    early_report = workbench.report(lot).payload()
    first_close = workbench.close_lot(lot)
    a_claim = first_close["claim"]["claim_id"]
    rejections = {
        "wrong_vessel": _rejection(
            lambda: workbench.release(a_claim, "B", 9)
        ),
        "whole_target": _rejection(
            lambda: workbench.release(a_claim, "whole", 9)
        ),
        "stale_recipe": _rejection(
            lambda: workbench.release(a_claim, "A", 8)
        ),
    }
    a_delivered = workbench.release(a_claim, "A", 9)
    rejections["replay_a"] = _rejection(
        lambda: workbench.release(a_claim, "A", 9)
    )
    supplement = workbench.ingest(_rows(lot, SUPPLEMENT))
    complete_report = workbench.report(lot).payload()
    settled = workbench.close_lot(lot)
    b_claim = settled["claim"]["claim_id"]
    rejections["cross_vessel"] = _rejection(
        lambda: workbench.release(b_claim, "A", 9)
    )
    b_delivered = workbench.release(b_claim, "B", 9)
    return {
        "configured": configured,
        "early_ingest": early_ingest,
        "early_report": early_report,
        "first_close": first_close,
        "a_delivered": a_delivered,
        "supplement": supplement,
        "complete_report": complete_report,
        "settled": settled,
        "b_delivered": b_delivered,
        "rejections": rejections,
        "audit": workbench.audit(lot),
        "lot": workbench.lot_view(lot),
    }


def sample(workbench):
    whole = whole_flow(workbench)
    partial = partial_flow(workbench)
    return {
        "configured": whole["configured"],
        "early_ingest": whole["early_ingest"],
        "early_report": whole["early_report"],
        "waiting": whole["waiting"],
        "supplement": whole["supplement"],
        "complete_report": whole["complete_report"],
        "settled": whole["settled"],
        "delivered": whole["delivered"],
        "rejections": whole["rejections"],
        "audit": whole["audit"],
        "lot": whole["lot"],
        "partial": partial,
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
