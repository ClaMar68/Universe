from dataclasses import dataclass

import numpy as np

from universe.astronomy.comet_ephemerides import interpolate_position, interpolate_velocity, load_ephemerides
from universe.astronomy.known_comets import J2000, load_known_comets
from universe.astronomy.pluto import ecliptic_to_equatorial
from universe.navigation.travel import ASTRONOMICAL_UNIT_M

DAYS_PER_YEAR = 365.256363004
DEFAULT_SEED = 260126

@dataclass(frozen=True)
class PopulationSpec:
    key: str
    label: str
    prefix: str
    count: int
    radial_au: tuple[float, float]
    radius_km: tuple[float, float]
    color: tuple[float, float, float, float]
    point_size: float


POPULATIONS = (
    PopulationSpec("asteroid-belt", "Main belt asteroid", "MB", 3000, (2.2, 3.2),
                   (0.5, 120), (0.43, 0.36, 0.30, 1), 1.6),
    PopulationSpec("kuiper-belt", "Kuiper belt object", "KB", 5200, (30, 50),
                   (1, 150), (0.49, 0.53, 0.59, 1), 1.6),
    PopulationSpec("scattered-disk", "Scattered-disk object", "SD", 1200, (30, 1000),
                   (1, 80), (0.31, 0.37, 0.43, 1), 1.2),
    PopulationSpec("oort-cloud", "Oort cloud nucleus", "OC", 5000, (5000, 100000),
                   (0.5, 15), (0.43, 0.46, 0.52, 1), 1.3),
    PopulationSpec("comets", "Eccentric comet nucleus", "CM", 600, (0.5, 50),
                   (0.3, 12), (0.64, 0.72, 0.78, 1), 1.8),
)

CONVERT = np.array([ecliptic_to_equatorial(axis) for axis in
                    ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))])


