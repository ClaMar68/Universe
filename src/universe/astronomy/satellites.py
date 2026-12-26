from dataclasses import dataclass
from math import cos, sin, radians, pi

from universe.astronomy.pluto import ecliptic_to_equatorial
from universe.core.celestial_object import DataQuality, Provenance

SATELLITE_PARAMETERS = Provenance(
    "NASA JPL planetary satellite physical parameters",
    DataQuality.MEASURED, "https://ssd.jpl.nasa.gov/sats/phys_par/",
)
SATELLITE_ORBITS = Provenance(
    "NASA JPL planetary satellite mean elements; fixed Keplerian approximation",
    DataQuality.INFERRED, "https://ssd.jpl.nasa.gov/sats/elem/sep.html",
)


@dataclass(frozen=True, slots=True)
class Satellite:
    parent: str
    radius_km: float
    gm_km3_s2: float | None
    semimajor_km: float
    eccentricity: float
    argument_deg: float
    mean_anomaly_deg: float
    inclination_deg: float
    node_deg: float
    period_days: float
    pole_ra_deg: float | None
    pole_dec_deg: float | None
    epoch_days: float = 0.0

    def position_m(self, days_j2000):
        m = radians(self.mean_anomaly_deg) + 2*pi*((days_j2000-self.epoch_days)/self.period_days % 1)
        m %= 2*pi
        e = self.eccentricity
        ea = m if e < .8 else pi
        for _ in range(15):
            ea -= (ea-e*sin(ea)-m)/(1-e*cos(ea))
        a = self.semimajor_km*1000
        x, y = a*(cos(ea)-e), a*(1-e*e)**.5*sin(ea)
        w, i, node = map(radians, (self.argument_deg, self.inclination_deg, self.node_deg))
        u, v = cos(w)*x-sin(w)*y, sin(w)*x+cos(w)*y
        xyz = (cos(node)*u-sin(node)*cos(i)*v,
               sin(node)*u+cos(node)*cos(i)*v, sin(i)*v)
        if self.pole_ra_deg is None:
            return ecliptic_to_equatorial(xyz)
        ra, dec = map(radians, (self.pole_ra_deg, self.pole_dec_deg))
        basis = ((-sin(ra), cos(ra), 0.),
                 (-cos(ra)*sin(dec), -sin(ra)*sin(dec), cos(dec)),
                 (cos(ra)*cos(dec), sin(ra)*cos(dec), sin(dec)))
        return tuple(sum(value*axis[k] for value, axis in zip(xyz, basis, strict=True))
                     for k in range(3))

    def state_m(self, days_j2000):
        p = self.position_m(days_j2000)
        dt = 1/86400
        before, after = self.position_m(days_j2000-dt), self.position_m(days_j2000+dt)
        return p, tuple((b-a)/2 for a, b in zip(before, after, strict=True))


