from importlib.util import find_spec
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

import numpy as np

from universe.astronomy.physical import PHYSICAL_BODIES
from universe.core.celestial_object import DataQuality
from universe.navigation.travel import ASTRONOMICAL_UNIT_M
from universe.rendering.procedural import procedural_surface
from universe.rendering.scene_math import ViewState, local_direction, relative_units
from universe.rendering.texture_catalog import (
    TEXTURE_SOURCES, asset_source, record_source, recorded_source, valid_texture,
)


class PhysicalPropertiesTests(TestCase):
    def test_known_sizes_and_masses(self):
        self.assertEqual(len(PHYSICAL_BODIES), 56)
        self.assertEqual(PHYSICAL_BODIES["pluto"].radius_m.value, 1188000)
        self.assertAlmostEqual(PHYSICAL_BODIES["earth"].radius_m.value, 6371008.4)
        self.assertAlmostEqual(PHYSICAL_BODIES["moon"].mass_kg.value / 1e24, 0.07346)
        self.assertGreater(PHYSICAL_BODIES["jupiter"].radius_m.value, PHYSICAL_BODIES["earth"].radius_m.value)
        self.assertEqual(PHYSICAL_BODIES["earth"].radius_m.provenance.quality, DataQuality.MEASURED)

    def test_rotation_and_retrograde(self):
        earth = PHYSICAL_BODIES["earth"].rotation
        venus = PHYSICAL_BODIES["venus"].rotation
        self.assertTrue(86100 < earth.period_seconds < 86200)
        self.assertTrue(venus.retrograde)
        self.assertTrue(PHYSICAL_BODIES["uranus"].rotation.retrograde)
        self.assertAlmostEqual(
            (earth.prime_meridian_deg(1 / 86400) - earth.prime_meridian_deg(0)) % 360,
            earth.meridian_rate_deg_day / 86400,
        )

    def test_rotation_basis_is_orthonormal(self):
        for physical in PHYSICAL_BODIES.values():
            basis = physical.rotation.basis(9856.0)
            for axis in basis:
                self.assertAlmostEqual(hypot(*axis), 1.0, places=12)
            self.assertAlmostEqual(sum(a * b for a, b in zip(basis[0], basis[2])), 0.0, places=12)
            self.assertAlmostEqual(np.linalg.det(np.array(basis)), 1.0, places=12)
            self.assertAlmostEqual(local_direction(basis[2], basis)[2], 1.0, places=12)

    def test_rotation_is_absolute(self):
        model = PHYSICAL_BODIES["mars"].rotation
        self.assertEqual(model.basis(1000), model.basis(1000))
        self.assertNotEqual(model.basis(1000), model.basis(1001))


class SceneMathTests(TestCase):
    def test_origin_rebasing_preserves_small_differences(self):
        shared = (1e11, -1e11, 1e11)
        nearby = (shared[0] + 100, shared[1] - 200, shared[2] + 300)
        self.assertEqual(relative_units(nearby, shared, 100), (1.0, -2.0, 3.0))

    def test_camera_distance_units_are_constant_over_zoom(self):
        view = ViewState()
        self.assertAlmostEqual(hypot(*view.camera_position), 10.0)
        view.focus_on("earth", PHYSICAL_BODIES["earth"].radius_m.value)
        self.assertAlmostEqual(hypot(*view.camera_position), 10.0)
        self.assertAlmostEqual(view.distance_m / view.meters_per_unit, 10.0)

    def test_true_size_close_focus(self):
        view = ViewState()
        radius = PHYSICAL_BODIES["earth"].radius_m.value
        view.focus_on("earth", radius)
        self.assertAlmostEqual(radius / view.meters_per_unit, 10.0 / 4.2)
        view.zoom(0.00001, radius)
        self.assertGreater(view.distance_m, radius)

    def test_overview_reset(self):
        view = ViewState()
        view.focus_on("saturn", PHYSICAL_BODIES["saturn"].radius_m.value)
        view.overview()
        self.assertEqual(view.focus, "sun")
        self.assertEqual(view.distance_m, 120 * ASTRONOMICAL_UNIT_M)


class TextureTests(TestCase):
    def test_procedural_is_deterministic(self):
        first = procedural_surface("jupiter", 128, 64)
        self.assertEqual(first.shape, (64, 128, 3))
        self.assertEqual(first.dtype, np.uint8)
        np.testing.assert_array_equal(first, procedural_surface("jupiter", 128, 64))
        self.assertFalse(np.array_equal(first, procedural_surface("saturn", 128, 64)))

    def test_observation_types_are_kept_separate(self):
        for body in ("earth", "moon", "mercury", "mars", "jupiter", "pluto"):
            self.assertEqual(asset_source(body).kind, "map")
        for body in ("venus", "saturn", "uranus", "neptune"):
            self.assertIsNone(asset_source(body))
            self.assertEqual(asset_source(body, "photo").kind, "photo")
        self.assertEqual(asset_source("venus", "radar").kind, "radar")
        self.assertEqual(asset_source("mercury").longitude_offset, 0.5)
        self.assertEqual(len({source.filename for source in TEXTURE_SOURCES}), len(TEXTURE_SOURCES))
        self.assertTrue(all(source.url.startswith("https://") for source in TEXTURE_SOURCES))

    def test_download_metadata_detects_changed_asset(self):
        source = TEXTURE_SOURCES[0]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / source.filename
            path.write_bytes(b"fixture")
            self.assertFalse(recorded_source(source, path))
            record_source(source, path)
            self.assertTrue(recorded_source(source, path))
            path.write_bytes(b"changed")
            self.assertFalse(recorded_source(source, path))


