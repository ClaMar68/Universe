import os
import sys
import time
import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import numpy as np
from genesis.ecosystem import Ecosystem, GUILDS, SPECS, FOODS
from genesis.world import WorldSettings, generate_world, fingerprint, save_world
from genesis.physics import PhysicsProfile


CONFIG=Path(__file__).resolve().parents[1]/"config"


def fixture():
    w,h=8,6
    n=w*h
    biome=[3]*n
    for y in range(h):
        biome[y*w]=0
        biome[y*w+1]=1
    biome[-1]=8
    river=[int(i%w==2) for i in range(n)]
    return {"meta":{"width":w,"height":h,"seed":19,"start":19,"cell_km":2.,
                    "center_latitude_deg":37.,"fingerprint":"ecology-test"},
            "biome":biome,"temperature":[13.]*n,"rain":[920.]*n,
            "river":river,"flow":[50. if r else 0 for r in river],
            "fertility":[0 if b<=1 else 85 for b in biome],
            "resources":[1 if b==1 or r or i%w==3 else 0 for i,(b,r) in enumerate(zip(biome,river))],
            "habitats":[63 if b>1 else 16 for b in biome]}


class EcosystemTests(unittest.TestCase):
    def test_seed_reproducibility_and_world_immutable(self):
        world=fixture()
        before=fingerprint(world)
        a,b=Ecosystem(world,7),Ecosystem(world,7)
        for _ in range(40):
            a.step()
            b.step()
        for key in ("animals","plants","food","seeds","puddles","eggs","soil"):
            self.assertTrue(np.array_equal(getattr(a,key),getattr(b,key)),key)
        self.assertEqual(before,fingerprint(world))
        self.assertEqual(a.summary(),b.summary())
        self.assertNotEqual(Ecosystem(world,8).summary(),Ecosystem(world,7).summary())
        self.assertGreater(a.nearest_water["center_distance_km"],0)

    def test_seasonal_food_and_no_respawn(self):
        a=Ecosystem(fixture())
        a.animals.fill(0)
        for _ in range(99):
            a.step()
        self.assertEqual(a.food[1:4].sum(),0)
        for _ in range(126):
            a.step()
        self.assertGreater(float(a.food[1].sum()),0)
        self.assertGreater(float(a.food[2].sum()),0)
        a.food[1]=0
        a.plants[1]=0
        a.seeds[1]=0
        for _ in range(30):
            a.step()
        self.assertEqual(a.food[1].sum(),0)
        self.assertEqual(a.plants[1].sum(),0)
        self.assertEqual(a.animals.sum(),0)
        self.assertEqual(a.eggs.sum(),0)

    def test_water_and_habitat(self):
        a=Ecosystem(fixture())
        for _ in range(40):
            a.step()
        for i,spec in enumerate(SPECS):
            bad=(a.water_area==0) if spec.aquatic else ~a.land
            self.assertEqual(float(a.animals[i,:,bad].sum()),0.,GUILDS[i])
        self.assertTrue(np.all(a.surface_water[a.biome==1]>0))
        self.assertTrue(np.all(a.soil<=a.soil_capacity+1e-8))
        self.assertTrue(np.all(a.puddles<=a.puddle_capacity+1e-8))

    def test_finite_nonnegative_and_population_accounting(self):
        a=Ecosystem(fixture())
        initial=a.animals.sum(axis=(1,2))
        for _ in range(2*365):
            a.step()
        for key in ("animals","plants","food","seeds","puddles","snow","soil","eggs","surface_water"):
            values=getattr(a,key)
            self.assertTrue(np.isfinite(values).all(),key)
            self.assertGreaterEqual(float(values.min()),0.,key)
        final=a.animals.sum(axis=(1,2))
        deaths=sum(a.deaths.values())
        self.assertTrue(np.allclose(initial+a.births-deaths,final,atol=1e-5,rtol=1e-9))
        self.assertGreater(a.births[2],0)
        self.assertGreater(a.deaths["predation"][2],0)
        self.assertAlmostEqual(float(a.food[10].sum()),float(a.eggs.sum()*SPECS[3].mass*.38),places=7)

    def test_food_is_consumed_and_cannot_be_spent_twice(self):
        a=Ecosystem(fixture())
        a.food.fill(0)
        a.eggs.fill(0)
        a.animals.fill(0)
        a.food[0,a.start]=1
        a.animals[2,1,a.start]=1000
        a.animals[4,1,a.start]=1000
        before=a.food.sum()
        fed=a._eat()
        self.assertGreater(a.food[0,a.start],0)
        self.assertLess(a.food[0,a.start],before)
        self.assertGreaterEqual(a.food.min(),0)
        self.assertLess(fed[2,a.start],.05)
        self.assertLess(fed[4,a.start],.05)
        a.food.fill(0)
        a.animals[6,1,a.start]=10000
        before=a.animals[2].sum()
        a._eat()
        self.assertLess(a.animals[2].sum(),before)
        self.assertAlmostEqual(before-a.animals[2].sum(),a.deaths["predation"][2])

    def test_water_scarcity_reduces_satisfaction_and_causes_mortality(self):
        a=Ecosystem(fixture())
        a.surface_water.fill(0)
        a.puddles.fill(0)
        water=a._drink()
        self.assertEqual(water[2,a.start],0.)
        before=a.animals[2].sum()
        a._demography(np.ones_like(water),water,np.ones(a.n),np.full(a.n,140.))
        self.assertLess(a.animals[2].sum(),before)
        self.assertGreater(a.deaths["thirst"][2],0.)

    def test_migration_conserves_counts_and_does_not_cross_invalid_cells(self):
        a=Ecosystem(fixture())
        values=np.zeros(a.n)
        values[a.start]=100
        habitat=a.land
        result=a._spread(values,habitat,.25)
        self.assertAlmostEqual(result.sum(),values.sum())
        self.assertAlmostEqual(result[a.start],75.)
        self.assertEqual(result[~habitat].sum(),0)

    def test_extinction_is_not_reversed(self):
        a=Ecosystem(fixture())
        a.animals[6]=0
        a.animals[6,1,a.start]=.2
        a.step()
        self.assertEqual(float(a.animals[6].sum()),0)
        self.assertIn("predators",[x["guild"] for x in a.extinctions])
        for _ in range(45):
            a.step()
        self.assertEqual(float(a.animals[6].sum()),0)

    def test_report_and_state(self):
        with TemporaryDirectory() as output:
            a=Ecosystem(fixture())
            for _ in range(10):
                a.step()
            path=a.save(output,1.)
            report=json.loads(path.read_text())
            self.assertEqual(report["simulated_days"],10)
            self.assertEqual(report["history"][-1]["day"],10)
            self.assertEqual(report["start_region_history"][-1],report["start_region"])
            self.assertEqual(report["world_fingerprint"],"ecology-test")
            self.assertTrue(path.with_name("ecosystem_state.npz").exists())
            with np.load(path.with_name("ecosystem_state.npz"),allow_pickle=False) as data:
                self.assertEqual(int(data["day"]),10)
                self.assertTrue(np.array_equal(data["animals"],a.animals))

    def test_cli_saved_world_is_unchanged(self):
        settings=WorldSettings("Test continent",27,32,32,3.,37.,5.)
        world=generate_world(settings,PhysicsProfile.load(CONFIG/"earth.json"))
        with TemporaryDirectory() as output:
            save_world(world,output)
            saved=Path(output)/"continent.json"
            before=saved.read_bytes()
            r=run([sys.executable,"-m","genesis","--ecosystem","--no-open","--days","3","--seed","9","--output",output],
                  cwd=CONFIG.parent,capture_output=True,text=True,check=True)
            self.assertIn("no humans",r.stdout)
            self.assertEqual(before,saved.read_bytes())
            reports=list(Path(output).glob("ecosystem/*/ecosystem_report.json"))
            self.assertEqual(len(reports),1)
            self.assertEqual(json.loads(reports[0].read_text())["seed"],9)


