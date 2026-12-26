from dataclasses import dataclass
from math import hypot, isfinite

from universe.core.celestial_object import Vector3

LIGHT_SPEED_M_S = 299_792_458
ASTRONOMICAL_UNIT_M = 149_597_870_700
JULIAN_YEAR_SECONDS = 365.25 * 86400
LIGHT_YEAR_M = LIGHT_SPEED_M_S * JULIAN_YEAR_SECONDS


@dataclass(frozen=True, slots=True)
class NavigationSpeed:
    light_speed_multiple: float

    def __post_init__(self) -> None:
        if not isfinite(self.light_speed_multiple) or self.light_speed_multiple < 0:
            raise ValueError("Speed multiple must be finite and nonnegative")
        if not isfinite(self.meters_per_second):
            raise ValueError("Speed exceeds numerical range")

    @property
    def meters_per_second(self) -> float:
        return self.light_speed_multiple * LIGHT_SPEED_M_S

    def distance_m(self, elapsed_seconds: float) -> float:
        if not isfinite(elapsed_seconds) or elapsed_seconds < 0:
            raise ValueError("Elapsed time must be finite and nonnegative")
        distance = self.meters_per_second * elapsed_seconds
        if not isfinite(distance):
            raise ValueError("Distance exceeds numerical range")
        return distance

    def travel_time_seconds(self, distance_m: float) -> float:
        if not isfinite(distance_m) or distance_m < 0:
            raise ValueError("Distance must be finite and nonnegative")
        if distance_m == 0:
            return 0.0
        if self.light_speed_multiple == 0:
            raise ValueError("A stationary observer cannot travel a positive distance")
        elapsed = distance_m / self.meters_per_second
        if not isfinite(elapsed):
            raise ValueError("Travel duration exceeds numerical range")
        return elapsed

    def displacement_m(self, direction: Vector3, elapsed_seconds: float) -> Vector3:
        if len(direction) != 3 or not all(isfinite(value) for value in direction):
            raise ValueError("Direction must have three finite components")
        length = hypot(*direction)
        if not isfinite(length) or length == 0:
            raise ValueError("Direction must have a finite nonzero magnitude")
        distance = self.distance_m(elapsed_seconds)
        return tuple((component / length) * distance for component in direction)
