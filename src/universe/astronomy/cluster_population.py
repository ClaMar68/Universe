from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from universe.astronomy.extras import LY, stable_fraction


def integrated_magnitude(magnitudes):
    return -2.5 * np.log10(np.sum(10. ** (-.4 * np.asarray(magnitudes))))


@dataclass(slots=True)
class ClusterPopulation:
    positions: np.ndarray
    magnitudes: np.ndarray
    colors: np.ndarray
    tree: cKDTree
    radius_m: float

    @classmethod
    def from_target(cls, target):
        rng = np.random.default_rng(int(stable_fraction(target.name) * 2**31))
        n = target.count
        globular = "M13" in target.name
        directions = rng.normal(size=(n, 3))
        directions /= np.linalg.norm(directions, axis=1)[:, None]
        if globular:
            a = 12. * LY
            fmax = (target.radius_m / np.hypot(target.radius_m, a))**3
            f = rng.uniform(0., fmax, n)**(2./3.)
            radii = a * np.sqrt(f / (1. - f))
            kinds = rng.choice(6, n, p=(.70, .20, .07, .023, .006, .001))
            ranges = np.array(((9., 15.), (6., 9.), (4., 6.), (2., 4.),
                               (0., 2.), (-2., 0.)))
            palette = np.array(((1., .65, .49), (1., .82, .67), (1., .94, .84),
                                (1., .96, .91), (1., .82, .66), (1., .77, .59)))
        else:
            radii = target.radius_m * rng.random(n)**(1./3.)
            kinds = rng.choice(5, n, p=(.60, .25, .10, .045, .005))
            ranges = np.array(((9., 15.), (6., 9.), (3., 6.), (0., 3.), (-2., 0.)))
            palette = np.array(((1., .65, .49), (1., .82, .67), (1., .94, .87),
                                (.83, .91, 1.), (.72, .82, 1.)))
        magnitudes = rng.uniform(ranges[kinds, 0], ranges[kinds, 1])
        magnitudes += target.absolute_mag - integrated_magnitude(magnitudes)
        order = np.argsort(magnitudes)
        positions = (directions * radii[:, None])[order]
        return cls(positions, magnitudes[order], palette[kinds[order]], cKDTree(positions), target.radius_m)

    def candidates(self, center_distance_m, limit, parsec_m):
        minimum_m = max(1., center_distance_m - self.radius_m)
        max_absolute = limit - 5. * np.log10(minimum_m / (10. * parsec_m))
        return int(np.searchsorted(self.magnitudes, max_absolute, side="right"))
