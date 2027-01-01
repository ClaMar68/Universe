import os
import sys
import time
import json
import unittest
from collections import deque
from importlib.util import find_spec
from tempfile import TemporaryDirectory
import numpy as np

from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.population import Population, DAY_SECONDS, offset, distance


class PopulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world))

    def test_separate_learners_and_walkable_cave_exit(self):
        p=self.create()
        a,b=p.people
        self.assertNotEqual(a.bot.seed,b.bot.seed)
        self.assertIsNot(a.bot.weights,b.bot.weights)
        self.assertFalse(a.bot.weights)
        self.assertFalse(b.bot.weights)
        self.assertEqual(p.ledger["plant_kg_removed"],0)
        self.assertEqual(sum(v.carried.sum() for v in p.people),0)
        for v in p.people:
            self.assertTrue(p.nav.sheltered(v.body.position))
            self.assertTrue(p.region.can_stand(*p.nav.xy(v.body.position)))
        start=a.body.position
        todo=deque([start])
        seen={start}
        escaped=False
        while todo:
            c=todo.popleft()
            if not p.nav.sheltered(c):
                escaped=True
                break
            for action in range(4):
                nxt=offset(c,action)
                if nxt not in seen and p.nav.edge(c,action):
                    seen.add(nxt)
                    todo.append(nxt)
        self.assertTrue(escaped)
        self.assertNotEqual(a.body.position,b.body.position)

    def test_exact_food_and_water_debits_cache_and_spoilage(self):
        p=self.create()
        v=p.people[0]
        cell=next(c for c in p.nav.plants if p._plant_stock(c)>.2)
        j=p.nav.plants[cell][0]
        f=p.wildlife.food_sites[j].food
        i=p.wildlife.home[0]
        before_local=p._plant_stock(cell)
        before_macro=float(p.model.food[f,i])
        picked=p._take(cell,.18)
        self.assertAlmostEqual(float(picked.sum()),.18)
        self.assertAlmostEqual(before_local-p._plant_stock(cell),.18)
        self.assertAlmostEqual(before_macro-p.model.food[f,i],.18,places=7)
        v.carried+=picked
        v.body.hunger=.7
        v.body.position=cell
        self.assertAlmostEqual(p._eat(v),.12)
        p.cache[cell]=v.carried.copy()
        v.carried[:]=0
        self.assertAlmostEqual(p._food_at(cell)-p._plant_stock(cell),.06)
        p.wildlife.start_day()
        self.assertAlmostEqual(before_local-p._plant_stock(cell),.18,places=10)
        water=next((x,y) for x in range(-70,70) for y in range(-70,70) if p.nav.drinkable((x,y)))
        v.body.position=water
        v.body.thirst=.55
        i=p.wildlife.home[5]
        before_budget=p.wildlife.water_budget
        before_surface=p.model.surface_water[i]
        self.assertAlmostEqual(p._drink(v),.42,places=7)
        self.assertAlmostEqual(before_budget-p.wildlife.water_budget,.42,places=7)
        self.assertAlmostEqual(before_surface-p.model.surface_water[i],.42,places=6)
        self.assertAlmostEqual(p.ledger["plant_kg_removed"],p.ledger["food_kg_eaten"]+p.cache[cell].sum())
        p.new_day()
        self.assertLess(float(p.cache[cell].sum()),.06)
        self.assertAlmostEqual(p.ledger["plant_kg_removed"],p.ledger["food_kg_eaten"]+p.ledger["food_kg_spoiled"]+p.cache[cell].sum())

    def test_darkness_and_no_global_map_in_memory(self):
        p=self.create()
        v=p.people[0]
        x,y=p.region.xy(p.region.cave_axis(30.),30.)
        cell=p.nav.cell(float(x),float(y))
        self.assertTrue(p.nav.sheltered(cell))
        v.body.position=cell
        v.known_cells.clear()
        v.body.memory.cells.clear()
        v.body.memory.food.clear()
        v.body.memory.water.clear()
        p._sense(v,-20.,())
        self.assertEqual(v.light_band,0)
        self.assertLessEqual(max(distance(cell,c) for c in v.last_visible),2.1)
        self.assertFalse(v.body.memory.water)
        self.assertLess(len(v.known_cells),12)
        self.assertGreater(len(p.nav.plants),70)

    def test_simulation_is_independent_of_sample_frequency(self):
        a,b=self.create(),self.create()
        for t in (1.,12.,31.,55.,62.,95.,100.,123.,170.,299.,460.,987.,1350.,1800.,3600.):
            a.advance(t)
        b.advance(3600.)
        self.assertEqual(a.report(),b.report())
        self.assertTrue(np.array_equal(a.model.food,b.model.food))
        self.assertEqual(a.wildlife.report(),b.wildlife.report())
        for person in a.people:
            self.assertGreater(person.bot.decisions,20)
            self.assertGreater(len(person.bot.weights),20)
            self.assertTrue(a.region.can_stand(*a.nav.xy(person.body.position)))
        self.assertGreater(a.ledger["water_l_drunk"],0.)
        self.assertGreater(a.ledger["food_kg_eaten"],0.)

    def test_death_is_permanent_and_report_records_both_models(self):
        p=self.create()
        person=p.people[0]
        p._death(person,"test")
        pos=person.body.position
        p.advance(1800.)
        self.assertFalse(person.body.alive)
        self.assertEqual(person.body.position,pos)
        self.assertEqual(person.bot.decisions,0)
        self.assertGreater(p.people[1].bot.decisions,0)
        with TemporaryDirectory() as output:
            path=p.save(output,detailed=True)
            report=json.loads(path.read_text())
            self.assertEqual(report["individuals"][0]["death"],"test")
            self.assertTrue((path.parent/"adam-world-model.json").is_file())
            self.assertTrue((path.parent/"eva-world-model.json").is_file())


