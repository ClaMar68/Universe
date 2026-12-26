from importlib.util import find_spec
from unittest import TestCase, skipUnless

import numpy as np

from universe.astronomy.minor_population import MinorPopulation, POPULATIONS
from universe.navigation.travel import ASTRONOMICAL_UNIT_M


class MinorPopulationTests(TestCase):
    def setUp(self):
        self.model = MinorPopulation(count_scale=.1)

    def test_seed_reproducibility_and_different_seeds(self):
        a = self.model.positions_m(9000.5)
        b = MinorPopulation(count_scale=.1).positions_m(9000.5)
        c = MinorPopulation(seed=3, count_scale=.1).positions_m(9000.5)
        np.testing.assert_array_equal(a, b)
        self.assertFalse(np.array_equal(a, c))

    def test_all_groups_stay_within_model_radial_limits(self):
        for epoch in (0., 9834., 19999., -20000.):
            radii = np.linalg.norm(self.model.positions_m(epoch), axis=1)/ASTRONOMICAL_UNIT_M
            for spec in POPULATIONS:
                with self.subTest(group=spec.key, epoch=epoch):
                    values = radii[self.model.groups[spec.key]]
                    self.assertGreaterEqual(values.min(), spec.radial_au[0] - 1e-8)
                    self.assertLessEqual(values.max(), spec.radial_au[1] + 1e-8)

    def test_orbits_advance_in_real_time_and_repeat_after_own_period(self):
        start = self.model.positions_m(9000)
        after = self.model.positions_m(9000 + 1/86400)
        displacement = np.linalg.norm(after-start, axis=1)
        self.assertGreater(displacement.min(), 0)
        self.assertLess(displacement.max(), 100000)
        idx = 15
        period = 2*np.pi/self.model.motion[idx]
        repeated = self.model.positions_m(9000+period)[idx]
        np.testing.assert_allclose(start[idx], repeated, rtol=1e-11, atol=.1)

    def test_outer_cloud_is_not_a_flat_ring(self):
        bounds = self.model.groups["oort-cloud"]
        cos_inc = np.cos(self.model.inc[bounds])
        self.assertLess(abs(cos_inc.mean()), .1)
        self.assertGreater(np.std(cos_inc), .5)

    def test_nearest_object_can_be_selected_in_region(self):
        positions = self.model.positions_m(9834)
        bounds = self.model.groups["kuiper-belt"]
        idx = bounds.start + 10
        self.assertEqual(self.model.nearest(positions[idx], positions, "kuiper-belt"), idx)
        self.assertEqual(self.model.nearest(positions[idx], positions), idx)
        self.assertIn("simulated", self.model.name(idx))
        outer = self.model.nearest(positions[idx], positions, "oort-outer")
        self.assertEqual(self.model.spec(outer).key, "oort-cloud")

    def test_sizes_and_population_count(self):
        self.assertEqual(len(MinorPopulation()), 15000)
        for spec in POPULATIONS:
            sizes = self.model.radius[self.model.groups[spec.key]] / 1000
            self.assertGreaterEqual(sizes.min(), spec.radius_km[0])
            self.assertLessEqual(sizes.max(), spec.radius_km[1])


@skipUnless(find_spec("panda3d"), "Panda3D unavailable")
class MinorGeometryTests(TestCase):
    def test_irregular_body_is_not_a_sphere(self):
        from panda3d.core import GeomVertexReader
        from universe.rendering.minor_field import irregular_node

        node = irregular_node("nucleus", 2)
        reader = GeomVertexReader(node.getGeom(0).getVertexData(), "vertex")
        radii = []
        while not reader.isAtEnd():
            radii.append(reader.getData3f().length())
        self.assertGreater(max(radii)-min(radii), .3)
        self.assertTrue(all(.35 < radius < 1.3 for radius in radii))


@skipUnless(find_spec("panda3d"), "Panda3D unavailable")
class CometDetailTests(TestCase):
    def test_local_kuiper_details_are_visible_and_fade_with_range(self):
        from universe.rendering.minor_field import local_detail_floors
        model = MinorPopulation(count_scale=.01)
        offsets = np.full((len(model),3), 10000*ASTRONOMICAL_UNIT_M)
        bounds = model.groups["kuiper-belt"]
        offsets[bounds.start] = (.2*ASTRONOMICAL_UNIT_M,0,0)
        offsets[bounds.start+1] = (2.*ASTRONOMICAL_UNIT_M,0,0)
        offsets[bounds.start+2] = (6.*ASTRONOMICAL_UNIT_M,0,0)
        offsets[bounds.start+3] = (-.2*ASTRONOMICAL_UNIT_M,0,0)
        floors = local_detail_floors(model, offsets, np.linalg.norm(offsets,axis=1),40,(1,0,0))
        self.assertGreater(floors[bounds.start], .006)
        self.assertGreater(floors[bounds.start], floors[bounds.start+1])
        self.assertEqual(floors[bounds.start+2], 0)
        self.assertEqual(floors[bounds.start+3], 0)

    def test_comets_have_eccentric_orbits_and_tails_only_near_sun(self):
        from universe.rendering.minor_field import comet_activity, dust_tail_node
        model = MinorPopulation(count_scale=.1)
        bounds = model.groups["comets"]
        self.assertTrue(np.all(model.e[bounds] > .3))
        self.assertTrue(np.all(model.a[bounds]*(1-model.e[bounds]) < 4.1))
        self.assertGreater(comet_activity(1), 0)
        self.assertEqual(comet_activity(40), 0)
        self.assertGreater(dust_tail_node("test").getGeom(0).getPrimitive(0).getNumPrimitives(), 0)
