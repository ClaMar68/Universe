from datetime import datetime, timedelta, timezone
from importlib.util import find_spec
from math import hypot
from unittest import TestCase, skipUnless

from universe.__main__ import format_report
from universe.astronomy.solar_system import (
    BODY_DEFINITIONS,
    AstropyEphemeris,
    SOLAR_SYSTEM_FRAME,
    SolarSystem,
    solar_id,
)
from universe.core.celestial_object import DataQuality, ObjectKind, Provenance, StateVector
from universe.core.relations import RelationKind
from universe.navigation.travel import (
    ASTRONOMICAL_UNIT_M,
    JULIAN_YEAR_SECONDS,
    LIGHT_SPEED_M_S,
    LIGHT_YEAR_M,
    NavigationSpeed,
)

EPOCH = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
TEST_SOURCE = Provenance("Synthetic test fixture", DataQuality.GENERATED)


class FixtureProvider:
    def states_at(self, epoch_utc, bodies):
        return {
            body: StateVector(
                (index * 1000.0, index * 2000.0, 0.0),
                SOLAR_SYSTEM_FRAME,
                epoch_utc,
                TEST_SOURCE,
                (index * 100.0, 0.0, 0.0),
            )
            for index, body in enumerate(bodies)
        }


class SolarSystemTests(TestCase):
    def test_complete_snapshot(self):
        model = SolarSystem(FixtureProvider()).snapshot(EPOCH)
        self.assertEqual(len(model.objects), len(BODY_DEFINITIONS))
        self.assertTrue(all(body.state.epoch_utc == EPOCH for body in model.objects))
        self.assertTrue(all(body.state.frame == SOLAR_SYSTEM_FRAME for body in model.objects))

    def test_moon_orbits_earth(self):
        model = SolarSystem(FixtureProvider()).snapshot(EPOCH)
        relations = model.relations_for(solar_id("moon"))
        self.assertTrue(any(
            relation.kind == RelationKind.ORBITS
            and relation.target_id == solar_id("earth")
            for relation in relations
        ))

    def test_all_states_use_requested_epoch(self):
        system = SolarSystem(FixtureProvider())
        later = EPOCH + timedelta(days=1)
        self.assertTrue(all(
            body.state.epoch_utc == later for body in system.snapshot(later).objects
        ))

    def test_naive_epoch_rejected(self):
        with self.assertRaises(ValueError):
            SolarSystem(FixtureProvider()).snapshot(EPOCH.replace(tzinfo=None))

    def test_report_contains_positions(self):
        report = format_report(SolarSystem(FixtureProvider()).snapshot(EPOCH))
        self.assertIn("X [AU]", report)
        self.assertIn("Earth-Moon barycenter", report)
        self.assertIn("2026-12-26", report)

    def test_incomplete_provider_rejected(self):
        class EmptyProvider:
            def states_at(self, epoch_utc, bodies):
                return {}

        with self.assertRaises(ValueError):
            SolarSystem(EmptyProvider()).snapshot(EPOCH)


