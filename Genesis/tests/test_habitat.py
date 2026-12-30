import os
import sys
import time
import unittest
from datetime import datetime
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from genesis.world import WorldSettings, generate_world, fingerprint
from genesis.physics import PhysicsProfile
from genesis.habitat import HabitatRegion, select_habitat
from genesis.solar import calendar_time, sun_state, DAY_SECONDS, light_colors, daylight_energy
from genesis.ecosystem import Ecosystem


CONFIG=Path(__file__).resolve().parents[1]/"config"


def fixture():
    return generate_world(WorldSettings.load(CONFIG/"continent.json"),PhysicsProfile.load(CONFIG/"earth.json"))


class SolarTests(unittest.TestCase):
    def test_calendar_leap_and_day_length(self):
        self.assertEqual((calendar_time(1)-calendar_time(0)).total_seconds(),DAY_SECONDS)
        self.assertEqual(calendar_time(730+59).date().isoformat(),"2028-02-29")
        summer=datetime(2026,6,21,12)
        winter=datetime(2026,12,21,12)
        self.assertGreater(sun_state(summer,37)[3],14.)
        self.assertLess(sun_state(winter,37)[3],10.)
        self.assertGreater(sun_state(winter,-37)[3],sun_state(summer,-37)[3])
        self.assertGreater(sun_state(summer,37)[1],sun_state(winter,37)[1])
        self.assertLess(sun_state(summer.replace(hour=0),37)[1],0.)
        self.assertGreater(daylight_energy(summer,np.array([37.]))[0],daylight_energy(winter,np.array([37.]))[0])
        self.assertLess(max(light_colors(-20)[0]),.04)
        self.assertGreater(max(light_colors(35)[0]),.98)


class HabitatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()
        cls.site=select_habitat(cls.world)
        cls.region=HabitatRegion(cls.world,cls.site)

    def test_deterministic_river_site_and_open_cave(self):
        w=self.world
        before=fingerprint(w)
        site=self.site
        r=self.region
        self.assertEqual(site,select_habitat(w))
        self.assertTrue(w["river"][site.river_cell])
        self.assertEqual(w["downstream"][site.river_cell],site.downstream_cell)
        self.assertTrue(30<site.as_dict()["cave_entrance_to_water_m"]<100)
        self.assertTrue(r.can_stand(0,0))
        for n in np.linspace(2,22,25):
            self.assertTrue(r.can_stand(*r.xy(0,n)),n)
        self.assertFalse(r.can_stand(*r.xy(5.,17.)))
        self.assertTrue(r.can_stand(*r.xy(r.cave_axis(25.),25.)))
        self.assertTrue(r.can_stand(*r.xy(r.cave_axis(39.),39.)))
        self.assertFalse(r.can_stand(*r.xy(r.cave_axis(43.),43.)))
        self.assertFalse(r.can_stand(*r.xy(0,r.river_center(0))))
        self.assertLess(float(r.ground(*r.xy(0,r.river_center(0)))),float(r.water_level(0)))
        self.assertEqual(before,fingerprint(w))

    def test_river_reaches_beyond_habitat_and_has_downstream_slope(self):
        r=self.region
        self.assertLess(r.river_extent[0],-1000.)
        self.assertGreater(r.river_extent[1],1000.)
        s=np.linspace(-1800.,1800.,201)
        x,y=r.xy(s,r.river_center(s))
        self.assertTrue(np.all(r.river_active(s)))
        self.assertTrue(np.all(r.elevation(x,y)<r.water_level(s)-1.5))
        self.assertTrue(np.all(np.diff(r.water_level(s))<=1e-10))
        self.assertIn(self.site.river_cell,r.river_cells)
        self.assertIn(self.site.downstream_cell,r.river_cells)

    def test_food_plants_are_distributed_on_dry_land(self):
        r=self.region
        self.assertGreaterEqual(sum(np.hypot(p.x,p.y)<60 for p in r.food_sites),16)
        self.assertEqual(set(p.food for p in r.food_sites),{1,2,3,4})
        for p in r.food_sites:
            self.assertTrue(r.surface_mask(p.x,p.y))
            self.assertTrue(r.can_stand(p.x,p.y))

    def test_ecosystem_and_local_site_are_linked(self):
        e=Ecosystem(self.world)
        self.assertEqual(e.site,self.site)
        self.assertEqual(e.start,int(e.inverse[self.site.cell]))
        self.assertIn("snow",e.snapshot())
        self.assertEqual(e.summary()["date"],"2026-01-01")

    @unittest.skipUnless(find_spec("panda3d"),"optional 3D dependency")
    def test_visible_population_counts_and_extinction(self):
        from genesis.habitat_fauna import local_counts,visual_count
        e=Ecosystem(self.world)
        estimates=local_counts(self.region,e.snapshot(),e)
        self.assertGreater(estimates[2],1.)
        self.assertGreater(estimates[3],.5)
        self.assertGreater(estimates[5],1.)
        self.assertEqual(visual_count(0,.9,24),0)
        self.assertEqual(visual_count(1000,.4,24),24)
        e.animals[2]=0
        e.wildlife.agents=[a for a in e.wildlife.agents if a["g"]!=2]
        self.assertEqual(local_counts(self.region,e.snapshot(),e)[2],0)


@unittest.skipUnless(sys.platform=="linux" and os.getenv("GENESIS_RENDER_TESTS")=="1" and find_spec("panda3d"),"optional Linux EGL render test")
class HabitatViewerTests(unittest.TestCase):
    def test_cave_river_wildlife_and_clock(self):
        from panda3d.core import PNMImage, loadPrcFileData
        from genesis.ecosystem_viewer import EcosystemViewer
        loadPrcFileData("","load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null\nsync-video false")
        with TemporaryDirectory() as output:
            viewer=EcosystemViewer(fixture(),output,3,None)
            try:
                viewer.worker.pause()
                viewer.worker.clock=(0,4/24)
                self.assertTrue(viewer.local_mode)
                self.assertGreater(viewer.movement_speed(.005),.0015)
                for action in (viewer.start,viewer.cave,viewer.river,viewer.wildlife,viewer.food_site):
                    action()
                    for _ in range(3):
                        viewer.taskMgr.step()
                    self.assertTrue(viewer.local_mode)
                    im=PNMImage()
                    self.assertTrue(viewer.win.getScreenshot(im))
                    self.assertGreater(im.getXSize(),100)
                self.assertGreater(len(viewer.fauna.visible_land()),0)
                self.assertGreater(viewer.fauna.visible[5],0)
                viewer.worker.clock=(0,17/24)
                viewer._solar_view()
                self.assertLess(viewer.sunlight,.1)
                viewer.worker.clock=(0,4/24)
                viewer._solar_view()
                self.assertGreater(viewer.sunlight,.8)
                viewer.home()
                self.assertFalse(viewer.local_mode)
                self.assertTrue(viewer.local_scene.isHidden())
                viewer.start()
                self.assertFalse(viewer.local_scene.isHidden())
            finally:
                viewer.destroy()
            self.assertIsNone(viewer.worker.error)
