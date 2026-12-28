import json
import math
from pathlib import Path
import unittest

from genesis.physics import (
    BodyState, CODATA_G, STANDARD_G, PhysicsProfile, NewtonianGravity,
    add, advance, collision, fall_from_rest, force_acceleration, norm,
)

CONFIG = Path(__file__).resolve().parents[1]/"config"


class PhysicsTests(unittest.TestCase):
    def setUp(self):
        self.earth = PhysicsProfile.load(CONFIG/"earth.json")
        self.low = PhysicsProfile.load(CONFIG/"low_gravity.json")

    def test_reference_values(self):
        self.assertEqual(self.earth.gravity.constant, CODATA_G)
        self.assertAlmostEqual(self.earth.surface_gravity, STANDARD_G)
        self.assertFalse(self.earth.modified_constant)

    def test_lower_gravity_keeps_same_law(self):
        self.assertEqual(self.low.gravity, self.earth.gravity)
        self.assertAlmostEqual(self.low.surface_gravity, 1.44)
        self.assertAlmostEqual(self.low.planet.mass_kg/self.earth.planet.mass_kg, 1.44/STANDARD_G)
        self.assertNotEqual(self.earth.fingerprint, self.low.fingerprint)

    def test_gravity_constant_experiment_with_fixed_mass(self):
        profile = json.loads((CONFIG/"earth.json").read_text())
        profile["planet"].pop("surface_gravity_m_s2")
        profile["planet"]["mass_kg"] = self.earth.planet.mass_kg
        profile["constants"]["gravitational_constant_m3_kg_s2"] *= 2
        custom = PhysicsProfile.from_dict(profile)
        self.assertTrue(custom.modified_constant)
        self.assertAlmostEqual(custom.surface_gravity, 2*STANDARD_G)

    def test_ambiguous_planet_rejected(self):
        data = json.loads((CONFIG/"earth.json").read_text())
        data["planet"]["mass_kg"] = 1.
        with self.assertRaises(ValueError):
            PhysicsProfile.from_dict(data)

    def test_invalid_profiles_rejected(self):
        for value in (0, -1, float("nan"), float("inf"), True, "1.44"):
            with self.subTest(value=value):
                data = json.loads((CONFIG/"earth.json").read_text())
                data["planet"]["surface_gravity_m_s2"] = value
                with self.assertRaises(ValueError):
                    PhysicsProfile.from_dict(data)

    def test_unknown_law_rejected(self):
        data = json.loads((CONFIG/"earth.json").read_text())
        data["gravity_law"] = "unknown"
        with self.assertRaises(ValueError):
            PhysicsProfile.from_dict(data)

    def test_inverse_square(self):
        r = self.low.planet.radius_m
        near = self.low.planetary_gravity((r,0,0))
        far = self.low.planetary_gravity((2*r,0,0))
        self.assertAlmostEqual(near[0], -1.44)
        self.assertAlmostEqual(norm(far), norm(near)/4)
        with self.assertRaises(ValueError):
            self.low.planetary_gravity((r/2,0,0))

    def test_newton_third_law(self):
        law = NewtonianGravity()
        f1 = law.attraction(10.,20.,(1.,2.,3.))
        f2 = law.attraction(20.,10.,(-1.,-2.,-3.))
        self.assertEqual(add(f1,f2),(0.,0.,0.))
        self.assertEqual(force_acceleration(2.,(4.,6.,8.)),(2.,3.,4.))

    def test_free_fall_and_mechanical_energy(self):
        for profile in (self.earth, self.low):
            initial = BodyState((0,0,10),(0,0,0),2)
            elapsed, speed = fall_from_rest(10, profile.surface_gravity)
            final = advance(initial, elapsed, lambda _: profile.local_gravity())
            self.assertAlmostEqual(final.position_m[2], 0.)
            self.assertAlmostEqual(final.velocity_m_s[2], -speed)
            self.assertAlmostEqual(final.kinetic_energy, profile.local_potential_energy(2.,10.))

    def test_circular_orbit(self):
        law = self.earth.gravity
        r = self.earth.planet.radius_m * 2
        mu = law.constant*self.earth.planet.mass_kg
        state = BodyState((r,0,0),(0,math.sqrt(mu/r),0),1)
        initial = state.kinetic_energy + law.potential(1, self.earth.planet.mass_kg, r)
        period = 2*math.pi*math.sqrt(r**3/mu)
        for _ in range(1000):
            state = advance(state, period/1000., self.earth.planetary_gravity)
        final = state.kinetic_energy + law.potential(1,self.earth.planet.mass_kg,norm(state.position_m))
        self.assertLess(abs((final-initial)/initial), 1e-8)
        self.assertLess(norm(add(state.position_m,(-r,0,0)))/r, .001)

    def test_collision_conservation(self):
        m1,m2 = 2.,3.
        v1,v2 = (5.,2.,0.),(-2.,-1.,0.)
        before = BodyState((0,0,0),v1,m1),BodyState((0,0,0),v2,m2)
        for e in (0.,.5,1.):
            outcome = collision(m1,m2,v1,v2,(1.,0.,0.),e)
            after = BodyState((0,0,0),outcome.velocity1_m_s,m1),BodyState((0,0,0),outcome.velocity2_m_s,m2)
            for x,y in zip(add(*(b.momentum for b in before)),add(*(b.momentum for b in after))):
                self.assertAlmostEqual(x,y)
            self.assertAlmostEqual(sum(b.kinetic_energy for b in before),
                                   sum(b.kinetic_energy for b in after)+outcome.dissipated_energy_j)

    def test_separating_collision_is_unchanged(self):
        result = collision(1,1,(-1,0,0),(1,0,0),(1,0,0))
        self.assertEqual(result.velocity1_m_s,(-1,0,0))
        self.assertEqual(result.dissipated_energy_j,0.)

    def test_zero_separation_rejected(self):
        with self.assertRaises(ValueError):
            NewtonianGravity().attraction(1,1,(0,0,0))
