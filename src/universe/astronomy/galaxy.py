import numpy as np

from universe.astronomy.nebulae import ORION
from universe.astronomy.stellar_catalog import SOLAR_RADIUS_M, temperature_colors
from universe.navigation.travel import LIGHT_YEAR_M

GALAXY_RADIUS_LY = 50000.
ORION_CLUSTER_COUNT = 3000
SUN_RADIUS_LY = 26000.
GALACTIC_SPEED_M_S = 220000.
ICRS_TO_GALACTIC = np.array((
    (-0.0548755604, -0.8734370902, -0.4838350155),
    (0.4941094279, -0.4448296300, 0.7469822445),
    (-0.8676661490, -0.1980763734, 0.4559837762),
))
GALACTIC_NORTH = tuple(ICRS_TO_GALACTIC[2])
GALACTIC_EAST = tuple(ICRS_TO_GALACTIC[1])
GALACTIC_TARGETS = {
    "galactic-center": "Galactic center (approximate waypoint)",
    "far-side-disk": "Far-side Milky Way disk (model waypoint)",
}


def truncated_gamma(rng, n, scale, maximum):
    radius = rng.gamma(2.0, scale, n)
    while np.any(radius > maximum):
        mask = radius > maximum
        radius[mask] = rng.gamma(2.0, scale, np.count_nonzero(mask))
    return radius


class GalaxyModel:
    def __init__(self, seed=260126, count_scale=1.0):
        rng = np.random.default_rng(seed)
        n_disk, n_bulge, n_halo = [max(1, round(n*count_scale)) for n in (34000, 6500, 1500)]
        radius = truncated_gamma(rng, n_disk, 9800., GALAXY_RADIUS_LY)
        arm = rng.integers(0, 4, n_disk)
        arm_phase = arm*np.pi/2 + np.log(np.maximum(radius, 1800)/18000)/np.tan(np.deg2rad(12.5))
        arm_noise = rng.normal(0, .15 + 1200/np.maximum(radius, 4000), n_disk)
        theta = np.where(rng.random(n_disk) < .64, arm_phase+arm_noise, rng.uniform(0, 2*np.pi, n_disk))
        z = rng.normal(0, np.where(rng.random(n_disk)<.83, 350., 1500.))
        disk = np.stack((radius*np.cos(theta), radius*np.sin(theta), z), axis=1)
        bulge = rng.normal(size=(n_bulge, 3))*np.array((3800., 1300., 1000.))
        a = np.deg2rad(27.)
        bulge[:, :2] = bulge[:, :2] @ np.array(((np.cos(a), np.sin(a)), (-np.sin(a), np.cos(a))))
        h_radius = np.exp(rng.uniform(np.log(2000.), np.log(50000.), n_halo))
        halo_dir = rng.normal(size=(n_halo, 3))
        halo = halo_dir/np.linalg.norm(halo_dir, axis=1)[:, None]*h_radius[:, None]
        n_orion = max(1, round(ORION_CLUSTER_COUNT*count_scale))
        cluster_rng = np.random.default_rng(seed+731)
        offsets = cluster_rng.normal(size=(n_orion,3))
        offsets /= np.linalg.norm(offsets, axis=1)[:, None]
        cluster_radius = 15.*cluster_rng.beta(1.2, 3.8, n_orion)
        offsets *= cluster_radius[:,None]
        cluster_center = ORION.center_m/LIGHT_YEAR_M @ ICRS_TO_GALACTIC.T + np.array((-SUN_RADIUS_LY,0.,0.))
        orion = cluster_center + offsets @ ICRS_TO_GALACTIC.T
        coords = np.concatenate((disk, bulge, halo, orion))
        outside = np.linalg.norm(coords, axis=1)>GALAXY_RADIUS_LY
        coords[outside] *= (GALAXY_RADIUS_LY/np.linalg.norm(coords[outside], axis=1))[:, None]
        self.xyz_m = coords*LIGHT_YEAR_M
        self.group = np.concatenate((np.zeros(n_disk, int), np.ones(n_bulge, int),
                                     np.full(n_halo, 2, int), np.full(n_orion, 3, int)))
        planar_radius = np.linalg.norm(self.xyz_m[:, :2], axis=1)
        self.omega = -GALACTIC_SPEED_M_S/np.maximum(planar_radius, 2800*LIGHT_YEAR_M)
        self.temperature_k = np.concatenate((
            rng.choice([3100, 4200, 5600, 7800, 13000], n_disk, p=[.38,.22,.21,.13,.06]),
            rng.choice([3400, 4600, 5700], n_bulge, p=[.5,.4,.1]),
            rng.choice([3500, 4800, 6100], n_halo),
            cluster_rng.choice([2800,3400,4400,5600,7600,13000,25000], n_orion,
                               p=[.25,.35,.23,.11,.04,.018,.002]),
        ))
        self.colors = temperature_colors(self.temperature_k)
        self.radii_m = SOLAR_RADIUS_M*np.clip((self.temperature_k/5800.)**2, .12, 12)
        self.luminance = rng.uniform(.25, .75, len(coords))
        self.luminance *= np.where(self.temperature_k >= 7500, 1.25,
                                    np.where(self.temperature_k <= 4200, .60, .85))
        self.luminance[self.group == 1] *= .85
        self.luminance = np.clip(self.luminance, .12, 1.)

    def __len__(self):
        return len(self.xyz_m)

    def sun_galactic_m(self, days_j2000):
        phase = -GALACTIC_SPEED_M_S/(SUN_RADIUS_LY*LIGHT_YEAR_M)*days_j2000*86400
        return np.array((-np.cos(phase), -np.sin(phase), 0.))*SUN_RADIUS_LY*LIGHT_YEAR_M

    def positions_m(self, days_j2000):
        angle = self.omega*days_j2000*86400
        c, s = np.cos(angle), np.sin(angle)
        x, y, z = self.xyz_m.T
        rotated = np.stack((x*c-y*s, x*s+y*c, z), axis=1)
        return (rotated-self.sun_galactic_m(days_j2000)) @ ICRS_TO_GALACTIC

    def velocity_m_s(self, index, days_j2000):
        sun = self.sun_galactic_m(days_j2000)
        sun_omega = -GALACTIC_SPEED_M_S/(SUN_RADIUS_LY*LIGHT_YEAR_M)
        sun_velocity = sun_omega*np.array((-sun[1], sun[0], 0.))
        if index is None:
            return -sun_velocity @ ICRS_TO_GALACTIC
        angle = self.omega[index]*days_j2000*86400
        c, s = np.cos(angle), np.sin(angle)
        x, y, _ = self.xyz_m[index]
        rotated = np.array((x*c-y*s, x*s+y*c, 0.))
        velocity = self.omega[index]*np.array((-rotated[1], rotated[0], 0.))
        return (velocity-sun_velocity) @ ICRS_TO_GALACTIC

    def waypoint_m(self, key, days_j2000):
        v = np.array((40000.*LIGHT_YEAR_M if key == "far-side-disk" else 0., 0., 0.))
        return tuple((v-self.sun_galactic_m(days_j2000)) @ ICRS_TO_GALACTIC)

    def nearest(self, position, current_positions):
        delta = current_positions-np.asarray(position)
        return int(np.argmin(np.einsum("ij,ij->i", delta, delta)))

    def name(self, index):
        if self.group[index] == 3:
            return f"ONC-{index-np.count_nonzero(self.group != 3)+1:05d} (simulated cluster member)"
        return f"MW-{index+1:06d} (simulated)"

