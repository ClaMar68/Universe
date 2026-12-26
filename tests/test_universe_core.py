from datetime import datetime, timedelta, timezone
from importlib.util import find_spec
from unittest import TestCase, skipUnless

from universe.core.celestial_object import (
    CelestialObject,
    DataQuality,
    Measurement,
    ObjectKind,
    Provenance,
    ReferenceFrame,
    StateVector,
    VisualKind,
    VisualRepresentation,
)
from universe.core.relations import ObjectRelation, RelationKind, UniverseModel
from universe.core.universe_clock import UniverseClock, utc_from_unix_ns


SOURCE = Provenance("Synthetic test fixture", DataQuality.GENERATED)
EPOCH = datetime(2026, 12, 26, tzinfo=timezone.utc)
FRAME = ReferenceFrame("test:frame", "test:origin", "test:axes")


class ClockTests(TestCase):
    def setUp(self):
        self.wall = 1_700_000_000_000_000_000
        self.mono = 10_000_000_000
        self.clock = UniverseClock(
            wall_clock_ns=lambda: self.wall,
            monotonic_clock_ns=lambda: self.mono,
        )

    def test_one_second_real_time(self):
        self.wall += 1_000_000_000
        self.mono += 1_000_000_000
        sample = self.clock.sample()
        self.assertEqual(sample.elapsed_seconds, 1.0)
        self.assertEqual(sample.wall_clock_adjustment_seconds, 0.0)

    def test_restart_uses_current_wall_time(self):
        self.wall += 86_400_000_000_000
        restarted = UniverseClock(
            wall_clock_ns=lambda: self.wall,
            monotonic_clock_ns=lambda: self.mono,
        )
        self.assertEqual(restarted.sample().utc, utc_from_unix_ns(self.wall))

    def test_wall_clock_correction_does_not_reverse_elapsed_time(self):
        self.wall -= 2_000_000_000
        self.mono += 1_000_000_000
        sample = self.clock.sample()
        self.assertEqual(sample.elapsed_seconds, 1.0)
        self.assertEqual(sample.wall_clock_adjustment_seconds, -3.0)

    def test_monotonic_clock_cannot_reverse(self):
        self.mono -= 1
        with self.assertRaises(RuntimeError):
            self.clock.sample()

    def test_utc_conversion(self):
        self.assertEqual(
            utc_from_unix_ns(1_234_567_890),
            datetime(1970, 1, 1, 0, 0, 1, 234567, tzinfo=timezone.utc),
        )

    @skipUnless(find_spec("astropy"), "Astropy unavailable")
    def test_astronomical_time(self):
        sample = self.clock.sample()
        astronomical = sample.astronomical_time()
        self.assertEqual(astronomical.scale, "utc")
        self.assertEqual(astronomical.tdb.scale, "tdb")
        self.assertEqual(
            astronomical.to_datetime(timezone=timezone.utc), sample.utc
        )


class ModelTests(TestCase):
    def test_unknown_values_are_not_zero(self):
        obj = CelestialObject("test:1", "Test object", ObjectKind.STAR, SOURCE)
        self.assertIsNone(obj.mass_kg)
        self.assertIsNone(obj.radius_m)
        self.assertIsNone(obj.state)

    def test_invalid_mass(self):
        with self.assertRaises(ValueError):
            CelestialObject(
                "test:1", "Test", ObjectKind.PLANET, SOURCE,
                mass_kg=Measurement(-1, SOURCE),
            )

    def test_invalid_uncertainty(self):
        with self.assertRaises(ValueError):
            Measurement(1, SOURCE, uncertainty=-1)

    def test_stable_visual_seed(self):
        a = CelestialObject("test:1", "Old name", ObjectKind.PLANET, SOURCE)
        b = CelestialObject("test:1", "New name", ObjectKind.PLANET, SOURCE)
        self.assertEqual(a.visual_seed, b.visual_seed)

    def test_distance_requires_same_frame_and_epoch(self):
        a = StateVector((0, 0, 0), FRAME, EPOCH, SOURCE)
        b = StateVector((3, 4, 0), FRAME, EPOCH, SOURCE)
        self.assertEqual(a.distance_to_m(b), 5)
        c = StateVector((3, 4, 0), FRAME, EPOCH + timedelta(seconds=1), SOURCE)
        with self.assertRaises(ValueError):
            a.distance_to_m(c)
        d = StateVector((3, 4, 0), ReferenceFrame("f", "o", "a"), EPOCH, SOURCE)
        with self.assertRaises(ValueError):
            a.distance_to_m(d)

    def test_unknown_velocity(self):
        state = StateVector((0, 0, 0), FRAME, EPOCH, SOURCE)
        self.assertIsNone(state.velocity_m_s)

    def test_invalid_position(self):
        with self.assertRaises(ValueError):
            StateVector((float("nan"), 0, 0), FRAME, EPOCH, SOURCE)

    def test_invalid_observed_representation(self):
        with self.assertRaises(ValueError):
            VisualRepresentation(VisualKind.OBSERVED, SOURCE, "fake-map")

    def test_multiple_stars_can_orbit_one_barycenter(self):
        model = UniverseModel()
        for identifier, kind in (
            ("test:a", ObjectKind.STAR),
            ("test:b", ObjectKind.STAR),
            ("test:center", ObjectKind.BARYCENTER),
        ):
            model.add_object(CelestialObject(identifier, identifier, kind, SOURCE))

        for identifier in ("test:a", "test:b"):
            model.add_relation(
                ObjectRelation(identifier, "test:center", RelationKind.ORBITS, SOURCE)
            )

        self.assertEqual(len(model.relations_for("test:center")), 2)

    def test_unknown_relation_endpoint(self):
        model = UniverseModel()
        model.add_object(CelestialObject("test:a", "A", ObjectKind.STAR, SOURCE))
        with self.assertRaises(KeyError):
            model.add_relation(
                ObjectRelation("test:a", "test:b", RelationKind.ORBITS, SOURCE)
            )

    def test_bound_relation_is_undirected(self):
        model = UniverseModel()
        for identifier in ("test:a", "test:b"):
            model.add_object(CelestialObject(identifier, identifier, ObjectKind.STAR, SOURCE))

        model.add_relation(
            ObjectRelation("test:a", "test:b", RelationKind.BOUND_TO, SOURCE)
        )
        with self.assertRaises(ValueError):
            model.add_relation(
                ObjectRelation("test:b", "test:a", RelationKind.BOUND_TO, SOURCE)
            )
