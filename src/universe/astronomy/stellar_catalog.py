from dataclasses import dataclass
from math import cos, isfinite, pi, radians, sin
from pathlib import Path
import csv

import numpy as np

from universe.navigation.travel import LIGHT_YEAR_M, JULIAN_YEAR_SECONDS

PARSEC_M = 3.085677581491367e16
SOLAR_RADIUS_M = 695700000.0
MAS_RAD = pi / (180 * 3600 * 1000)
GAIA_URL = "https://gea.esac.esa.int/archive/"
CATALOG_PATH = Path("data/stars/gaia_dr3.csv")
GAIA_COLUMNS = (
    "source_id", "ra", "dec", "parallax", "pmra", "pmdec", "radial_velocity",
    "phot_g_mean_mag", "teff_gspphot", "radius_gspphot", "ref_epoch",
)
BASE_QUERY = """
SELECT TOP {limit} source_id, ra, dec, parallax, pmra, pmdec, radial_velocity,
    phot_g_mean_mag, teff_gspphot, radius_gspphot, ref_epoch
FROM gaiadr3.gaia_source
WHERE parallax > 0 AND parallax_over_error >= 10
    AND pmra IS NOT NULL AND pmdec IS NOT NULL AND radial_velocity IS NOT NULL
    AND phot_g_mean_mag IS NOT NULL AND {selection}
ORDER BY {ordering}
"""


def sexagesimal(ra, dec):
    h, m, s = map(float, ra.split())
    sign = -1 if dec.startswith("-") else 1
    d, dm, ds = map(float, dec.lstrip("+-").split())
    return (h + m/60 + s/3600)*15, sign*(d + dm/60 + ds/3600)


@dataclass(frozen=True)
class Star:
    name: str
    ra_deg: float
    dec_deg: float
    parallax_mas: float
    pmra_mas_year: float
    pmdec_mas_year: float
    radial_km_s: float
    magnitude: float
    temperature_k: float
    radius_solar: float
    epoch: float
    source: str
    model_radius: bool = True

    def state(self):
        ra, dec = radians(self.ra_deg), radians(self.dec_deg)
        unit = np.array((cos(dec)*cos(ra), cos(dec)*sin(ra), sin(dec)))
        east = np.array((-sin(ra), cos(ra), 0.0))
        north = np.array((-sin(dec)*cos(ra), -sin(dec)*sin(ra), cos(dec)))
        distance = 1000/self.parallax_mas * PARSEC_M
        velocity = (unit*self.radial_km_s*1000 + distance*MAS_RAD/JULIAN_YEAR_SECONDS *
                    (east*self.pmra_mas_year+north*self.pmdec_mas_year))
        return unit*distance, velocity


def seed_star(name, ra, dec, parallax, pmra, pmdec, rv, mag, temperature, radius, reference):
    return Star(name, *sexagesimal(ra, dec), parallax, pmra, pmdec, rv,
                mag, temperature, radius, 2000.0, reference)