SATELLITES = {
    "phobos": Satellite("mars", 11.08, .0007087, 9375, .015, 216.3, 189.7, 1.1, 169.2, .3187, 317.7, 52.9),
    "deimos": Satellite("mars", 6.2, .0000962, 23457, 0, 0, 205, 1.8, 54.3, 1.2625, 316.6, 53.5),
    "io": Satellite("jupiter", 1821.49, 5959.91547, 421800, .004, 49.1, 330.9, 0, 0, 1.762732, 268.1, 64.5),
    "europa": Satellite("jupiter", 1560.8, 3202.71210, 671100, .009, 45, 345.4, .5, 184, 3.525463, 268.1, 64.5),
    "ganymede": Satellite("jupiter", 2631.2, 9887.83275, 1070400, .001, 198.3, 324.8, .2, 58.5, 7.155588, 268.2, 64.6),
    "callisto": Satellite("jupiter", 2410.3, 7179.28340, 1882700, .007, 43.8, 87.4, .3, 309.1, 16.690440, 268.7, 64.8),
    "amalthea": Satellite("jupiter", 83.5, .16456, 181400, .003, 180.1, 310.6, .4, 282.9, .499918, 268.1, 64.5),
    "thebe": Satellite("jupiter", 49.3, .03015, 221900, .018, 26.6, 182.1, 1.1, 340.4, .676105, 268.1, 64.5),
    "adrastea": Satellite("jupiter", 8.2, .00014, 129000, 0, 0, 214.5, 0, 0, .298260, 268.1, 64.5),
    "metis": Satellite("jupiter", 21.5, .00250, 128000, 0, 0, 166, 0, 0, .294779, 268.1, 64.5),
    "himalia": Satellite("jupiter", 85, .15155, 11439000, .160, 321.1, 78.3, 28.4, 64.2, 249.9090, None, None),
    "mimas": Satellite("saturn", 198.2, 2.50349, 186000, .020, 160.4, 275.3, 1.6, 66.2, .942422, 40.6, 83.5),
    "enceladus": Satellite("saturn", 252.1, 7.21037, 238400, .005, 119.5, 57, 0, 0, 1.370218, 40.6, 83.5),
    "tethys": Satellite("saturn", 531.1, 41.21353, 295000, .001, 335.3, 0, 1.1, 273, 1.887802, 40.6, 83.5),
    "dione": Satellite("saturn", 561.4, 73.11607, 377700, .002, 116, 212, 0, 0, 2.736916, 40.6, 83.5),
    "rhea": Satellite("saturn", 763.5, 153.94175, 527200, .001, 44.3, 31.5, .3, 133.7, 4.517503, 40.6, 83.5),
    "titan": Satellite("saturn", 2574.76, 8978.13710, 1221900, .029, 78.3, 11.7, .3, 78.6, 15.945448, 36.4, 84),
    "hyperion": Satellite("saturn", 135, .37049, 1481500, .105, 214, 122.9, .6, 87.1, 21.276658, 40.2, 83.6),
    "iapetus": Satellite("saturn", 734.3, 120.51511, 3561700, .028, 254.5, 74.8, 7.6, 86.5, 79.331002, 288.7, 78.9),
    "phoebe": Satellite("saturn", 106.5, .55479, 12929400, .164, 240.3, 308, 175.2, 192.7, 550.303910, 276, 67.5),
    "janus": Satellite("saturn", 89.2, .12662, 151500, .007, 11.1, 111.7, .2, 159.9, .697353, 40.6, 83.5),
    "epimetheus": Satellite("saturn", 58.2, .03514, 151400, .020, 96.3, 197.2, .3, 189.8, .697012, 40.6, 83.5),
    "helene": Satellite("saturn", 18, .00048, 377600, .007, 194.3, -64.5, .2, 260.8, 2.736916, 40.6, 83.5),
    "atlas": Satellite("saturn", 15.1, .00037, 137700, .001, 82.3, 289.1, 0, 0, .604602, 40.6, 83.5),
    "prometheus": Satellite("saturn", 43.1, .01071, 139400, .002, 341.9, 135.4, 0, 0, .615878, 40.6, 83.5),
    "pandora": Satellite("saturn", 40.6, .00926, 141700, .004, 217.9, 123.9, 0, 0, .631369, 40.6, 83.5),
    "pan": Satellite("saturn", 14, .00028, 133600, 0, 0, 146.6, 0, 0, .575051, 40.6, 83.5),
    "ariel": Satellite("uranus", 578.9, 83.5, 190929, .001, 9.6, 193.5, 0, 0, 2.520379, 77.3, 15.2),
    "umbriel": Satellite("uranus", 584.7, 85.1, 265986, .004, 183.4, 253, .1, 174.8, 4.144177, 77.3, 15.2),
    "titania": Satellite("uranus", 788.9, 226.9, 436298, .002, 184, 68.1, .1, 29.5, 8.705869, 77.3, 15.2),
    "oberon": Satellite("uranus", 761.4, 205.3, 583511, .002, 132.2, 143.6, .1, 76.8, 13.463237, 77.3, 15.2),
    "miranda": Satellite("uranus", 235.8, 4.3, 129846, .001, 154.8, 73, 4.4, 100.9, 1.413479, 77.3, 15.2),
    "triton": Satellite("neptune", 1352.6, 1428.49546, 354800, 0, 0, 63, 157.3, 177.7, 5.8792, 299.36, 43.46),
    "nereid": Satellite("neptune", 170, None, 5513900, .751, 296.8, 318.5, 5.1, 319.5, 360.133039, None, None, 7304.5),
    "naiad": Satellite("neptune", 29, .00853, 48300, .001, 144.5, 6.1, 4.7, 38.7, .2951, 299.36, 43.46),
    "thalassa": Satellite("neptune", 40, .02359, 50100, .001, 223.6, 3, .2, 124.7, .3118, 299.36, 43.46),
    "despina": Satellite("neptune", 74, .11673, 52600, .001, 182.1, 354.1, 0, 0, .3347, 299.36, 43.46),
    "galatea": Satellite("neptune", 79, .18990, 62000, .001, 113.9, 12, 0, 0, .4292, 299.36, 43.46),
    "larissa": Satellite("neptune", 96, .25484, 73600, .001, 222, 215.1, .2, 317.4, .5549, 299.36, 43.46),
    "proteus": Satellite("neptune", 208, 2.58342, 117700, .001, 357.2, 297.4, .6, 355.5, 1.1229, 299.36, 43.46),
    "charon": Satellite("pluto", 606, 106.1, 19600, 0, 0, 304.1, 0, 0, 6.387222, 132.993, -6.163),
    "styx": Satellite("pluto", 5.2, None, 43200, .025, 322.5, 358.1, 0, 0, 20.16, 132.993, -6.163),
    "nix": Satellite("pluto", 18, .0015, 49300, .015, 31.4, 338.2, 0, 0, 24.85, 132.993, -6.163),
    "kerberos": Satellite("pluto", 6, None, 58300, .010, 32.1, 276.1, .4, 314.3, 32.17, 132.993, -6.163),
    "hydra": Satellite("pluto", 18.5, .0020, 65200, .009, 139.3, 335, .3, 114.3, 38.20, 132.993, -6.163),
}