@skipUnless(find_spec("astropy"), "Astropy unavailable")
class AstropyIntegrationTests(TestCase):
    def test_earth_sun_and_earth_moon_distances(self):
        snapshot = SolarSystem().snapshot(EPOCH)
        earth = snapshot.get_object(solar_id("earth")).state
        sun = snapshot.get_object(solar_id("sun")).state
        moon = snapshot.get_object(solar_id("moon")).state
        distance_au = earth.distance_to_m(sun) / ASTRONOMICAL_UNIT_M
        self.assertTrue(0.97 < distance_au < 1.03)
        self.assertTrue(350_000_000 < earth.distance_to_m(moon) < 420_000_000)
        relative_velocity = tuple(
            a - b for a, b in zip(earth.velocity_m_s, sun.velocity_m_s, strict=True)
        )
        self.assertTrue(28_000 < hypot(*relative_velocity) < 32_000)

    def test_pluto_approximate_position_and_provenance(self):
        snapshot = SolarSystem(AstropyEphemeris()).snapshot(EPOCH)
        sun = snapshot.get_object(solar_id("sun")).state
        pluto = snapshot.get_object(solar_id("pluto"))
        self.assertEqual(pluto.kind, ObjectKind.DWARF_PLANET)
        self.assertEqual(pluto.state.provenance.quality, DataQuality.INFERRED)
        self.assertIn("Standish/JPL", pluto.state.provenance.source)
        self.assertTrue(29 < sun.distance_to_m(pluto.state) / ASTRONOMICAL_UNIT_M < 50)

    def test_all_new_moons_have_measured_radii_parent_and_movement(self):
        from universe.astronomy.satellites import SATELLITES
        from universe.astronomy.physical import PHYSICAL_BODIES
        from collections import Counter
        self.assertEqual(Counter(m.parent for m in SATELLITES.values()),
                         {"mars":2,"jupiter":9,"saturn":16,"uranus":5,"neptune":8,"pluto":5})
        first = SolarSystem().snapshot(EPOCH)
        second = SolarSystem().snapshot(EPOCH+timedelta(seconds=30))
        for name, moon in SATELLITES.items():
            body = first.get_object(solar_id(name))
            parent = first.get_object(solar_id(moon.parent))
            self.assertEqual(body.kind, ObjectKind.MOON)
            self.assertEqual(body.radius_m.value, moon.radius_km*1000)
            self.assertEqual(body.radius_m.provenance.quality, DataQuality.MEASURED)
            self.assertEqual(body.state.provenance.quality, DataQuality.INFERRED)
            distance = body.state.distance_to_m(parent.state)
            self.assertGreaterEqual(distance, moon.semimajor_km*1000*(1-moon.eccentricity)-1)
            self.assertLessEqual(distance, moon.semimajor_km*1000*(1+moon.eccentricity)+1)
            self.assertGreater(distance, parent.radius_m.value+body.radius_m.value)
            self.assertTrue(any(r.target_id == solar_id(moon.parent) and r.kind == RelationKind.ORBITS
                                for r in first.relations_for(solar_id(name))))
            later = second.get_object(solar_id(name)).state
            later_parent = second.get_object(solar_id(moon.parent)).state
            before_offset = tuple(a-b for a,b in zip(body.state.position_m,parent.state.position_m))
            after_offset = tuple(a-b for a,b in zip(later.position_m,later_parent.position_m))
            self.assertNotEqual(before_offset, after_offset)
        self.assertGreater(PHYSICAL_BODIES["ganymede"].radius_m.value,
                           PHYSICAL_BODIES["mercury"].radius_m.value)
        self.assertIsNone(PHYSICAL_BODIES["nereid"].mass_kg)

    def test_satellite_relative_orbit_repeats_at_its_period(self):
        from universe.astronomy.satellites import SATELLITES
        for moon in SATELLITES.values():
            a = moon.position_m(1000)
            b = moon.position_m(1000+moon.period_days)
            self.assertLess(hypot(*(x-y for x,y in zip(a,b))), .1)

    def test_position_changes_with_epoch(self):
        system = SolarSystem()
        first = system.snapshot(EPOCH).get_object(solar_id("earth")).state
        second = system.snapshot(EPOCH + timedelta(seconds=60)).get_object(
            solar_id("earth")
        ).state
        displacement = hypot(*(
            b - a for a, b in zip(first.position_m, second.position_m, strict=True)
        ))
        self.assertTrue(1_600_000 < displacement < 2_000_000)


class NavigationTests(TestCase):
    def test_three_times_light_speed(self):
        speed = NavigationSpeed(3)
        self.assertEqual(speed.distance_m(1), LIGHT_SPEED_M_S * 3)
        self.assertEqual(speed.displacement_m((0.0, 2.0, 0.0), 1), (0, LIGHT_SPEED_M_S * 3, 0))

    def test_andromeda_travel_time(self):
        distance = 2_500_000 * LIGHT_YEAR_M
        duration = NavigationSpeed(100_000).travel_time_seconds(distance)
        self.assertAlmostEqual(duration / JULIAN_YEAR_SECONDS, 25.0)

    def test_negative_speed_rejected(self):
        with self.assertRaises(ValueError):
            NavigationSpeed(-1)

    def test_stationary_observer(self):
        self.assertEqual(NavigationSpeed(0).distance_m(3600), 0)
        with self.assertRaises(ValueError):
            NavigationSpeed(0).travel_time_seconds(1)

    def test_negative_elapsed_time_rejected(self):
        with self.assertRaises(ValueError):
            NavigationSpeed(1).distance_m(-1)