class MinorPopulation:
    def __init__(self, seed: int = DEFAULT_SEED, count_scale: float = 1.0, known_comets=None):
        rng = np.random.default_rng(seed)
        self.groups: dict[str, slice] = {}
        self.specs = {spec.key: spec for spec in POPULATIONS}
        arrays = {key: [] for key in ("a", "e", "inc", "node", "arg", "phase", "radius", "group", "spin")}
        start = 0
        for group, spec in enumerate(POPULATIONS):
            n = max(1, round(spec.count * count_scale))
            self.groups[spec.key] = slice(start, start + n)
            start += n
            lo, hi = spec.radial_au
            if spec.key == "comets":
                q = rng.uniform(.7, 4.0, n)
                Q = np.exp(rng.uniform(np.log(8), np.log(50), n))
                a = (q + Q)/2
                e = (Q-q)/(Q+q)
                inc = np.deg2rad(np.clip(np.abs(rng.normal(12, 12, n)), 0, 70))
            elif spec.key == "scattered-disk":
                q = rng.uniform(30, 48, n)
                Q = np.exp(rng.uniform(np.log(65), np.log(1000), n))
                a = (q + Q) / 2
                e = (Q - q) / (Q + q)
                inc = np.deg2rad(np.clip(np.abs(rng.normal(17, 15, n)), 0, 75))
            else:
                if spec.key == "oort-cloud":
                    a = np.exp(rng.uniform(np.log(lo), np.log(hi), n))
                    inc = np.arccos(rng.uniform(-1, 1, n))
                    raw_e = rng.uniform(0, .75, n)
                else:
                    a = rng.uniform(lo, hi, n)
                    warm = rng.random(n) < (0.20 if spec.key == "kuiper-belt" else 0.13)
                    sigma = np.where(warm, 13.0, 3.7)
                    inc = np.deg2rad(np.clip(np.abs(rng.normal(0, sigma, n)), 0, 40))
                    raw_e = rng.uniform(0.005, .16 if spec.key == "kuiper-belt" else .13, n)
                e = np.minimum(raw_e, np.minimum(1 - lo/a, hi/a - 1))
            radius_lo, radius_hi = spec.radius_km
            radius = radius_lo * (radius_hi / radius_lo) ** (rng.random(n)**2) * 1000
            values = (a, e, inc, rng.uniform(0, 2*np.pi, n), rng.uniform(0, 2*np.pi, n),
                      rng.uniform(0, 2*np.pi, n), radius, np.full(n, group), rng.uniform(5, 30, n))
            for key, value in zip(arrays, values, strict=True):
                arrays[key].append(value)
        comets = load_known_comets() if known_comets is None else known_comets
        self.known = {}
        self.ephemerides = load_ephemerides(comets) if known_comets is None else {}
        comet_group = len(POPULATIONS) - 1
        for comet in comets:
            index = start
            self.known[index] = comet
            start += 1
            motion = 2*np.pi / (DAYS_PER_YEAR * comet.a**1.5)
            values = (comet.a, comet.e, np.deg2rad(comet.inc), np.deg2rad(comet.node),
                      np.deg2rad(comet.arg), motion*(J2000-comet.perihelion_jd),
                      comet.radius_km*1000, comet_group, comet.spin_h)
            for key, value in zip(arrays, values, strict=True):
                arrays[key].append(np.array([value]))
        bounds = self.groups["comets"]
        self.groups["comets"] = slice(bounds.start, start)
        for key, values in arrays.items():
            setattr(self, key, np.concatenate(values))
        self.motion = 2*np.pi / (DAYS_PER_YEAR * self.a**1.5)
        co, so = np.cos(self.node), np.sin(self.node)
        cw, sw = np.cos(self.arg), np.sin(self.arg)
        ci, si = np.cos(self.inc), np.sin(self.inc)
        self.axis_p = np.stack((co*cw - so*sw*ci, so*cw + co*sw*ci, sw*si), axis=1) @ CONVERT
        self.axis_q = np.stack((-co*sw - so*cw*ci, -so*sw + co*cw*ci, cw*si), axis=1) @ CONVERT
        self.sqrt_one_minus_e2 = np.sqrt(1-self.e*self.e)

    def __len__(self):
        return len(self.a)

    def positions_m(self, tdb_days: float) -> np.ndarray:
        mean = (self.phase + self.motion * tdb_days + np.pi) % (2*np.pi) - np.pi
        E = np.where(self.e < .8, mean + self.e*np.sin(mean), np.where(mean >= 0, np.pi, -np.pi))
        for _ in range(15):
            E -= (E - self.e*np.sin(E) - mean) / (1 - self.e*np.cos(E))
        x = self.a * (np.cos(E)-self.e)
        y = self.a * self.sqrt_one_minus_e2 * np.sin(E)
        positions = (x[:, None]*self.axis_p + y[:, None]*self.axis_q) * ASTRONOMICAL_UNIT_M
        for index, comet in self.known.items():
            table = self.ephemerides.get(comet.key)
            if table is not None:
                exact = interpolate_position(table, tdb_days)
                if exact is not None:
                    positions[index] = exact
        return positions

    def velocity_m_s(self, index, tdb_days):
        comet = self.known.get(index)
        if comet is not None:
            table = self.ephemerides.get(comet.key)
            if table is not None:
                exact = interpolate_velocity(table, tdb_days)
                if exact is not None:
                    return exact
        e = self.e[index]
        mean = (self.phase[index] + self.motion[index] * tdb_days + np.pi) % (2*np.pi) - np.pi
        E = mean + e*np.sin(mean) if e < .8 else (np.pi if mean >= 0 else -np.pi)
        for _ in range(15):
            E -= (E - e*np.sin(E) - mean) / (1 - e*np.cos(E))
        rate = self.motion[index] / (86400. * (1 - e*np.cos(E)))
        return self.a[index] * ASTRONOMICAL_UNIT_M * rate * (
            -np.sin(E)*self.axis_p[index] + self.sqrt_one_minus_e2[index]*np.cos(E)*self.axis_q[index])

    def orbit_detail(self, index, tdb_days):
        comet = self.known[index]
        table = self.ephemerides.get(comet.key)
        if table is not None and table[0,0] <= tdb_days <= table[-1,0]:
            return "JPL Horizons / ICRF daily vectors (interpolated)"
        return comet.estimate

    def nearest(self, position_from_sun_m, positions_m, region=None) -> int:
        region = "oort-cloud" if region in ("oort-inner", "oort-outer") else region
        bounds = self.groups.get(region, slice(0, len(self)))
        offsets = positions_m[bounds] - position_from_sun_m
        return bounds.start + int(np.argmin(np.einsum("ij,ij->i", offsets, offsets)))

    def spec(self, index: int) -> PopulationSpec:
        return POPULATIONS[int(self.group[index])]

    def name(self, index: int) -> str:
        if index in self.known:
            return self.known[index].name
        spec = self.spec(index)
        return f"{spec.prefix}-{index - self.groups[spec.key].start + 1:05d} (simulated)"

