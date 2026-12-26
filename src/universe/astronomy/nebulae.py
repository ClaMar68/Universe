from dataclasses import dataclass
from math import cos, radians, sin

import numpy as np

from universe.navigation.travel import LIGHT_YEAR_M


@dataclass(frozen=True, slots=True)
class Nebula:
    key: str
    name: str
    ra_deg: float
    dec_deg: float
    distance_ly: float
    radius_ly: float
    source: str

    @property
    def center_m(self):
        ra, dec = radians(self.ra_deg), radians(self.dec_deg)
        return np.array([cos(dec)*cos(ra), cos(dec)*sin(ra), sin(dec)]) * self.distance_ly * LIGHT_YEAR_M

    @property
    def radius_m(self):
        return self.radius_ly * LIGHT_YEAR_M


ORION = Nebula("orion-nebula", "M42 / Orion Nebula (approximate volume)",
               (5 + 35/60 + 17.3/3600)*15, -(5 + 23/60 + 28/3600), 1300., 15.,
               "https://science.nasa.gov/universe/stories/quick-reads/discovering-the-universe-through-the-constellation-orion/")
NEBULAE = {ORION.key: ORION}


def volume_path_lengths(eye_m, offsets_m, nebula=ORION):
    center = (nebula.center_m-np.asarray(eye_m, dtype=float))/nebula.radius_m
    offsets = np.asarray(offsets_m, dtype=float)/nebula.radius_m
    distances = np.linalg.norm(offsets, axis=-1)
    directions = offsets/np.maximum(distances[..., None], 1.e-30)
    forward = np.einsum("...i,i->...", directions, center)
    discriminant = forward**2 - (center @ center - 1.)
    root = np.sqrt(np.maximum(discriminant, 0.))
    start = np.maximum(0., forward-root)
    end = np.minimum(distances, forward+root)
    return np.where(discriminant > 0., np.maximum(0., end-start), 0.)


def extinction_magnitudes(eye_m, offsets_m, nebula=ORION):
    return 1.086*.50*volume_path_lengths(eye_m, offsets_m, nebula)
