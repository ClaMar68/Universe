from dataclasses import dataclass
from math import exp, log10

import numpy as np

from universe.navigation.travel import ASTRONOMICAL_UNIT_M

EYE_MAGNITUDE = 6.5
WIDE_FIELD_MAGNITUDE = 9.0
CAMERA_MAGNITUDE = 14.5
EXPOSURE_MODES = (("Window / naked eye", EYE_MAGNITUDE), ("Instrument / wide field", WIDE_FIELD_MAGNITUDE), ("Instrument / deep camera", CAMERA_MAGNITUDE))

MAJOR_ALBEDO = {
    "mercury": .14, "venus": .67, "earth": .43, "mars": .17,
    "jupiter": .54, "saturn": .50, "uranus": .49, "neptune": .44,
    "pluto": .52, "moon": .12,
}


def display_brightness(magnitude, limit=EYE_MAGNITUDE):
    magnitude = np.asarray(magnitude, dtype=float)
    reference = min(1.0, limit - 3.0) if limit <= EYE_MAGNITUDE else 2.5
    slope = .16 if limit <= EYE_MAGNITUDE else .075
    strength = 10. ** np.clip(-slope * (magnitude - reference), -30., 0.)
    return strength * np.clip((limit - magnitude) / 1.5, 0., 1.)


def reflected_magnitude(radius_m, albedo, from_sun, from_observer):
    from_sun = np.asarray(from_sun, dtype=float)
    from_observer = np.asarray(from_observer, dtype=float)
    illumination_distance = np.maximum(1., np.linalg.norm(from_sun, axis=-1))
    observer_distance = np.maximum(1., np.linalg.norm(from_observer, axis=-1))
    cosine = np.sum(from_sun * from_observer, axis=-1) / illumination_distance / observer_distance
    phase_angle = np.arccos(np.clip(cosine, -1., 1.))
    phase = np.maximum(0., (np.sin(phase_angle) + (np.pi - phase_angle)*np.cos(phase_angle))/np.pi)
    flux = np.asarray(albedo) * (np.asarray(radius_m)/observer_distance)**2
    flux *= (ASTRONOMICAL_UNIT_M/illumination_distance)**2 * phase
    return -26.74 - 2.5*np.log10(np.maximum(flux, 1e-40))



def solar_irradiance_relative(distance_m):
    return np.minimum(1.e6, (ASTRONOMICAL_UNIT_M / np.maximum(distance_m, 1.))**2)


def resolved_surface_peak(offset, radius_m, toward_sun, forward, half_fov_deg, reflectance=1.0):
    distance = float(np.linalg.norm(offset))
    if distance <= 0. or radius_m <= 0.:
        return 0.
    ratio = min(1., radius_m/distance)
    if ratio <= .001:
        return 0.
    direction = np.asarray(offset)/distance
    if np.dot(direction, forward) < np.cos(np.deg2rad(half_fov_deg + 5.) + np.arcsin(ratio)):
        return 0.
    sun_distance = float(np.linalg.norm(toward_sun))
    if sun_distance <= 0.:
        return 0.
    phase_cosine = float(np.clip(-np.dot(direction, toward_sun)/sun_distance, -1., 1.))
    incidence = 1. if phase_cosine >= 0. else np.sqrt(max(0., 1.-phase_cosine**2))
    weight = float(np.clip((ratio-.001)/.004, 0., 1.))
    weight = weight*weight*(3.-2.*weight)
    return float(solar_irradiance_relative(sun_distance))*incidence*reflectance*weight


def metered_surface_gain(requested_gain, scene_peak):
    return min(requested_gain, 1.8/max(scene_peak, 1.e-12))


def illuminance_lux_from_magnitude(magnitude):
    return 2.54e-6 * 10. ** np.clip(-.4*np.asarray(magnitude), -100., 100.)


def field_illuminance(offsets, magnitudes, forward, half_fov_deg):
    offsets = np.asarray(offsets, dtype=float)
    distances = np.linalg.norm(offsets, axis=-1)
    directions = offsets/np.maximum(distances[..., None], 1.)
    forward = np.asarray(forward, dtype=float)
    forward /= max(np.linalg.norm(forward), 1.e-12)
    cosine = directions @ forward
    edge = np.cos(np.deg2rad(half_fov_deg))
    outer = np.cos(np.deg2rad(min(90., half_fov_deg + 15.)))
    weight = np.clip((cosine-outer)/max(edge-outer, 1.e-9), 0., 1.)
    return float(np.sum(illuminance_lux_from_magnitude(magnitudes)*weight))


@dataclass(slots=True)
class EyeAdaptation:
    limiting_magnitude: float = EYE_MAGNITUDE

    def update(self, illuminance_lux: float, dt: float) -> float:
        target = max(-8., EYE_MAGNITUDE - 2.5*log10(1. + max(0., illuminance_lux)/.01))
        time_constant = 0.20 if target < self.limiting_magnitude else 30.
        weight = 1. - exp(-max(0., dt)/time_constant)
        self.limiting_magnitude += (target-self.limiting_magnitude)*weight
        return self.limiting_magnitude

    @property
    def surface_gain(self):
        return max(.7, 1800. * 10. ** ((self.limiting_magnitude-EYE_MAGNITUDE)/4.3))


def adapted_star_colors(colors, magnitude_limit):
    color = np.asarray(colors)
    if magnitude_limit > EYE_MAGNITUDE:
        return color
    gray = np.sum(color*np.array([.2126, .7152, .0722]), axis=-1, keepdims=True)
    return .35*color + .65*gray