SEED_STARS = (
    seed_star("Proxima Centauri", "14 29 42.946133", "-62 40 46.16468",
              768.0665, -3781.741, 769.465, -20.578199, 11.13, 3000, .15,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=Proxima+Centauri"),
    seed_star("Alpha Centauri A", "14 39 36.49400", "-60 50 02.3737",
              750.81, -3679.25, 473.67, -21.4, .01, 5800, 1.22,
              "https://en.wikipedia.org/wiki/Alpha_Centauri"),
    seed_star("Barnard's Star", "17 57 48.498470", "+04 41 36.11388",
              546.9759, -801.551, 10362.394, -110.11, 9.5, 3200, .20,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=BD%2B043561a"),
    seed_star("Wolf 359", "10 56 28.920870", "+07 00 53.003285",
              415.1794, -3866.338, -2699.215, 19.57, 13.5, 2800, .16,
              "https://simbad.cfa.harvard.edu/simbad/sim-basic?Ident=Wolf+359"),
    seed_star("Sirius", "06 45 08.91728", "-16 42 58.0171",
              379.21, -546.01, -1223.07, -5.50, -1.46, 9900, 1.71,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=Sirius"),
    seed_star("Epsilon Eridani", "03 32 55.844491", "-09 27 29.73949",
              310.5773, -974.758, 20.876, 16.376, 3.7, 5100, .74,
              "https://simbad.u-strasbg.fr/simbad/sim-id?Ident=EPS+ERI"),
    seed_star("Altair", "19 50 46.99855", "+08 52 05.9563",
              194.95, 536.23, 385.29, -26.60, .76, 7700, 1.8,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=Altair"),
    seed_star("Vega", "18 36 56.33635", "+38 47 01.2802",
              130.23, 200.94, 286.23, -13.5, .026, 9600, 2.4,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=Vega"),
)


def temperature_colors(temperature):
    t = np.asarray(temperature, dtype=float)
    keys = [2500, 3300, 4500, 5800, 7500, 10000, 30000]
    palette = np.array(((1., .48, .29), (1., .65, .42), (1., .79, .59),
                        (1., .92, .79), (.92, .94, 1.), (.75, .85, 1.),
                        (.58, .72, 1.)))
    return np.stack([np.interp(t, keys, palette[:, i]) for i in range(3)], axis=-1)


def gaia_star(row):
    try:
        values = [float(row[k]) for k in ("ra", "dec", "parallax", "pmra", "pmdec",
                                         "radial_velocity", "phot_g_mean_mag", "ref_epoch")]
        ra, dec, parallax, pmra, pmdec, rv, mag, epoch = values
        sid = str(row["source_id"]).strip()
        if (not sid.isdigit() or not all(map(isfinite, values)) or parallax <= 0 or
                not 0 <= ra < 360 or not -90 <= dec <= 90):
            return None
        try:
            temperature = float(row["teff_gspphot"])
        except (ValueError, TypeError):
            temperature = 5800
        if not isfinite(temperature) or not 2000 <= temperature <= 60000:
            temperature = 5800
        try:
            radius = float(row["radius_gspphot"])
        except (ValueError, TypeError):
            radius = float("nan")
        estimated = not isfinite(radius) or not .001 <= radius <= 3000
        if estimated:
            radius = 1.0
        return Star(f"Gaia DR3 {sid}", ra, dec, parallax, pmra, pmdec, rv, mag,
                    temperature, radius, epoch, GAIA_URL, estimated)
    except (ValueError, TypeError, KeyError):
        return None


class StarCatalog:
    def __init__(self, path=CATALOG_PATH):
        self.stars = list(SEED_STARS)
        self.cache_error = None
        path = Path(path)
        if path.exists():
            try:
                with path.open(newline="", encoding="utf-8-sig") as file:
                    reader = csv.DictReader(file)
                    if not set(GAIA_COLUMNS).issubset(reader.fieldnames or ()):
                        raise ValueError("Incomplete Gaia cache columns")
                    seen = set()
                    for row in reader:
                        star = gaia_star(row)
                        if star is not None and star.name not in seen:
                            self.stars.append(star)
                            seen.add(star.name)
            except (OSError, ValueError, UnicodeError, csv.Error) as error:
                self.stars = list(SEED_STARS)
                self.cache_error = str(error)
        self._arrays()
        if len(self.stars) > len(SEED_STARS):
            self._remove_seed_duplicates()

    def _arrays(self):
        states = [star.state() for star in self.stars]
        self.reference_m = np.array([s[0] for s in states])
        self.velocity_m_s = np.array([s[1] for s in states])
        self.position_j2000_m = self.reference_m + self.velocity_m_s * np.array(
            [(2000-star.epoch)*JULIAN_YEAR_SECONDS for star in self.stars])[:, None]
        self.radii_m = np.array([star.radius_solar*SOLAR_RADIUS_M for star in self.stars])
        self.temperature_k = np.array([star.temperature_k for star in self.stars])
        self.colors = temperature_colors(self.temperature_k)
        d_pc = np.linalg.norm(self.reference_m, axis=1)/PARSEC_M
        self.absolute_mag = np.array([s.magnitude for s in self.stars]) - 5*np.log10(d_pc/10)

    def _remove_seed_duplicates(self):
        count = len(SEED_STARS)
        other = self.position_j2000_m[count:]
        norms = np.linalg.norm(other, axis=1)
        directions = other/norms[:, None]
        keep = np.ones(len(other), dtype=bool)
        for seed in self.position_j2000_m[:count]:
            d = np.linalg.norm(seed)
            aligned = (directions @ (seed/d)) > cos(radians(10/3600))
            keep &= ~(aligned & (np.abs(norms-d) < .02*d))
        self.stars = self.stars[:count]+[s for s, k in zip(self.stars[count:], keep, strict=True) if k]
        self._arrays()

    def __len__(self):
        return len(self.stars)

    def positions_m(self, days_j2000):
        return self.position_j2000_m + self.velocity_m_s*(days_j2000*86400)

    def nearest(self, position_m, current_positions):
        delta = current_positions-np.asarray(position_m)
        return int(np.argmin(np.einsum("ij,ij->i", delta, delta)))

    def find(self, query):
        query = query.strip().casefold()
        if not query:
            return None
        exact = [i for i, star in enumerate(self.stars)
                 if star.name.casefold() == query or star.name.casefold() == "gaia dr3 "+query]
        if exact:
            return exact[0]
        partial = [i for i, star in enumerate(self.stars) if query in star.name.casefold()]
        return partial[0] if len(partial) == 1 else None


def download_gaia(path=CATALOG_PATH):
    from astroquery.gaia import Gaia

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    records = {}
    print("Downloading high-quality Gaia DR3 six-dimensional star sample...", flush=True)
    for limit, selection, ordering in (
        (30000, "parallax >= 2 AND phot_g_mean_mag < 14", "parallax DESC"),
        (15000, "phot_g_mean_mag < 9 AND parallax >= 0.1", "phot_g_mean_mag ASC"),
    ):
        query = BASE_QUERY.format(limit=limit, selection=selection, ordering=ordering)
        table = Gaia.launch_job_async(query, dump_to_file=False).get_results()
        for row in table:
            record = {key: str(row[key]) if not np.ma.is_masked(row[key]) else "" for key in GAIA_COLUMNS}
            if gaia_star(record) is not None:
                records[record["source_id"]] = record
        print(f"Valid unique catalogue rows: {len(records):,}", flush=True)
    if not records:
        raise RuntimeError("Gaia returned no valid stars; existing cache was not replaced")
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=GAIA_COLUMNS)
        writer.writeheader()
        writer.writerows(records.values())
    tmp.replace(path)
    print(f"Saved {len(records):,} Gaia DR3 sources to {path}", flush=True)
    return 0
