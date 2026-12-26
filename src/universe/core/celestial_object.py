from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from hashlib import sha256
from math import dist, isfinite


class ObjectKind(StrEnum):
    GALAXY = "galaxy"
    STAR_SYSTEM = "star_system"
    BARYCENTER = "barycenter"
    STAR = "star"
    PLANET = "planet"
    DWARF_PLANET = "dwarf_planet"
    MOON = "moon"
    ASTEROID = "asteroid"
    COMET = "comet"
    BLACK_HOLE = "black_hole"
    NEBULA = "nebula"
    OTHER = "other"


class DataQuality(StrEnum):
    MEASURED = "measured"
    INFERRED = "inferred"
    GENERATED = "generated"


class VisualKind(StrEnum):
    OBSERVED = "observed"
    RECONSTRUCTED = "reconstructed"
    PROCEDURAL = "procedural"


@dataclass(frozen=True, slots=True)
class Provenance:
    source: str
    quality: DataQuality
    reference: str | None = None

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("A source must be provided")
        if not isinstance(self.quality, DataQuality):
            raise TypeError("quality must be a DataQuality")


@dataclass(frozen=True, slots=True)
class Measurement:
    value: float
    provenance: Provenance
    uncertainty: float | None = None

    def __post_init__(self) -> None:
        if not isfinite(self.value):
            raise ValueError("Measurement must be finite")
        if self.uncertainty is not None and (
            not isfinite(self.uncertainty) or self.uncertainty < 0
        ):
            raise ValueError("Uncertainty must be finite and nonnegative")


@dataclass(frozen=True, slots=True)
class ReferenceFrame:
    frame_id: str
    origin_id: str
    axes_id: str

    def __post_init__(self) -> None:
        if not all(
            item.strip() for item in (self.frame_id, self.origin_id, self.axes_id)
        ):
            raise ValueError("Frame, origin and axes must be identified")


Vector3 = tuple[float, float, float]


def _vector3(values: Vector3) -> Vector3:
    result = tuple(float(value) for value in values)
    if len(result) != 3 or not all(isfinite(value) for value in result):
        raise ValueError("Vector must have exactly three finite components")
    return result


@dataclass(frozen=True, slots=True)
class StateVector:
    position_m: Vector3
    frame: ReferenceFrame
    epoch_utc: datetime
    provenance: Provenance
    velocity_m_s: Vector3 | None = None

    def __post_init__(self) -> None:
        if self.epoch_utc.utcoffset() is None:
            raise ValueError("State epoch must be timezone aware")

        object.__setattr__(self, "position_m", _vector3(self.position_m))
        object.__setattr__(
            self, "epoch_utc", self.epoch_utc.astimezone(timezone.utc)
        )

        if self.velocity_m_s is not None:
            object.__setattr__(
                self, "velocity_m_s", _vector3(self.velocity_m_s)
            )

    def distance_to_m(self, other: "StateVector") -> float:
        if self.frame != other.frame:
            raise ValueError("Positions must use the same reference frame")
        if self.epoch_utc != other.epoch_utc:
            raise ValueError("Positions must describe the same epoch")
        return dist(self.position_m, other.position_m)


@dataclass(frozen=True, slots=True)
class VisualRepresentation:
    kind: VisualKind
    provenance: Provenance
    asset_id: str | None = None

    def __post_init__(self) -> None:
        if self.kind in (VisualKind.OBSERVED, VisualKind.RECONSTRUCTED):
            if not self.asset_id or not self.asset_id.strip():
                raise ValueError("A mapped representation needs an asset ID")
        if self.kind == VisualKind.OBSERVED:
            if self.provenance.quality != DataQuality.MEASURED:
                raise ValueError("Observed representation needs measured provenance")
        if self.kind == VisualKind.PROCEDURAL:
            if self.provenance.quality != DataQuality.GENERATED:
                raise ValueError("Procedural representation needs generated provenance")


@dataclass(frozen=True, slots=True)
class CelestialObject:
    object_id: str
    name: str
    kind: ObjectKind
    provenance: Provenance
    state: StateVector | None = None
    mass_kg: Measurement | None = None
    radius_m: Measurement | None = None
    temperature_k: Measurement | None = None
    visual: VisualRepresentation | None = None

    def __post_init__(self) -> None:
        if not self.object_id.strip() or not self.name.strip():
            raise ValueError("Object ID and name must not be empty")
        if not isinstance(self.kind, ObjectKind):
            raise TypeError("kind must be an ObjectKind")
        for value in (self.mass_kg, self.radius_m):
            if value is not None and value.value <= 0:
                raise ValueError("Mass and radius must be positive when known")
        if self.temperature_k is not None and self.temperature_k.value < 0:
            raise ValueError("Absolute temperature cannot be negative")

    @property
    def visual_seed(self) -> int:
        digest = sha256(self.object_id.encode("utf-8")).digest()
        return int.from_bytes(digest[:8], byteorder="big")
