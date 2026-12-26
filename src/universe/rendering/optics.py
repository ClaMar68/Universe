import numpy as np

from universe.navigation.travel import ASTRONOMICAL_UNIT_M

EYE_MAGNITUDE = 6.5
WIDE_FIELD_MAGNITUDE = 9.0
CAMERA_MAGNITUDE = 14.5
EXPOSURE_MODES = (("Wide field", WIDE_FIELD_MAGNITUDE), ("Deep camera", CAMERA_MAGNITUDE), ("Naked eye", EYE_MAGNITUDE))

MAJOR_ALBEDO = {
    "mercury": .14, "venus": .67, "earth": .43, "mars": .17,
    "jupiter": .54, "saturn": .50, "uranus": .49, "neptune": .44,
    "pluto": .52, "moon": .12,
}


def display_brightness(magnitude, limit=EYE_MAGNITUDE):
    magnitude = np.asarray(magnitude, dtype=float)
    reference = 1.0 if limit <= EYE_MAGNITUDE else 2.5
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
