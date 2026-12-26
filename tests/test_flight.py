from math import hypot, isclose
from unittest import TestCase

from universe.astronomy.pluto import (
    ecliptic_to_equatorial, equatorial_to_ecliptic, pluto_heliocentric_state,
)
from universe.navigation.flight import FlightState, add, arrival_radius, subtract
from universe.navigation.regions import REGION_WAYPOINTS, heliocentric_region
from universe.navigation.travel import ASTRONOMICAL_UNIT_M, LIGHT_SPEED_M_S


class FlightTests(TestCase):
    def test_manual_three_c_for_one_real_second(self):
        flight = FlightState((0, 0, 0))
        flight.set_speed(3)
        distance = flight.advance(1, (0, 0, 0), 0, flight.manual_direction(1, 0, 0))
        self.assertEqual(distance, 3 * LIGHT_SPEED_M_S)
        self.assertEqual(flight.position_m, (3 * LIGHT_SPEED_M_S, 0, 0))

    def test_diagonal_flight_has_same_speed(self):
        flight = FlightState((0, 0, 0))
        flight.set_speed(0.01)
        moved = flight.advance(1, (0, 0, 0), 0, flight.manual_direction(1, 1, 1))
        self.assertAlmostEqual(hypot(*flight.position_m), moved)

    def test_autopilot_does_not_overshoot_and_holds_target(self):
        flight = FlightState((0, 0, 0))
        flight.set_speed(100000)
        flight.start_autopilot()
        target = (ASTRONOMICAL_UNIT_M, 0.0, 0.0)
        stop_radius = arrival_radius("earth", 6371000)
        flight.advance(1, target, stop_radius)
        self.assertTrue(flight.arrived)
        self.assertFalse(flight.autopilot)
        self.assertAlmostEqual(hypot(*subtract(target, flight.position_m)), stop_radius, places=3)
        old_position = flight.position_m
        new_target = add(target, (1000.0, 2000.0, 3000.0))
        self.assertEqual(flight.advance(1, new_target, stop_radius), 0)
        self.assertEqual(subtract(flight.position_m, old_position), (1000.0, 2000.0, 3000.0))

    def test_autopilot_reaches_region_waypoint_exactly(self):
        flight = FlightState((0, 0, 0))
        flight.set_speed(1000000)
        flight.start_autopilot()
        target = (40 * ASTRONOMICAL_UNIT_M, 0.0, 0.0)
        flight.advance(1, target, 0)
        self.assertTrue(flight.arrived)
        self.assertEqual(flight.position_m, target)

    def test_autopilot_does_not_teleport_at_zero_speed(self):
        flight = FlightState((0, 0, 0))
        flight.set_speed(0)
        flight.start_autopilot()
        flight.advance(60, (10000, 0, 0), 1)
        self.assertFalse(flight.arrived)
        self.assertEqual(flight.position_m, (0, 0, 0))

    def test_frame_rate_independent_cruise(self):
        first = FlightState((0, 0, 0), cruise=True)
        second = FlightState((0, 0, 0), cruise=True)
        first.advance(5.0, (0, 0, 0), 0)
        for _ in range(500):
            second.advance(0.01, (0, 0, 0), 0)
        self.assertTrue(isclose(first.position_m[0], second.position_m[0], rel_tol=1e-13))

    def test_direction_updates_without_position_jump(self):
        flight = FlightState((101, 202, 303))
        flight.orient((0, 1, 0))
        self.assertAlmostEqual(flight.direction[1], 1)
        self.assertEqual(flight.position_m, (101, 202, 303))

    def test_brake_stops_cruise_and_autopilot(self):
        flight = FlightState((0, 0, 0), cruise=True)
        flight.stop()
        flight.advance(100, (100, 0, 0), 0)
        self.assertEqual(flight.position_m, (0, 0, 0))
        self.assertFalse(flight.cruise)

    def test_speed_presets_and_arbitrary_values(self):
        flight = FlightState((0, 0, 0))
        flight.change_speed(True)
        self.assertEqual(flight.speed.light_speed_multiple, 3)
        flight.set_speed(123.456)
        flight.change_speed(True)
        self.assertEqual(flight.speed.light_speed_multiple, 300)
        flight.set_speed(100000)
        self.assertEqual(flight.speed.light_speed_multiple, 100000)
        for invalid in (-1, float("nan"), 1e15):
            with self.assertRaises(ValueError):
                flight.set_speed(invalid)


