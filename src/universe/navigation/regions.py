from dataclasses import dataclass
from math import hypot

from universe.astronomy.pluto import ecliptic_to_equatorial, equatorial_to_ecliptic
from universe.core.celestial_object import Vector3
from universe.navigation.travel import ASTRONOMICAL_UNIT_M


@dataclass(frozen=True, slots=True)
class RegionWaypoint:
    name: str
    distance_au: float
    ecliptic: bool
    reference: str
    description: str

    def offset_from_sun(self, observer_from_sun: Vector3) -> Vector3:
        if self.ecliptic:
            x, y, _ = equatorial_to_ecliptic(observer_from_sun)
            direction = ecliptic_to_equatorial((x, y, 0.0))
        else:
            direction = observer_from_sun
        length = hypot(*direction)
        if length == 0:
            direction, length = (1.0, 0.0, 0.0), 1.0
        radius_m = self.distance_au * ASTRONOMICAL_UNIT_M
        return tuple((component / length) * radius_m for component in direction)


ASTEROID_REFERENCE = "https://science.nasa.gov/mission/dawn/faq/"
KUIPER_REFERENCE = "https://science.nasa.gov/solar-system/kuiper-belt/facts/"
OORT_REFERENCE = "https://science.nasa.gov/solar-system/oort-cloud/facts/"

REGION_WAYPOINTS = {
    "asteroid-belt": RegionWaypoint("Asteroid belt", 2.7, True, ASTEROID_REFERENCE,
                                   "Waypoint in the main asteroid belt, approx. 2.2-3.2 AU"),
    "kuiper-belt": RegionWaypoint("Kuiper belt", 40.0, True, KUIPER_REFERENCE,
                                 "Waypoint in the main Kuiper belt, approx. 30-50 AU"),
    "scattered-disk": RegionWaypoint("Scattered disk", 100.0, True, KUIPER_REFERENCE,
                                    "Illustrative 100 AU waypoint in the extended region"),
    "oort-inner": RegionWaypoint("Oort cloud (inner)", 5000.0, False, OORT_REFERENCE,
                                 "Hypothesized inner region, approx. 5000 AU"),
    "oort-outer": RegionWaypoint("Oort cloud (outer)", 100000.0, False, OORT_REFERENCE,
                                 "Hypothesized outer region, approx. 100000 AU"),
}


def heliocentric_region(distance_au: float, ecliptic_latitude_deg: float) -> str:
    tolerance = 1e-9 * max(1.0, distance_au)
    if 2.2 - tolerance <= distance_au <= 3.2 + tolerance and abs(ecliptic_latitude_deg) <= 15:
        return "Main asteroid belt distance range"
    if 30 - tolerance <= distance_au <= 50 + tolerance and abs(ecliptic_latitude_deg) <= 30:
        return "Kuiper belt distance range"
    if 50 < distance_au <= 1000 + tolerance:
        return "Trans-Neptunian / scattered-disk distance range"
    if 5000 - tolerance <= distance_au <= 100000 + tolerance:
        return "Hypothesized Oort cloud distance range"
    if distance_au > 100000 + tolerance:
        return "Beyond the approximate Oort cloud"
    return "Interplanetary / interstellar space"
