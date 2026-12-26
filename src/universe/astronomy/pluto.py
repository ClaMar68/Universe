from math import cos, isfinite, radians, sin, sqrt

from universe.core.celestial_object import DataQuality, Provenance, Vector3
from universe.navigation.travel import ASTRONOMICAL_UNIT_M

PLUTO_ORBIT_SOURCE = Provenance(
    "Standish/JPL approximate Pluto orbit, 1800-2050 (heliocentric fit)",
    DataQuality.INFERRED,
    "https://www.rschr.de/PRPDF/aprx_pos_planets.pdf",
)
PLUTO_ELEMENTS = (
    (39.48211675, 0.24882730, 17.14001206, 238.92903833, 224.06891629, 110.30393684),
    (-0.00031596, 0.00005170, 0.00004818, 145.20780515, -0.04062942, -0.01183482),
)
ECLIPTIC_OBLIQUITY_RAD = radians(23.43928)


def ecliptic_to_equatorial(vector: Vector3) -> Vector3:
    x, y, z = vector
    c, s = cos(ECLIPTIC_OBLIQUITY_RAD), sin(ECLIPTIC_OBLIQUITY_RAD)
    return x, c * y - s * z, s * y + c * z


def equatorial_to_ecliptic(vector: Vector3) -> Vector3:
    x, y, z = vector
    c, s = cos(ECLIPTIC_OBLIQUITY_RAD), sin(ECLIPTIC_OBLIQUITY_RAD)
    return x, c * y + s * z, -s * y + c * z


def pluto_heliocentric_position(tdb_days_since_j2000: float) -> Vector3:
    if not isfinite(tdb_days_since_j2000):
        raise ValueError("A finite TDB epoch is required")
    t = tdb_days_since_j2000 / 36525.0
    if not -2.0 <= t <= 0.51:
        raise ValueError("Pluto approximate orbit is valid for 1800-2050")
    a, e, inc, longitude, perihelion, node = (
        value + rate * t for value, rate in zip(*PLUTO_ELEMENTS, strict=True)
    )
    inc, node, arg_perihelion = radians(inc), radians(node), radians(perihelion - node)
    mean_anomaly = radians((longitude - perihelion + 180.0) % 360.0 - 180.0)
    eccentric_anomaly = mean_anomaly
    for _ in range(20):
        delta = (eccentric_anomaly - e * sin(eccentric_anomaly) - mean_anomaly) / (
            1.0 - e * cos(eccentric_anomaly)
        )
        eccentric_anomaly -= delta
        if abs(delta) < 1e-13:
            break

    x = a * (cos(eccentric_anomaly) - e) * ASTRONOMICAL_UNIT_M
    y = a * sqrt(1.0 - e * e) * sin(eccentric_anomaly) * ASTRONOMICAL_UNIT_M
    xp = cos(arg_perihelion) * x - sin(arg_perihelion) * y
    yp = sin(arg_perihelion) * x + cos(arg_perihelion) * y
    return ecliptic_to_equatorial((
        cos(node) * xp - sin(node) * cos(inc) * yp,
        sin(node) * xp + cos(node) * cos(inc) * yp,
        sin(inc) * yp,
    ))


def pluto_heliocentric_state(tdb_days_since_j2000: float) -> tuple[Vector3, Vector3]:
    half_step = 30.0
    delta_days = half_step / 86400.0
    position = pluto_heliocentric_position(tdb_days_since_j2000)
    past = pluto_heliocentric_position(tdb_days_since_j2000 - delta_days)
    future = pluto_heliocentric_position(tdb_days_since_j2000 + delta_days)
    velocity = tuple((b - a) / (2 * half_step) for a, b in zip(past, future, strict=True))
    return position, velocity
