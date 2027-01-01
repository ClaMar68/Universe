import unittest
import numpy as np
from genesis.ecosystem import Ecosystem
from genesis.weather import river_speed, atmosphere
from genesis.wildlife import TICK
from test_habitat import fixture


class NatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def test_reserved_individuals_and_ledger(self):
        e=Ecosystem(self.world,22)
        w=e.wildlife
        initial=e.population().sum(axis=1)
        self.assertGreater(len(w.agents),0)
        self.assertTrue(np.allclose(e.animals.sum(axis=(1,2))+w.counts(),initial,rtol=0,atol=1e-5))
        frame0=w.frame(0)
        for t in (1,5,15,60,120,300,800):
            w.advance(t)
        frame1=w.frame(800)
        self.assertTrue(any((a.x,a.y)!=(b.x,b.y) for a,b in zip(frame0,frame1)))
        for v in frame1:
            if v.guild==5:
                self.assertLess(float(w.region.river_distance(v.x,v.y)),w.region.site.river_width_m/2)
            else:
                self.assertTrue(w.region.surface_mask(v.x,v.y))
        for _ in range(10):
            e.step()
        self.assertTrue(np.allclose(initial+e.births-sum(e.deaths.values()),e.population().sum(axis=1),rtol=1e-10,atol=1e-5))
        self.assertGreater(w.events["fed"],0)
        self.assertGreater(w.events["learned_food"],0)
        self.assertGreater(w.events["water_found"],0)
        self.assertTrue(np.isfinite(e.food).all())
        self.assertGreaterEqual(float(e.food.min()),0.)

    def test_frame_sampling_does_not_change_controller(self):
        a,b=Ecosystem(self.world,82),Ecosystem(self.world,82)
        for day in range(3):
            for t in (0.,1.,45.,TICK,1800.,12001.,75000.):
                a.wildlife.advance(t)
            a.step()
            b.step()
        self.assertEqual(a.wildlife.report(),b.wildlife.report())
        self.assertTrue(np.array_equal(a.animals,b.animals))
        self.assertTrue(np.array_equal(a.food,b.food))

    def test_selective_frames_and_skipping_unused_frames(self):
        a,b=Ecosystem(self.world,51),Ecosystem(self.world,51)
        for t in (0.,30.,900.,1800.,2500.):
            full=a.wildlife.advance(t)
            self.assertIsNone(b.wildlife.advance(t,return_frame=False))
            self.assertEqual(full,b.wildlife.frame(t))
            for guild in (0,2,3,4,5,6):
                self.assertEqual(tuple(v for v in full if v.guild==guild),b.wildlife.frame(t,guild=guild))
        self.assertEqual(a.wildlife.report(),b.wildlife.report())
        self.assertEqual(a.wildlife.rng.bit_generator.state,b.wildlife.rng.bit_generator.state)
        self.assertTrue(np.array_equal(a.food,b.food))

    def test_local_extinction_not_repopulated_when_continental_stock_zero(self):
        e=Ecosystem(self.world,14)
        w=e.wildlife
        e.animals[2]=0
        w.agents=[v for v in w.agents if v["g"]!=2]
        w.start_day()
        for _ in range(2):
            e.step()
        self.assertEqual(float(e.population()[2].sum()),0.)
        self.assertTrue(all(v.guild!=2 for v in w.frame(0)))

    def test_predator_is_perceived_and_fled(self):
        e=Ecosystem(self.world,44)
        w=e.wildlife
        w.agents=[]
        p=w.land_points[len(w.land_points)//2]
        w._add(2,p,100.)
        w._add(6,p+np.array([2.,0.]),100.)
        w.agents[1]["hunger"]=.8
        w.agents[1]["thirst"]=.1
        w.start_day()
        frames=w.frame(0.)
        self.assertEqual(frames[0].action,"flee")
        self.assertEqual(frames[1].action,"hunt")
        self.assertIsNotNone(w.agents[0]["danger"])

    def test_land_animals_detect_water_and_explore_home_range(self):
        e=Ecosystem(self.world,22)
        w=e.wildlife
        w.agents=[]
        distance=w.region.river_distance(*w.land_points.T)
        idx=int(np.argmin(np.abs(distance-(w.region.site.river_width_m/2+65))))
        p=w.land_points[idx]
        w._add(2,p,100.)
        v=w.agents[0]
        v["thirst"]=.6
        w.start_day()
        self.assertEqual(w.frame(0.)[0].action,"drink")
        v["thirst"]=.0
        v["hunger"]=.0
        v["fatigue"]=.0
        w.start_day()
        self.assertTrue(np.array_equal(v["range_center"],p))

    def test_food_patch_depletion_and_no_automatic_refill(self):
        e=Ecosystem(self.world,22)
        w=e.wildlife
        i=w.home[0]
        self.assertGreater(len(w.food_sites),30)
        idx=next(j for j,p in enumerate(w.food_sites) if p.food==2 and w.food_budget[0][j,2]>0.)
        v=next(v for v in w.agents if v["g"]==2)
        v["hunger"]=1.
        before=float(w.food_budget[0][idx,2])
        total=float(e.food[2,i])
        w._consume(v,2,idx)
        after=float(w.food_budget[0][idx,2])
        self.assertLess(after,before)
        self.assertAlmostEqual(total-e.food[2,i],before-after,places=7)
        w.start_day()
        self.assertAlmostEqual(w.food_budget[0][idx,2],after,places=10)
        e.food[2,i]=0.
        w.start_day()
        self.assertEqual(float(w.food_budget[0][:,2].sum()),0.)

    def test_flow_and_cloud_advection(self):
        self.assertAlmostEqual(river_speed(130.272,45.6547),1.3588,places=3)
        v,x,c=atmosphere(0,0.,0.,.5,19)
        v2,x2,c2=atmosphere(0,1/86400,10.,.8,19)
        self.assertTrue(np.allclose(np.array(x2)-x,v,atol=.001))
        self.assertGreater(c2,c)
        self.assertTrue(.0<c<1.)
        self.assertGreater(river_speed(200,40),river_speed(100,40))

if __name__=="__main__":
    unittest.main()
