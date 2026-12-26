from dataclasses import dataclass
from math import cos, hypot, isfinite, radians, sin, tan

from universe.core.celestial_object import Vector3
from universe.navigation.travel import ASTRONOMICAL_UNIT_M

OVERVIEW_DISTANCE_M = 120 * ASTRONOMICAL_UNIT_M
VIEW_DISTANCE_UNITS = 10.0


def relative_units(position: Vector3, origin: Vector3, meters_per_unit: float) -> Vector3:
    if not isfinite(meters_per_unit) or meters_per_unit <= 0:
        raise ValueError("Invalid scene scale")
    return tuple((a - b) / meters_per_unit for a, b in zip(position, origin, strict=True))


def unit_direction(a: Vector3, b: Vector3) -> Vector3:
    offset = tuple(y - x for x, y in zip(a, b, strict=True))
    length = hypot(*offset)
    if length == 0:
        return (0.0, 0.0, 1.0)
    return tuple(value / length for value in offset)


def local_direction(direction: Vector3, basis: tuple[Vector3, Vector3, Vector3]) -> Vector3:
    return tuple(sum(a * b for a, b in zip(axis, direction, strict=True)) for axis in basis)


@dataclass(slots=True)
class ViewState:
    focus: str = "sun"
    distance_m: float = OVERVIEW_DISTANCE_M
    yaw_deg: float = -90.0
    pitch_deg: float = 68.0
    markers: bool = True
    labels: bool = True

    @property
    def meters_per_unit(self) -> float:
        return self.distance_m / VIEW_DISTANCE_UNITS

    @property
    def camera_position(self) -> Vector3:
        yaw = radians(self.yaw_deg)
        pitch = radians(self.pitch_deg)
        return (
            VIEW_DISTANCE_UNITS * cos(pitch) * cos(yaw),
            VIEW_DISTANCE_UNITS * cos(pitch) * sin(yaw),
            VIEW_DISTANCE_UNITS * sin(pitch),
        )

    def orbit(self, yaw_delta: float, pitch_delta: float) -> None:
        self.yaw_deg = (self.yaw_deg + yaw_delta) % 360.0
        self.pitch_deg = max(-88.0, min(88.0, self.pitch_deg + pitch_delta))

    def zoom(self, factor: float, radius_m: float) -> None:
        if not isfinite(factor) or factor <= 0:
            raise ValueError("Zoom factor must be finite and positive")
        minimum = radius_m * 1.12
        self.distance_m = max(minimum, min(1e30, self.distance_m * factor))

    def focus_on(self, body: str, radius_m: float) -> None:
        self.focus = body
        self.distance_m = radius_m * (7.5 if body == "saturn" else 4.2)
        self.pitch_deg = 22

    def overview(self) -> None:
        self.focus = "sun"
        self.distance_m = OVERVIEW_DISTANCE_M
        self.yaw_deg = -90.0
        self.pitch_deg = 68.0


def marker_radius(camera_distance_units: float) -> float:
    return max(0.0, camera_distance_units * 0.0032)


def pixel_radius_ratio(diameter_pixels: float, vertical_fov_deg: float, viewport_height: int) -> float:
    return diameter_pixels * tan(radians(vertical_fov_deg) / 2) / max(1, viewport_height)


def projected_sphere(center, camera, radius, floor_ratio=0.0, max_distance=6000.0):
    offset = tuple(a-b for a, b in zip(center, camera, strict=True))
    distance = hypot(*offset)
    factor = min(1.0, max_distance / max(distance, 1e-12))
    projected_center = tuple(a+b*factor for a, b in zip(camera, offset, strict=True))
    display_radius = hypot(radius, floor_ratio*distance)*factor
    return projected_center, display_radius, radius/max(distance, 1e-12)
