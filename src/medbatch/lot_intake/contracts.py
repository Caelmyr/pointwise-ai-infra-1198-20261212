"""Value objects shared by extraction intake."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


class LotError(ValueError):
    """A lot input or transition is invalid."""


def to_decimal(value, field):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise LotError(f"{field} is not a decimal") from None
    if not number.is_finite():
        raise LotError(f"{field} must be finite")
    return number


def wire_number(value):
    number = value if isinstance(value, Decimal) else Decimal(str(value))
    text = format(number.normalize(), "f")
    return "0" if text in {"-0", ""} else text


@dataclass(frozen=True, slots=True)
class Observation:
    key: str
    lot: str
    vessel: str
    volume: Decimal
    concentration: Decimal
    revision: int
    recipe_version: int
    raw: dict

    @property
    def solute(self):
        return self.volume * self.concentration

    def payload(self):
        return {
            "key": self.key,
            "lot": self.lot,
            "vessel": self.vessel,
            "volume": wire_number(self.volume),
            "concentration": wire_number(self.concentration),
            "revision": self.revision,
            "recipe_version": self.recipe_version,
            "solute": wire_number(self.solute),
        }


@dataclass(frozen=True, slots=True)
class Isolation:
    key: str
    vessel: str
    reason: str

    def payload(self):
        return {"key": self.key, "vessel": self.vessel, "reason": self.reason}


@dataclass(frozen=True, slots=True)
class IntakeResult:
    observations: tuple[Observation, ...]
    isolated: tuple[Isolation, ...]
    duplicate_count: int

    @property
    def keys(self):
        return tuple(row.key for row in self.observations)

    def payload(self):
        return {
            "accepted": len(self.observations),
            "duplicates": self.duplicate_count,
            "isolated": [row.payload() for row in self.isolated],
            "keys": list(self.keys),
        }


def require_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise LotError(f"{field} must be a non-empty string")
    return value.strip()


def require_version(value, field):
    if isinstance(value, bool):
        raise LotError(f"{field} must be an integer")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise LotError(f"{field} must be an integer") from None
    if number < 1:
        raise LotError(f"{field} must be positive")
    return number


def parse_truth(value, field):
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes"}:
            return True
        if normalized in {"false", "0", "no"}:
            return False
    raise LotError(f"{field} must be boolean")


def observation_from_row(row):
    if not isinstance(row, dict):
        raise LotError("observation must be an object")
    key = require_text(row.get("key"), "key")
    lot = require_text(row.get("lot"), "lot")
    vessel = require_text(row.get("vessel"), "vessel").upper()
    revision = require_version(row.get("revision", 1), "revision")
    recipe_version = require_version(row.get("recipe_version"), "recipe_version")
    volume = to_decimal(row.get("volume"), "volume")
    concentration = to_decimal(row.get("concentration"), "concentration")
    if volume < 0:
        raise LotError("volume cannot be negative")
    if concentration < 0:
        raise LotError("concentration cannot be negative")
    raw = dict(row)
    raw["valid"] = parse_truth(row.get("valid", True), "valid")
    return Observation(
        key, lot, vessel, volume, concentration, revision, recipe_version, raw
    )

