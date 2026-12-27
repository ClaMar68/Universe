from dataclasses import dataclass, field
from math import asin, atan2, cos, degrees, exp, hypot, isfinite, log, radians, sin

from universe.core.celestial_object import Vector3
from universe.navigation.travel import NavigationSpeed

MAX_SPEED_C = 1e12
SPEED_STEPS = (
    0.0, 1e-10, 1e-9, 1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 0.001, 0.003, 0.01, 0.03,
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


APPROACH_WINDOW_FACTOR = 128.0
APPROACH_TIME_CONSTANT_SECONDS = 1.15


def approach_step(distance_m, stop_radius_m, speed_m_s, elapsed_seconds):
    remaining = max(0.0, distance_m-stop_radius_m)
    if stop_radius_m <= 0 or speed_m_s <= 0 or remaining == 0:
        return min(remaining, speed_m_s*elapsed_seconds)
    free = min(speed_m_s*elapsed_seconds, max(0.0, distance_m-stop_radius_m*APPROACH_WINDOW_FACTOR))
    distance = distance_m-free
    elapsed = max(0.0, elapsed_seconds-free/speed_m_s)
    switch = max(stop_radius_m, speed_m_s*APPROACH_TIME_CONSTANT_SECONDS)
    linear = min(speed_m_s*elapsed, max(0.0, distance-switch))
    distance -= linear
    elapsed = max(0.0, elapsed-linear/speed_m_s)
    distance = max(stop_radius_m, distance*exp(-elapsed/APPROACH_TIME_CONSTANT_SECONDS))
    return min(remaining, max(0.0, distance_m-distance))


def approach_duration(distance_m, stop_radius_m, speed_m_s):
    remaining = max(0.0, distance_m-stop_radius_m)
    if remaining == 0:
        return 0.0
    if speed_m_s <= 0:
        raise ValueError("Stationary")
    if stop_radius_m <= 0:
        return remaining/speed_m_s
    window = stop_radius_m*APPROACH_WINDOW_FACTOR
    free = max(0.0, distance_m-window)
    distance = distance_m-free
    switch = max(stop_radius_m, speed_m_s*APPROACH_TIME_CONSTANT_SECONDS)
    linear = max(0.0, distance-switch)
    distance -= linear
    return (free+linear)/speed_m_s + APPROACH_TIME_CONSTANT_SECONDS*log(distance/stop_radius_m)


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
    travelled_m: float = 0.0
    route_initial_remaining_m: float | None = None
    inertial: bool = False
    velocity_m_s: Vector3 = (0.0, 0.0, 0.0)
    roll_deg: float = 0.0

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

    def roll(self, delta_deg: float) -> None:
        self.roll_deg = (self.roll_deg + delta_deg) % 360.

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

    def disengage(self) -> None:
        self.autopilot = self.cruise = self.arrived = False
        self.holding_offset = None
        self.route_initial_remaining_m = None

    def stop(self) -> None:
        self.disengage()
        self.velocity_m_s = (0.0, 0.0, 0.0)

    def set_inertial(self, enabled: bool) -> None:
        self.disengage()
        self.inertial = enabled
        if not enabled:
            self.velocity_m_s = (0.0, 0.0, 0.0)

    def start_autopilot(self) -> None:
        self.stop()
        self.autopilot = True

    def manual_direction(self, forward: float, right: float, up: float) -> Vector3:
        yaw, pitch = radians(self.yaw_deg), radians(self.pitch_deg)
        side = (sin(yaw), -cos(yaw), 0.0)
        vertical = (-sin(pitch) * cos(yaw), -sin(pitch) * sin(yaw), cos(pitch))
        roll = radians(self.roll_deg)
        banked_side = add(scale(side, cos(roll)), scale(vertical, sin(roll)))
        banked_vertical = add(scale(vertical, cos(roll)), scale(side, -sin(roll)))
        return add(add(scale(self.direction, forward), scale(banked_side, right)), scale(banked_vertical, up))

    def remaining_m(self, target_m: Vector3, stop_radius_m: float) -> float:
        return max(0.0, hypot(*subtract(target_m, self.position_m)) - stop_radius_m)

    def _move(self, direction: Vector3, distance_m: float) -> float:
        before = self.position_m
        self.position_m = add(before, scale(normalized(direction), distance_m))
        moved = hypot(*subtract(self.position_m, before))
        self.travelled_m += moved
        return moved

    def route_progress(self, target_m: Vector3, stop_radius_m: float) -> float | None:
        if self.arrived:
            return 1.0
        if not self.autopilot or self.route_initial_remaining_m is None:
            return None
        if self.route_initial_remaining_m <= 0:
            return 1.0
        remaining = self.remaining_m(target_m, stop_radius_m)
        return max(0.0, min(1.0, 1.0 - remaining / self.route_initial_remaining_m))

    def _inertial_step(self, elapsed_seconds: float, manual: Vector3) -> float:
        previous = self.velocity_m_s
        velocity = previous
        if hypot(*manual) and elapsed_seconds:
            acceleration = self.speed.meters_per_second / 4.0
            limit = max(self.speed.meters_per_second, hypot(*previous))
            velocity = add(previous, scale(normalized(manual), acceleration * elapsed_seconds))
            length = hypot(*velocity)
            if length > limit:
                velocity = scale(velocity, limit / length)
        self.velocity_m_s = velocity
        displacement = scale(add(previous, velocity), elapsed_seconds * 0.5)
        return self._move(displacement, hypot(*displacement))

    def advance(
        self,
        elapsed_seconds: float,
        target_m: Vector3,
        stop_radius_m: float,
        manual: Vector3 = (0.0, 0.0, 0.0),
        smooth_approach: bool = False,
        reference_displacement: Vector3 | None = None,
    ) -> float:
        if not isfinite(stop_radius_m) or stop_radius_m < 0:
            raise ValueError("Invalid stop radius")
        distance_budget = self.speed.distance_m(elapsed_seconds)
        if reference_displacement is not None and not (self.autopilot or self.cruise or self.inertial or self.arrived):
            displacement = add(reference_displacement, scale(normalized(manual), distance_budget))
            self.velocity_m_s = scale(displacement, 1.0 / elapsed_seconds) if elapsed_seconds else (0.,0.,0.)
            return self._move(displacement, hypot(*displacement))
        if hypot(*manual) > 0:
            if self.inertial:
                self.disengage()
                return self._inertial_step(elapsed_seconds, manual)
            self.stop()
            self.velocity_m_s = scale(normalized(manual), self.speed.meters_per_second)
            return self._move(manual, distance_budget)

        if self.autopilot:
            offset = subtract(target_m, self.position_m)
            self.orient(offset)
            remaining = self.remaining_m(target_m, stop_radius_m)
            if self.route_initial_remaining_m is None:
                self.route_initial_remaining_m = remaining
            distance = (approach_step(hypot(*offset), stop_radius_m, self.speed.meters_per_second, elapsed_seconds)
                        if smooth_approach else min(distance_budget, remaining))
            before = self.position_m
            moved = self._move(offset, distance) if distance > 0 else 0.0
            self.velocity_m_s = scale(subtract(self.position_m, before), 1.0 / elapsed_seconds) if elapsed_seconds else (0., 0., 0.)
            if distance >= remaining:
                self.autopilot = False
                self.arrived = True
                self.holding_offset = subtract(self.position_m, target_m)
                self.velocity_m_s = (0., 0., 0.)
            return moved

        if self.cruise:
            self.velocity_m_s = scale(self.direction, self.speed.meters_per_second)
            return self._move(self.direction, distance_budget)

        if self.holding_offset is not None:
            before = self.position_m
            self.position_m = add(target_m, self.holding_offset)
            self.velocity_m_s = scale(subtract(self.position_m, before), 1.0 / elapsed_seconds) if elapsed_seconds else (0., 0., 0.)
            return 0.0
        if self.inertial:
            return self._inertial_step(elapsed_seconds, manual)
        self.velocity_m_s = (0., 0., 0.)
        return 0.0