@skipUnless(find_spec("panda3d"), "Panda3D unavailable")
class PandaGeometryTests(TestCase):
    def test_map_and_photo_validation(self):
        from panda3d.core import Filename, PNMImage

        with TemporaryDirectory() as tmp:
            map_path = Path(tmp) / "map.png"
            photo_path = Path(tmp) / "photo.png"
            self.assertTrue(PNMImage(512, 256).write(Filename.fromOsSpecific(str(map_path))))
            self.assertTrue(PNMImage(512, 512).write(Filename.fromOsSpecific(str(photo_path))))
            self.assertTrue(valid_texture(map_path))
            self.assertFalse(valid_texture(photo_path))
            self.assertTrue(valid_texture(photo_path, photo=True))

    def test_sphere_geometry(self):
        from universe.rendering.geometry import sphere_node

        sphere = sphere_node("test", 16, 8)
        geom = sphere.getGeom(0)
        self.assertEqual(geom.getVertexData().getNumRows(), 17 * 9)
        self.assertEqual(geom.getPrimitive(0).getNumPrimitives(), 16 * 2 * 7)

    def test_ring_geometry(self):
        from universe.rendering.geometry import ring_node

        ring = ring_node("test", 32)
        self.assertEqual(ring.getGeom(0).getPrimitive(0).getNumPrimitives(), 32 * 2 * 3)

    def test_panda_quaternion_and_body_texture(self):
        from panda3d.core import Mat3, Quat, Vec3
        from universe.rendering.viewer import body_shader, procedural_texture

        basis = PHYSICAL_BODIES["earth"].rotation.basis(9800)
        rotation = Quat()
        rotation.setFromMatrix(Mat3(*(component for axis in basis for component in axis)))
        transformed = rotation.xform(Vec3(1, 0, 0))
        for expected, actual in zip(basis[0], transformed, strict=True):
            self.assertAlmostEqual(expected, actual, places=5)
        texture = procedural_texture("earth")
        self.assertEqual(texture.getXSize(), 512)
        self.assertEqual(texture.getYSize(), 256)
        self.assertTrue(texture.hasRamImage())
        self.assertIsNotNone(body_shader())


class FlightProjectionTests(TestCase):
    def test_distant_projection_preserves_angular_radius_and_direction(self):
        from universe.rendering.scene_math import projected_sphere
        center, radius, ratio = projected_sphere((1e9,2e9,3e9), (0,0,0), 1e5)
        self.assertAlmostEqual(hypot(*center), 6000)
        self.assertAlmostEqual(radius/hypot(*center), ratio, places=14)
        np.testing.assert_allclose(np.asarray(center)/hypot(*center),
                                   np.array([1,2,3])/np.sqrt(14))

    def test_saturn_apparent_disk_grows_continuously_with_approach(self):
        from universe.rendering.scene_math import projected_sphere
        radius_m = PHYSICAL_BODIES["saturn"].radius_m.value
        angles = []
        for distance in np.geomspace(2e13,7.5*radius_m,100):
            for meters_per_unit in (1e3,1e9,1e12):
                center, radius, ratio = projected_sphere(
                    (distance/meters_per_unit,0,0), (0,0,0), radius_m/meters_per_unit)
                self.assertAlmostEqual(radius/hypot(*center), radius_m/distance, places=11)
            angles.append(ratio)
        self.assertTrue(np.all(np.diff(angles)>0))

    def test_unresolved_planet_hidden_and_larger_disk_resolves_first(self):
        from universe.rendering.scene_math import disk_resolvable, pixel_radius_ratio
        threshold = pixel_radius_ratio(1, 40, 800)
        earth = PHYSICAL_BODIES["earth"].radius_m.value
        moon = PHYSICAL_BODIES["moon"].radius_m.value
        distance = 10e9
        self.assertTrue(disk_resolvable(earth, distance, threshold))
        self.assertFalse(disk_resolvable(moon, distance, threshold))
        self.assertTrue(disk_resolvable(moon, distance/10, threshold))
        self.assertFalse(disk_resolvable(earth, distance*10, threshold))

    def test_display_size_has_no_floor(self):
        from universe.rendering.scene_math import projected_sphere
        center, sphere_radius, ratio = projected_sphere((1e8,0,0), (0,0,0), 10)
        self.assertAlmostEqual(sphere_radius/hypot(*center), 1e-7)
        self.assertAlmostEqual(ratio, 1e-7)

    def test_faint_stars_become_invisible_and_brighten_gradually(self):
        from universe.rendering.galaxy_field import apparent_magnitude, star_brightness
        from universe.astronomy.stellar_catalog import PARSEC_M
        magnitudes = apparent_magnitude(4.83, np.array([100, 25, 10, 5])*PARSEC_M)
        levels = star_brightness(magnitudes)
        self.assertEqual(levels[0], 0)
        self.assertEqual(levels[1], 0)
        self.assertGreater(levels[2], 0)
        self.assertGreater(levels[3], levels[2])