class RegionTests(TestCase):
    def test_kuiper_waypoint_lies_in_ecliptic_plane(self):
        waypoint = REGION_WAYPOINTS["kuiper-belt"].offset_from_sun((1, 2, 3))
        self.assertAlmostEqual(hypot(*waypoint) / ASTRONOMICAL_UNIT_M, 40)
        self.assertAlmostEqual(equatorial_to_ecliptic(waypoint)[2] / ASTRONOMICAL_UNIT_M, 0)

    def test_oort_waypoint_is_spherical_not_ring(self):
        waypoint = REGION_WAYPOINTS["oort-outer"].offset_from_sun((0, 0, 1))
        self.assertEqual(waypoint, (0, 0, 100000 * ASTRONOMICAL_UNIT_M))

    def test_regions_are_labeled_as_distance_ranges(self):
        self.assertIn("Kuiper belt", heliocentric_region(40, 0))
        self.assertNotIn("Kuiper belt", heliocentric_region(40, 80))
        self.assertIn("Hypothesized", heliocentric_region(7000, 80))


class PlutoOrbitTests(TestCase):
    def test_pluto_uses_elliptical_orbit_and_nonzero_velocity(self):
        for day in (0, 365.25 * 26, 365.25 * 40):
            position, velocity = pluto_heliocentric_state(day)
            self.assertTrue(29 < hypot(*position) / ASTRONOMICAL_UNIT_M < 50)
            self.assertTrue(3500 < hypot(*velocity) < 6500)

    def test_pluto_moves_with_epoch(self):
        first, _ = pluto_heliocentric_state(9850)
        second, _ = pluto_heliocentric_state(9850 + 1 / 1440)
        self.assertTrue(200000 < hypot(*subtract(second, first)) < 400000)

    def test_ecliptic_transform_round_trip(self):
        vector = (1, 2, 3)
        transformed = equatorial_to_ecliptic(ecliptic_to_equatorial(vector))
        for expected, actual in zip(vector, transformed, strict=True):
            self.assertAlmostEqual(expected, actual)


