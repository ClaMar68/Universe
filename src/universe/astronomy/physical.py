from dataclasses import dataclass
from math import cos, radians, sin

from universe.astronomy.satellites import SATELLITES, SATELLITE_PARAMETERS
from universe.core.celestial_object import DataQuality, Measurement, Provenance, Vector3

JPL_PARAMETERS = Provenance(
    "NASA JPL Solar System Dynamics planetary physical parameters",
    DataQuality.MEASURED,
    "https://ssd.jpl.nasa.gov/planets/phys_par.html",
)
SUN_PARAMETERS = Provenance(
    "NASA NSSDCA Sun Fact Sheet",
    DataQuality.MEASURED,
    "https://nssdc.gsfc.nasa.gov/planetary/factsheet/sunfact.html",
)
MOON_PARAMETERS = Provenance(
    "NASA NSSDCA Moon Fact Sheet",
    DataQuality.MEASURED,
    "https://nssdc.gsfc.nasa.gov/planetary/factsheet/moonfact.html",
)
PLUTO_PARAMETERS = Provenance(
    "NASA NSSDCA Pluto Fact Sheet",
    DataQuality.MEASURED,
    "https://nssdc.gsfc.nasa.gov/planetary/factsheet/plutofact.html",
)
ROTATION_SOURCE = Provenance(
    "NASA JPL NAIF pck00011.tpc, secular orientation terms only",
    DataQuality.INFERRED,
    "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00011.tpc",
)


@dataclass(frozen=True, slots=True)
class RotationModel:
    pole_ra_deg: float
    pole_dec_deg: float
    meridian_deg: float
    meridian_rate_deg_day: float
    pole_ra_rate_deg_century: float = 0.0
    pole_dec_rate_deg_century: float = 0.0

    @property
    def period_seconds(self) -> float:
        return 360.0 / abs(self.meridian_rate_deg_day) * 86400.0

    @property
    def retrograde(self) -> bool:
        return self.meridian_rate_deg_day < 0

    def prime_meridian_deg(self, tdb_days_since_j2000: float) -> float:
        return (self.meridian_deg + self.meridian_rate_deg_day * tdb_days_since_j2000) % 360.0

    def basis(self, tdb_days_since_j2000: float) -> tuple[Vector3, Vector3, Vector3]:
        century = tdb_days_since_j2000 / 36525.0
        ra = radians(self.pole_ra_deg + self.pole_ra_rate_deg_century * century)
        dec = radians(self.pole_dec_deg + self.pole_dec_rate_deg_century * century)
        w = radians(self.prime_meridian_deg(tdb_days_since_j2000))
        q = (-sin(ra), cos(ra), 0.0)
        t = (-sin(dec) * cos(ra), -sin(dec) * sin(ra), cos(dec))
        z = (cos(dec) * cos(ra), cos(dec) * sin(ra), sin(dec))
        x = tuple(cos(w) * a + sin(w) * b for a, b in zip(q, t, strict=True))
        y = tuple(-sin(w) * a + cos(w) * b for a, b in zip(q, t, strict=True))
        return x, y, z


@dataclass(frozen=True, slots=True)
class PhysicalBody:
    radius_m: Measurement
    mass_kg: Measurement | None
    rotation: RotationModel
    atmosphere_color: Vector3
    marker_color: Vector3


def _body(radius_km, mass_1e24, rotation, atmosphere, color, source=JPL_PARAMETERS):
    return PhysicalBody(
        Measurement(radius_km * 1000, source),
        Measurement(mass_1e24 * 1e24, source),
        rotation,
        atmosphere,
        color,
    )


PHYSICAL_BODIES = {
    "sun": _body(695700, 1988400, RotationModel(286.13, 63.87, 84.176, 14.18440),
                 (0.0, 0.0, 0.0), (1.0, 0.76, 0.26), SUN_PARAMETERS),
    "mercury": _body(2439.4, 0.330103, RotationModel(281.0103, 61.4155, 329.5988, 6.1385108, -0.0328, -0.0049),
                     (0.0, 0.0, 0.0), (0.67, 0.63, 0.59)),
    "venus": _body(6051.8, 4.86731, RotationModel(272.76, 67.16, 160.20, -1.4813688),
                   (0.23, 0.16, 0.07), (0.9, 0.75, 0.48)),
    "earth": _body(6371.0084, 5.97217, RotationModel(0.0, 90.0, 190.147, 360.9856235, -0.641, -0.557),
                   (0.10, 0.25, 0.50), (0.23, 0.58, 1.0)),
    "moon": _body(1737.4, 0.07346, RotationModel(269.9949, 66.5392, 38.3213, 13.17635815, 0.0031, 0.0130),
                  (0.0, 0.0, 0.0), (0.73, 0.74, 0.74), MOON_PARAMETERS),
    "mars": _body(3389.50, 0.641691, RotationModel(317.269202, 54.432516, 176.049863, 350.891982443297, -0.10927547, -0.05827105),
                  (0.18, 0.07, 0.025), (0.86, 0.40, 0.21)),
    "jupiter": _body(69911, 1898.125, RotationModel(268.056595, 64.495303, 284.95, 870.536, -0.006499, 0.002413),
                     (0.09, 0.05, 0.025), (0.85, 0.68, 0.48)),
    "saturn": _body(58232, 568.317, RotationModel(40.589, 83.537, 38.90, 810.7939024, -0.036, -0.004),
                    (0.11, 0.09, 0.05), (0.88, 0.75, 0.51)),
    "uranus": _body(25362, 86.8099, RotationModel(257.311, -15.175, 203.81, -501.1600928),
                    (0.05, 0.16, 0.17), (0.49, 0.80, 0.82)),
    "neptune": _body(24622, 102.4092, RotationModel(299.36, 43.46, 249.978, 541.1397757),
                     (0.06, 0.13, 0.24), (0.32, 0.51, 0.88)),
    "pluto": _body(1188, 0.01303, RotationModel(132.993, -6.163, 302.695, 56.3625225),
                   (0.015, 0.03, 0.07), (0.76, 0.65, 0.57), PLUTO_PARAMETERS),
}


for key, satellite in SATELLITES.items():
    host = PHYSICAL_BODIES[satellite.parent]
    ra = satellite.pole_ra_deg if satellite.pole_ra_deg is not None else host.rotation.pole_ra_deg
    dec = satellite.pole_dec_deg if satellite.pole_dec_deg is not None else host.rotation.pole_dec_deg
    PHYSICAL_BODIES[key] = PhysicalBody(
        Measurement(satellite.radius_km*1000, SATELLITE_PARAMETERS),
        Measurement(satellite.gm_km3_s2*1e9/6.67430e-11, SATELLITE_PARAMETERS)
        if satellite.gm_km3_s2 is not None else None,
        RotationModel(ra, dec, satellite.mean_anomaly_deg, 360/satellite.period_days),
        (.22,.12,.04) if key == "titan" else (0.,0.,0.),
        (.78,.65,.42) if key in ("io", "titan") else (.66,.69,.72),
    )
