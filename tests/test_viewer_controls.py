from collections import deque
from importlib.util import find_spec
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

from universe.astronomy.physical import PHYSICAL_BODIES
from universe.rendering.scene_math import ViewState


@skipUnless(find_spec("panda3d"), "Panda3D unavailable")
class ViewerControlsTests(TestCase):
    def setUp(self):
        from direct.showbase.MessengerGlobal import messenger
        from universe.rendering.viewer import SolarSystemViewer

        self.messenger = messenger
        self.viewer = SolarSystemViewer.__new__(SolarSystemViewer)
        viewer = self.viewer
        viewer.held = set()
        viewer.last_control = "Ready"
        viewer.control_foreground = None
        viewer.view = ViewState()
        viewer.flight = None
        viewer.flight_speed_c = 1.0
        viewer.flight_target = "sun"
        viewer.positions = {
            "sun": (0.0, 0.0, 0.0),
            "earth": (1.5e11, 0.0, 0.0),
            "pluto": (6e12, 0.0, 0.0),
        }
        viewer.speed_entry = None
        viewer.reference_image = None
        viewer.reference_caption = None
        viewer.radar_local = True
        viewer.radar_trail = deque(maxlen=300)
        viewer._bind_controls()
        self.addCleanup(viewer.ignoreAll)

    def test_key_press_and_release_are_delivered(self):
        self.messenger.send("arrow_right")
        self.assertIn("arrow_right", self.viewer.held)
        self.assertEqual(self.viewer.last_control, "ARROW_RIGHT")
        self.messenger.send("arrow_right-up")
        self.assertNotIn("arrow_right", self.viewer.held)

    def test_mouse_click_with_empty_visible_groups(self):
        import numpy as np
        from panda3d.core import NodePath, Point2, PerspectiveLens
        from universe.astronomy.nebulae import NEBULAE

        viewer = self.viewer
        viewer.galaxy_overview = False
        viewer.details_open = False
        viewer.cockpit_hidden = True
        viewer.mouseWatcherNode = SimpleNamespace(hasMouse=lambda: True, getMouse=lambda: Point2(0,0))
        viewer.object_info_panel = SimpleNamespace(contains=lambda x,y: False)
        viewer.getAspectRatio = lambda: 1.6
        viewer.win = SimpleNamespace(getYSize=lambda: 800)
        viewer.render = NodePath("test-render")
        viewer.cam = viewer.render.attachNewNode("test-camera")
        viewer.camLens = PerspectiveLens()
        viewer.info_eye_world = np.array([10.,20.,30.])
        viewer.visible_major = set()
        viewer.minor_field = SimpleNamespace(visible_points=np.zeros(0,dtype=bool),detailed_indices=set())
        viewer.minor_positions_m = np.empty((0,3))
        viewer.minor_population = SimpleNamespace(radius=np.empty(0))
        viewer.galaxy_field = SimpleNamespace(visible_catalog=np.zeros(0,dtype=bool),visible_model=np.zeros(0,dtype=bool))
        viewer.star_positions_m = np.empty((0,3))
        viewer.star_catalog = SimpleNamespace(radii_m=np.empty(0))
        viewer.galaxy_positions_m = np.empty((0,3))
        viewer.galaxy_model = SimpleNamespace(radii_m=np.empty(0))
        viewer.extra_field = SimpleNamespace(visible=np.zeros(0,dtype=bool),resolved=set())
        viewer.extra_positions_m = np.empty((0,3))
        viewer.extras = SimpleNamespace(mode=np.empty(0,dtype=str),radius=np.empty(0))
        viewer.nebula_field = SimpleNamespace(nodes={k:SimpleNamespace(isHidden=lambda: True) for k in NEBULAE})
        with patch.object(viewer,"_show_object_info") as show:
            self.messenger.send("mouse1")
            show.assert_not_called()
            viewer.star_positions_m = np.array([[10.,120.,30.]])
            viewer.star_catalog.radii_m = np.array([.01])
            viewer.galaxy_field.visible_catalog = np.array([True])
            self.messenger.send("mouse1")
            show.assert_called_once_with("catalog-star",0)
        self.assertEqual(viewer.last_control,"MOUSE1")

    def test_false_focus_notification_does_not_discard_valid_key_events(self):
        from direct.showbase.ShowBase import ShowBase
        from panda3d.core import WindowProperties

        properties = WindowProperties()
        properties.setForeground(False)
        self.viewer.win = SimpleNamespace(getProperties=lambda: properties)
        with patch.object(ShowBase, "windowEvent"):
            self.viewer.windowEvent(self.viewer.win)
            self.messenger.send("w")
            self.viewer.windowEvent(self.viewer.win)
            self.assertIn("w", self.viewer.held)
            properties.setForeground(True)
            self.viewer.windowEvent(self.viewer.win)
            properties.setForeground(False)
            self.viewer.windowEvent(self.viewer.win)
            self.assertEqual(self.viewer.held, set())

    def test_select_earth_enter_flight_and_autopilot_from_key_events(self):
        self.messenger.send("3")
        self.assertEqual(self.viewer.view.focus, "earth")
        self.messenger.send("f9")
        self.assertIsNotNone(self.viewer.flight)
        self.assertEqual(self.viewer.flight.speed.light_speed_multiple, 1)
        self.messenger.send("f1")
        self.messenger.send("g")
        self.assertTrue(self.viewer.flight.autopilot)
        self.assertEqual(self.viewer.flight_target, "pluto")
        moved = self.viewer.flight.advance(1, self.viewer._target_position(self.viewer.positions),
                                           self.viewer._stop_radius())
        self.assertAlmostEqual(moved, 299792458, places=2)
        self.messenger.send("space")
        self.assertFalse(self.viewer.flight.autopilot)
        self.assertEqual(self.viewer.held, set())

    def test_cruise_enters_flight_from_overview(self):
        self.messenger.send("c")
        self.assertTrue(self.viewer.flight.cruise)
        self.messenger.send("c")
        self.assertFalse(self.viewer.flight.cruise)

    def test_button_and_keyboard_commands_share_dispatch(self):
        self.viewer._invoke_control("3", self.viewer.focus_on, ("earth",))
        self.assertEqual(self.viewer.view.focus, "earth")
        before = self.viewer.view.yaw_deg
        self.viewer._invoke_control("turn right", self.viewer._turn_step, (12, 0))
        self.assertNotEqual(self.viewer.view.yaw_deg, before)
        self.viewer._invoke_control("f7", self.viewer._set_preset_speed, (0.1,))
        self.assertEqual(self.viewer.flight.speed.light_speed_multiple, 0.1)
        self.assertEqual(self.viewer.last_control, "F7")
        self.viewer._invoke_control("r", self.viewer._toggle_radar)
        self.assertFalse(self.viewer.radar_local)

    def test_steering_cancels_autopilot_and_moves_direction(self):
        self.messenger.send("f9")
        self.messenger.send("f1")
        self.messenger.send("g")
        initial = self.viewer.flight.yaw_deg
        self.viewer._steer(12, 0)
        self.assertFalse(self.viewer.flight.autopilot)
        self.assertNotEqual(initial, self.viewer.flight.yaw_deg)

    def test_zoom_in_orbit_and_speed_change_from_overview(self):
        self.messenger.send("3")
        initial = self.viewer.view.distance_m
        self.messenger.send("wheel_up")
        self.assertLess(self.viewer.view.distance_m, initial)
        self.assertGreater(self.viewer.view.distance_m, PHYSICAL_BODIES["earth"].radius_m.value)
        self.messenger.send("page_up")
        self.assertEqual(self.viewer.flight.speed.light_speed_multiple, 8.0)

    def test_select_simulated_body_in_selected_region_and_arrive(self):
        from universe.astronomy.minor_population import MinorPopulation

        viewer = self.viewer
        viewer.minor_population = MinorPopulation(count_scale=.01)
        viewer.minor_positions_m = viewer.minor_population.positions_m(9000)
        self.messenger.send("f3")
        self.messenger.send("n")
        self.assertEqual(viewer.flight_target, "minor-object")
        self.assertEqual(viewer.minor_population.spec(viewer.minor_target_index).key, "kuiper-belt")
        self.assertIn("simulated", viewer._target_name())
        viewer.flight.set_speed(1e8)
        self.messenger.send("g")
        target = viewer._target_position(viewer.positions)
        viewer.flight.advance(1, target, viewer._stop_radius())
        self.assertTrue(viewer.flight.arrived)
        self.assertAlmostEqual(viewer.flight.remaining_m(target, viewer._stop_radius()), 0, places=2)

    def test_stellar_and_galactic_targets_share_flight_navigation(self):
        from universe.astronomy.stellar_catalog import StarCatalog
        from universe.astronomy.galaxy import GalaxyModel
        from universe.navigation.travel import LIGHT_YEAR_M
        from pathlib import Path
        from tempfile import TemporaryDirectory

        viewer = self.viewer
        with TemporaryDirectory() as tmp:
            viewer.star_catalog = StarCatalog(Path(tmp)/"missing.csv")
        viewer.galaxy_model = GalaxyModel(count_scale=.01)
        viewer.galaxy_epoch = 9000
        viewer.star_positions_m = viewer.star_catalog.positions_m(9000)
        viewer.galaxy_positions_m = viewer.galaxy_model.positions_m(9000)
        viewer.galaxy_overview = False
        viewer._select_stellar("catalog-star", viewer.star_catalog.find("Proxima"))
        self.assertEqual(viewer._target_name(),"Proxima Centauri")
        viewer.flight.set_speed(1e10)
        self.messenger.send("g")
        viewer.flight.advance(1,viewer._target_position(viewer.positions),viewer._stop_radius())
        self.assertTrue(viewer.flight.arrived)
        before = viewer.flight.position_m
        self.messenger.send("y")
        self.assertTrue(viewer.galaxy_overview)
        self.assertEqual(viewer.flight.position_m,before)
        self.messenger.send("u")
        self.assertEqual(viewer.flight_target,"galactic-center")
        self.assertFalse(viewer.galaxy_overview)
        self.assertGreater(viewer.flight.remaining_m(viewer._target_position(viewer.positions),
                                                    viewer._stop_radius()),20000*LIGHT_YEAR_M)


    def test_moon_selection_uses_existing_target_and_autopilot(self):
        viewer = self.viewer
        viewer.positions["titan"] = (1.4e12, 1e9, 0)
        viewer._select_moon("titan")
        self.assertEqual(viewer.view.focus, "titan")
        self.assertEqual(viewer._active_body(), "titan")
        self.messenger.send("f9")
        viewer._select_moon("titan")
        self.assertEqual(viewer.flight_target, "titan")
        self.messenger.send("g")
        self.assertTrue(viewer.flight.autopilot)
        self.assertEqual(viewer._target_position(viewer.positions), viewer.positions["titan"])
        self.assertAlmostEqual(viewer._stop_radius(), PHYSICAL_BODIES["titan"].radius_m.value*4.2)



    def test_sunlit_inspection_finishes_facing_existing_body(self):
        import numpy as np
        from universe.astronomy.minor_population import MinorPopulation
        from universe.navigation.flight import FlightState, add
        viewer = self.viewer
        viewer.minor_population = MinorPopulation(count_scale=.001)
        viewer.minor_positions_m = viewer.minor_population.positions_m(9000)
        index = 0
        center = viewer.minor_positions_m[index]
        outward = center/np.linalg.norm(center)
        radius = viewer.minor_population.radius[index]
        viewer.flight = FlightState(tuple(center+outward*20*radius))
        viewer.flight.set_speed(1.)
        viewer.flight_target = "minor-object"
        viewer.minor_target_index = index
        self.messenger.send("shift-g")
        self.assertTrue(viewer.flight.autopilot)
        self.assertEqual(len(viewer.minor_inspection),2)
        for _ in range(120):
            viewer._advance_flight(.5,viewer.positions,(0.,0.,0.))
            if viewer.flight.arrived:
                break
        self.assertTrue(viewer.flight.arrived)
        offset = np.asarray(viewer.flight.position_m)-center
        self.assertGreater(np.dot(-offset/np.linalg.norm(offset),outward),.99)
        self.assertGreater(np.dot(viewer.flight.direction,-offset/np.linalg.norm(offset)),.99)
        self.assertAlmostEqual(np.linalg.norm(offset)/radius,4.2,delta=.1)


    def test_radar_range_cycles_independently_of_speed(self):
        from universe.navigation.travel import LIGHT_YEAR_M
        viewer = self.viewer
        self.messenger.send("f9")
        viewer.flight.set_speed(1e9)
        automatic = viewer._radar_radius()
        self.assertGreater(automatic,100*LIGHT_YEAR_M)
        self.messenger.send("shift-r")
        self.assertEqual(viewer._radar_radius(),100*LIGHT_YEAR_M)
        self.messenger.send("shift-r")
        self.assertEqual(viewer._radar_radius(),LIGHT_YEAR_M)
        viewer.flight.set_speed(1.)
        self.assertEqual(viewer._radar_radius(),LIGHT_YEAR_M)