class FlightInstrumentationTests(TestCase):
    def test_distance_counter_tracks_actual_manual_and_cruise_path(self):
        flight = FlightState((0, 0, 0))
        flight.set_speed(0.1)
        flight.advance(2, (0, 0, 0), 0, flight.manual_direction(1, 0, 0))
        flight.cruise = True
        flight.advance(3, (0, 0, 0), 0)
        self.assertAlmostEqual(flight.travelled_m, 0.1 * LIGHT_SPEED_M_S * 5)

    def test_autopilot_progress_and_actual_distance(self):
        flight = FlightState((0, 0, 0))
        flight.set_speed(1)
        target = (10 * LIGHT_SPEED_M_S, 0, 0)
        flight.start_autopilot()
        flight.advance(3, target, 0)
        self.assertAlmostEqual(flight.route_progress(target, 0), 0.3)
        flight.advance(100, target, 0)
        self.assertEqual(flight.route_progress(target, 0), 1.0)
        self.assertEqual(flight.travelled_m, 10 * LIGHT_SPEED_M_S)
        flight.stop()
        self.assertIsNone(flight.route_progress(target, 0))

    def test_target_hold_does_not_count_as_commanded_flight(self):
        flight = FlightState((0, 0, 0))
        flight.set_speed(1)
        flight.start_autopilot()
        flight.advance(1, (1000, 0, 0), 0)
        flight.advance(10, (2000, 0, 0), 0)
        self.assertEqual(flight.position_m, (2000, 0, 0))
        self.assertEqual(flight.travelled_m, 1000)

    def test_radar_range_changes_in_proportion_to_speed(self):
        from universe.navigation.radar import local_radar_range

        slow = local_radar_range(0.1 * LIGHT_SPEED_M_S)
        fast = local_radar_range(LIGHT_SPEED_M_S)
        self.assertEqual(fast, 10 * slow)

    def test_ship_relative_radar_centers_ship_and_moves_target(self):
        from universe.navigation.radar import RadarFrame

        target = (8000, 0, 0)
        start = RadarFrame.at((0, 0, 0), (1, 0, 0), 10000)
        later = RadarFrame.at((4000, 0, 0), (1, 0, 0), 10000)
        self.assertEqual(start.coordinates((0, 0, 0)), (0, 0, 0))
        self.assertEqual(later.coordinates((4000, 0, 0)), (0, 0, 0))
        self.assertEqual(start.coordinates(target), (0, .8, 0))
        self.assertEqual(later.coordinates(target), (0, .4, 0))
        self.assertEqual(later.coordinates((0, 0, 0)), (0, -.4, 0))

    def test_radar_motion_at_point_one_c_is_visible_in_projection(self):
        from universe.navigation.radar import RadarFrame, local_radar_range

        speed = 0.1 * LIGHT_SPEED_M_S
        frame = RadarFrame.at((0, 0, 0), (1, 0, 0), local_radar_range(speed))
        x, y, depth = frame.coordinates((speed * 5, 0, 0))
        self.assertEqual(x, 0)
        self.assertGreater(y, 0.1)
        self.assertEqual(depth, 0)
        self.assertFalse(frame.needs_recenter((speed * 5, 0, 0)))
        self.assertTrue(frame.needs_recenter((frame.radius_m, 0, 0)))

    def test_radar_can_show_vertical_flight(self):
        from universe.navigation.radar import RadarFrame

        frame = RadarFrame.at((0, 0, 0), (0, 0, 1), 10000)
        self.assertEqual(frame.coordinates((0, 0, 5000)), (0, 0.5, 0))


class SmoothArrivalTests(TestCase):
    def test_very_fast_flight_cannot_skip_visible_saturn_approach(self):
        from universe.navigation.flight import approach_duration, arrival_radius
        from universe.astronomy.physical import PHYSICAL_BODIES
        radius = PHYSICAL_BODIES["saturn"].radius_m.value
        stop = arrival_radius("saturn", radius)
        start = stop*10000
        flight = FlightState((start,0,0))
        flight.set_speed(100000)
        flight.start_autopilot()
        flight.advance(1/60, (0,0,0), stop, smooth_approach=True)
        self.assertFalse(flight.arrived)
        self.assertGreater(hypot(*flight.position_m), stop*100)
        duration = approach_duration(hypot(*flight.position_m), stop, flight.speed.meters_per_second)
        self.assertGreater(duration, 4)
        angles = []
        for _ in range(600):
            flight.advance(1/60, (0,0,0), stop, smooth_approach=True)
            if hypot(*flight.position_m) <= stop*128:
                angles.append(radius/hypot(*flight.position_m))
            if flight.arrived:
                break
        self.assertTrue(flight.arrived)
        self.assertGreater(len(angles), 200)
        self.assertLess(max(b/a for a,b in zip(angles,angles[1:])),1.02)
        self.assertAlmostEqual(hypot(*flight.position_m),stop,places=2)

    def test_approach_integrates_real_elapsed_time(self):
        from universe.navigation.flight import approach_step, approach_duration
        initial, stop, speed = 100000., 1000., 1e8
        whole = approach_step(initial,stop,speed,1)
        distance = initial
        for _ in range(60):
            distance -= approach_step(distance,stop,speed,1/60)
        self.assertAlmostEqual(initial-whole,distance,places=7)
        self.assertAlmostEqual(approach_step(initial,stop,speed,approach_duration(initial,stop,speed)+.01),
                               initial-stop, places=5)
        self.assertEqual(approach_step(initial,stop,20.,1),20.)
