from dataclasses import dataclass
from math import atan2, degrees, hypot, isfinite

import numpy as np

from universe.navigation.travel import LIGHT_SPEED_M_S
from universe.navigation.speed_scale import warp_multiple


@dataclass(frozen=True, slots=True)
class TargetSolution:
    distance_m: float
    bearing_deg: float
    elevation_deg: float
    closing_m_s: float | None
    transverse_m_s: float | None


@dataclass(frozen=True, slots=True)
class MotionSpeeds:
    ship_m_s: float
    target_m_s: float | None
    relative_m_s: float | None


def motion_speeds(ship_velocity, target_velocity=None):
    ship = np.asarray(ship_velocity, dtype=float)
    ship_speed = float(np.linalg.norm(ship))
    if target_velocity is None:
        return MotionSpeeds(ship_speed, None, None)
    target = np.asarray(target_velocity, dtype=float)
    return MotionSpeeds(ship_speed, float(np.linalg.norm(target)),
                        float(np.linalg.norm(target - ship)))


def target_solution(flight, target, target_velocity=None):
    offset = np.asarray(target, dtype=float) - np.asarray(flight.position_m)
    distance = float(np.linalg.norm(offset))
    if not distance:
        return TargetSolution(0., 0., 0., None, None)
    forward = np.asarray(flight.direction)
    right = np.asarray(flight.manual_direction(0., 1., 0.))
    up = np.asarray(flight.manual_direction(0., 0., 1.))
    x, y, z = (float(offset @ axis) for axis in (right, forward, up))
    bearing = degrees(atan2(x, y))
    elevation = degrees(atan2(z, hypot(x, y)))
    closing = transverse = None
    if target_velocity is not None:
        relative = np.asarray(target_velocity) - np.asarray(flight.velocity_m_s)
        radial = float(relative @ (offset / distance))
        closing = -radial
        transverse = float(np.linalg.norm(relative - radial * offset / distance))
    return TargetSolution(distance, bearing, elevation, closing, transverse)


def parse_speed(text):
    value = text.strip().lower().replace(",", ".").replace(" ", "")
    if value.startswith("warp"):
        return warp_multiple(float(value[4:]))
    if value.startswith("impulse"):
        raw = value[7:]
        if raw.endswith("c") and not raw.endswith("%c"):
            fraction = float(raw[:-1])
        else:
            fraction = float(raw.removesuffix("c").removesuffix("%")) / 100.
        if not isfinite(fraction) or not 0 <= fraction < 1:
            raise ValueError("Impulse must be between 0 and less than 100 percent c")
        return fraction
    for suffix, factor in (("km/s", 1000. / LIGHT_SPEED_M_S),
                           ("m/s", 1. / LIGHT_SPEED_M_S), ("c", 1.)):
        if value.endswith(suffix):
            return float(value[:-len(suffix)]) * factor
    return float(value)


def nearby_minor_indices(positions_from_sun, ship_from_sun, radius_m, limit=14):
    if not isfinite(radius_m) or radius_m <= 0.:
        return np.empty(0, dtype=int)
    delta = np.asarray(positions_from_sun) - np.asarray(ship_from_sun)
    squared = np.einsum("ij,ij->i", delta, delta)
    candidates = np.flatnonzero(squared <= (.97 * radius_m)**2)
    order = np.argsort(squared[candidates], kind="stable")
    return candidates[order[:limit]]


def acquire_minor_index(positions_from_sun, ship_from_sun, direction, radius_m, cone_deg=4.):
    delta = np.asarray(positions_from_sun) - np.asarray(ship_from_sun)
    distance = np.linalg.norm(delta, axis=1)
    valid = np.flatnonzero((distance > 0.) & (distance <= .97 * radius_m))
    if not len(valid):
        return None
    cosine = np.sum(delta[valid] * np.asarray(direction), axis=1) / distance[valid]
    order = np.lexsort((distance[valid], -cosine))
    best = order[0]
    return int(valid[best]) if cosine[best] >= np.cos(np.deg2rad(cone_deg)) else None