@unittest.skipUnless(sys.platform=="linux" and os.getenv("GENESIS_RENDER_TESTS")=="1" and find_spec("panda3d"),"optional Linux EGL render test")
class EcosystemViewerTests(unittest.TestCase):
    def test_render_and_worker(self):
        from panda3d.core import PNMImage, loadPrcFileData
        from genesis.ecosystem_viewer import EcosystemViewer
        loadPrcFileData("","load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null\nsync-video false")
        world=generate_world(WorldSettings("Test",44,32,32,5.,37.,12.),PhysicsProfile.load(CONFIG/"earth.json"))
        with TemporaryDirectory() as output:
            observer=EcosystemViewer(world,output,4,12)
            try:
                observer.worker.pause()
                observer.worker.next_day()
                observer._layer(5)
                for _ in range(12):
                    observer.taskMgr.step()
                    time.sleep(.025)
                self.assertTrue(observer.worker.paused)
                self.assertGreaterEqual(observer.worker.snapshot["summary"]["day"],1)
                self.assertEqual(observer.layer,5)
                im=PNMImage()
                self.assertTrue(observer.win.getScreenshot(im))
                self.assertGreater(im.getXSize(),100)
                self.assertTrue(observer.map_texture.hasRamImage())
            finally:
                observer.destroy()
            self.assertTrue(observer.worker.done)
            self.assertIsNone(observer.worker.error)
            self.assertTrue(observer.worker.path.exists())
