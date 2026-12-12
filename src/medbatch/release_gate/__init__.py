"""Public release gate facade."""
from .contracts import ReleaseDecision
from .history import (
    coverage_ledger,
    history_cardinality,
    overlapping_targets,
    release_audit,
    release_counts,
    release_history,
    unclaimed_targets,
)
from .policy import evaluate_release, identity_matrix, remaining_targets
from .service import inspect_release, release_material

__all__ = [
    "ReleaseDecision",
    "coverage_ledger",
    "evaluate_release",
    "history_cardinality",
    "identity_matrix",
    "inspect_release",
    "overlapping_targets",
    "release_audit",
    "release_counts",
    "release_history",
    "release_material",
    "remaining_targets",
    "unclaimed_targets",
]

