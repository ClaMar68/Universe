from dataclasses import dataclass, field
from math import asin, atan2, cos, degrees, hypot, isfinite, radians, sin

from universe.core.celestial_object import Vector3
from universe.navigation.travel import NavigationSpeed

MAX_SPEED_C = 1e12
SPEED_STEPS = (
    0.0, 1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 0.001, 0.003, 0.01, 0.03,
    0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0,
    10000.0, 100000.0, 1e6, 1e7, 1e8, 1e9, 1e10, 1e11, MAX_SPEED_C,
)


def add(a: Vector3, b: Vector3) -> Vector3:
    return tuple(x + y for x, y in zip(a, b, strict=True))


def subtract(a: Vector3, b: Vector3) -> Vector3:
    return tuple(x - y for x, y in zip(a, b, strict=True))


def scale(a: Vector3, factor: float) -> Vector3:
    return tuple(x * factor for x in a)


def normalized(vector: Vector3) -> Vector3:
    length = hypot(*vector)
    return scale(vector, 1 / length) if length else (0.0, 0.0, 0.0)


def angles(direction: Vector3) -> tuple[float, float]:
    x, y, z = normalized(direction)
    if x == y == z == 0:
        return 0.0, 0.0
    return degrees(atan2(y, x)) % 360.0, degrees(asin(max(-1.0, min(1.0, z))))


def arrival_radius(body: str, radius_m: float) -> float:
    return radius_m * (7.5 if body == "saturn" else 4.2)


@dataclass(slots=True)
class FlightState:
    position_m: Vector3
    yaw_deg: float = 0.0
    pitch_deg: float = 0.0
    speed: NavigationSpeed = field(default_factory=lambda: NavigationSpeed(1.0))
    autopilot: bool = False
    cruise: bool = False
    arrived: bool = False
    holding_offset: Vector3 | None = None

    @property
    def direction(self) -> Vector3:
        yaw, pitch = radians(self.yaw_deg), radians(self.pitch_deg)
        return (cos(pitch) * cos(yaw), cos(pitch) * sin(yaw), sin(pitch))

    def orient(self, direction: Vector3) -> None:
        if hypot(*direction) > 0:
            self.yaw_deg, self.pitch_deg = angles(direction)

    def steer(self, yaw_delta: float, pitch_delta: float) -> None:
        self.yaw_deg = (self.yaw_deg + yaw_delta) % 360.0
        self.pitch_deg = min(89.9, max(-89.9, self.pitch_deg + pitch_delta))

    def set_speed(self, multiple: float) -> None:
        if not isfinite(multiple) or not 0 <= multiple <= MAX_SPEED_C:
            raise ValueError(f"Speed must be between 0 and {MAX_SPEED_C:g} c")
        self.speed = NavigationSpeed(multiple)

    def change_speed(self, increase: bool) -> None:
        current = self.speed.light_speed_multiple
        options = [value for value in SPEED_STEPS if value > current] if increase else [
            value for value in SPEED_STEPS if value < current
        ]
        if options:
            self.set_speed(min(options) if increase else max(options))

    def stop(self) -> None:
        self.autopilot = self.cruise = self.arrived = False
        self.holding_offset = None

    def start_autopilot(self) -> None:
        self.stop()
        self.autopilot = True

    def manual_direction(self, forward: float, right: float, up: float) -> Vector3:
        yaw, pitch = radians(self.yaw_deg), radians(self.pitch_deg)
        side = (sin(yaw), -cos(yaw), 0.0)
        vertical = (-sin(pitch) * cos(yaw), -sin(pitch) * sin(yaw), cos(pitch))
        return add(add(scale(self.direction, forward), scale(side, right)), scale(vertical, up))

    def remaining_m(self, target_m: Vector3, stop_radius_m: float) -> float:
        return max(0.0, hypot(*subtract(target_m, self.position_m)) - stop_radius_m)

    def advance(
        self,
        elapsed_seconds: float,
        target_m: Vector3,
        stop_radius_m: float,
        manual: Vector3 = (0.0, 0.0, 0.0),
    ) -> float:
        if not isfinite(stop_radius_m) or stop_radius_m < 0:
            raise ValueError("Invalid stop radius")
        distance_budget = self.speed.distance_m(elapsed_seconds)
        if hypot(*manual) > 0:
            self.stop()
            self.position_m = add(self.position_m, scale(normalized(manual), distance_budget))
            return distance_budget

        if self.autopilot:
            offset = subtract(target_m, self.position_m)
            self.orient(offset)
            remaining = self.remaining_m(target_m, stop_radius_m)
            distance = min(distance_budget, remaining)
            if distance > 0:
                self.position_m = add(self.position_m, scale(normalized(offset), distance))
            if distance >= remaining:
                self.autopilot = False
                self.arrived = True
                self.holding_offset = subtract(self.position_m, target_m)
            return distance

        if self.cruise:
            self.position_m = add(self.position_m, scale(self.direction, distance_budget))
            return distance_budget

        if self.holding_offset is not None:
            self.position_m = add(target_m, self.holding_offset)
        return 0.0