@unittest.skipUnless(sys.platform=="linux" and os.getenv("GENESIS_RENDER_TESTS")=="1" and find_spec("panda3d"),"optional EGL graphics test")
class PopulationViewerTests(unittest.TestCase):
    def test_community_bodies_follow_and_save(self):
        from panda3d.core import PNMImage, loadPrcFileData
        from genesis.population_viewer import PopulationViewer
        loadPrcFileData("","load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null\nsync-video false\nwin-size 960 600")
        with TemporaryDirectory() as output:
            v=PopulationViewer(fixture(),output,3,None)
            try:
                self.assertEqual(v.worker.speed_index,0)
                self.assertEqual(v.worker.model.calendar_time(0).month,7)
                v.worker.pause()
                from dataclasses import replace
                from genesis.materials import MaterialFrame
                from genesis.solar import sun_state
                original=v.worker.material_frame
                f=v.worker.human_frame[0]
                material=MaterialFrame(999999,"carcass",f.x+2.,f.y+2.,10.,0.,False,0.,"deer",4)
                v.worker.material_frame=(material,)
                v.seek_material()
                v.material_visual.update(v.worker.material_frame,v.camera,0.)
                self.assertIn(material.identity,v.material_visual.nodes)
                covered=replace(f,wrapped_material="hide",wrapped_area=.55,material_hands=(("flint",False),))
                vector,_,_,_=sun_state(v.worker.model.calendar_time(0),float(v.worker.model.latitude[v.worker.model.start]))
                v.human_visuals[0].update(covered,v.region,0.,vector)
                self.assertIsNotNone(v.human_visuals[0].covering)
                self.assertEqual(len(v.human_visuals[0].hand_nodes),1)
                v.worker.material_frame=original
                from genesis.local_weather import WeatherFrame
                fire=WeatherFrame(30.,4.,.95,(3.,1.),True,(0.,0.,0.),((0.,0.,.9),),((0.,0.),),1,1,.1)
                v.weather_visual.update(fire,10.,v.camera)
                self.assertEqual(len(v.weather_visual.nodes),1)
                self.assertEqual(len(v.weather_visual.bolts.getChildren()),1)
                self.assertEqual(len(v.weather_visual.scars.getChildren()),1)
                v.weather_visual.update(WeatherFrame(22.,0.,.2,(1.,0.),False,None,(),((0.,0.),),1,1,.1),12.,v.camera)
                self.assertFalse(v.weather_visual.nodes)
                self.assertEqual(len(v.weather_visual.bolts.getChildren()),0)
                v.worker.faster()
                self.assertEqual(v.worker.speed_index,1)
                v.worker.realtime()
                self.assertEqual(v.worker.speed_index,0)
                v.worker.pause()
                for action in (lambda:v.follow(0),lambda:v.follow(1),v.free,v.cave,v.river,v.food_site,v.home,v.start):
                    action()
                    for _ in range(2):
                        v.taskMgr.step()
                    im=PNMImage()
                    self.assertTrue(v.win.getScreenshot(im))
                from panda3d.core import Point2, Point3, ClockObject
                v.follow(1)
                v.taskMgr.step()
                self.assertIn("Eva",v.human_info.getText())
                self.assertIn("INDIVIDUAL LEARNING",v.resident_info.getText())
                self.assertEqual(v.resident_info.getParent(),v.a2dTopRight)
                self.assertAlmostEqual(v.resident_info.getPos()[0]+v.resident_info.textNode.getWidth()*v.resident_info.getScale()[0],-.055,places=4)
                visual=v.human_visuals[1]
                for i,other in enumerate(v.human_visuals):
                    if i!=1:
                        other.node.hide()
                center=Point3(0.,0.,visual.half_length)
                projected=Point2()
                self.assertTrue(v.camLens.project(v.cam.getRelativePoint(visual.node,center),projected))
                self.assertEqual(v.pick_resident_at(projected[0],projected[1]),1)
                v.free()
                v.taskMgr.step()
                self.assertIn("Population:",v.human_info.getText())
                self.assertTrue(v.resident_info.isHidden())
                v.worker.speed_index=3
                v.worker.paused=False
                v._update_render_limit()
                self.assertEqual(ClockObject.getGlobalClock().getMode(),ClockObject.MLimited)
                v.worker.paused=True
                v._update_render_limit()
                self.assertFalse(v._render_limit)
                v.worker.speed_index=0
                self.assertEqual(len(v.human_visuals),22)
                self.assertTrue(v.human_visuals[20].child)
                self.assertNotEqual(v.human_visuals[0].poses[0].getChild(0).node(),
                                    v.human_visuals[2].poses[0].getChild(0).node())
                v.follow(2)
                v.next_person()
                self.assertEqual(v.tracking,3)
                for _ in range(18):
                    v.next_person()
                self.assertEqual(v.tracking,21)
                v.next_person()
                self.assertEqual(v.tracking,0)
                v._update_people()
                self.assertFalse(any(n.node.isHidden() for n in v.human_visuals))

                v.follow(20)
                v.cycle_person(1)
                self.assertEqual(v.tracking,21)
                self.assertFalse(any(n.node.isEmpty() for n in v.human_visuals))
                for _ in range(3):
                    v.worker.faster()
                v.worker.pause()
                until=time.monotonic()+120
                while v.worker.human_frame[0].decisions<10 and time.monotonic()<until:
                    v.taskMgr.step()
                    if v.worker.error:
                        self.fail(v.worker.error)
                    time.sleep(.025)
                self.assertGreaterEqual(v.worker.human_frame[0].decisions,10)
                from direct.showbase.MessengerGlobal import messenger
                from unittest.mock import patch
                initial_speed=v.worker.speed_index
                initial_pause=v.worker.paused
                initial_time=v.worker.clock
                self.assertFalse(initial_pause)
                self.assertTrue(v.win.isActive())
                with patch.object(v,"_update_people",side_effect=AssertionError("scene updated during graphics standby")):
                    messenger.send("f9")
                    v.taskMgr.step()
                    self.assertTrue(v._graphics_standby.sleeping)
                    self.assertFalse(v.win.isActive())
                    self.assertTrue(v.worker.graphics_idle)
                    self.assertEqual(v._render_limit,5.)
                    until=time.monotonic()+120
                    while (v.worker.clock<=initial_time or not v.worker.graphics_idle_active) and time.monotonic()<until:
                        v.taskMgr.step()
                        if v.worker.error:
                            self.fail(v.worker.error)
                        time.sleep(.025)
                    self.assertGreater(v.worker.clock,initial_time)
                    self.assertTrue(v.worker.graphics_idle_active)
                    self.assertEqual(v.worker.speed_index,initial_speed)
                    self.assertEqual(v.worker.paused,initial_pause)
                old_snapshot=v.worker.snapshot
                messenger.send("f9")
                v.taskMgr.step()
                self.assertFalse(v._graphics_standby.sleeping)
                self.assertTrue(v.win.isActive())
                self.assertFalse(v.worker.graphics_idle)
                self.assertEqual(v._render_limit,15.)
                until=time.monotonic()+120
                while (v.worker.snapshot is old_snapshot or v.worker.graphics_idle_active) and time.monotonic()<until:
                    v.taskMgr.step()
                    if v.worker.error:
                        self.fail(v.worker.error)
                    time.sleep(.025)
                self.assertIsNot(v.worker.snapshot,old_snapshot)
                self.assertFalse(v.worker.graphics_idle_active)
                self.assertEqual(v.worker.speed_index,initial_speed)
                self.assertEqual(v.worker.paused,initial_pause)
            finally:
                v.destroy()
            self.assertIsNone(v.worker.error)
            self.assertTrue(v.worker.path.is_file())
