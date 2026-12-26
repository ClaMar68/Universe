from dataclasses import dataclass
from math import floor, hypot, isfinite, log10

import numpy as np

from universe.core.celestial_object import Vector3
from universe.navigation.flight import normalized, subtract

RADAR_TRAVEL_SECONDS = 25.0


def dot(a: Vector3, b: Vector3) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def cross(a: Vector3, b: Vector3) -> Vector3:
    ax, ay, az = a
    bx, by, bz = b
    return ay*bz-az*by, az*bx-ax*bz, ax*by-ay*bx


def local_radar_range(speed_m_s: float) -> float:
    if not isfinite(speed_m_s) or speed_m_s < 0:
        raise ValueError("Radar requires a finite nonnegative speed")
    raw = max(1000.0, speed_m_s * RADAR_TRAVEL_SECONDS)
    magnitude = 10.0 ** floor(log10(raw))
    return next(magnitude * step for step in (1, 2, 5, 10) if magnitude * step >= raw)


@dataclass(frozen=True, slots=True)
class RadarFrame:
    anchor_m: Vector3
    right: Vector3
    forward: Vector3
    normal: Vector3
    radius_m: float

    @classmethod
    def at(cls, anchor_m: Vector3, direction: Vector3, radius_m: float) -> "RadarFrame":
        if not isfinite(radius_m) or radius_m <= 0:
            raise ValueError("Radar radius must be positive and finite")
        forward = normalized(direction)
        if hypot(*forward) == 0:
            forward = (1.0, 0.0, 0.0)
        up = (0.0, 0.0, 1.0) if abs(forward[2]) < 0.98 else (0.0, 1.0, 0.0)
        right = normalized(cross(forward, up))
        normal = normalized(cross(right, forward))
        return cls(anchor_m, right, forward, normal, radius_m)

    def coordinates(self, position_m: Vector3) -> Vector3:
        offset = subtract(position_m, self.anchor_m)
        return tuple(dot(offset, axis) / self.radius_m for axis in (self.right, self.forward, self.normal))

    def needs_recenter(self, position_m: Vector3) -> bool:
        return hypot(*self.coordinates(position_m)) >= 0.82


def radar_contact_indices(offsets_m, radius_m, limit=250):
    offsets = np.asarray(offsets_m, dtype=float)
    squared = np.einsum("ij,ij->i", offsets, offsets)
    indices = np.flatnonzero(squared <= (.97*radius_m)**2)
    if len(indices) > limit:
        indices = indices[np.linspace(0, len(indices)-1, limit, dtype=int)]
    return indices
