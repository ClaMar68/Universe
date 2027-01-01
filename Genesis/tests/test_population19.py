import json
import os
from tempfile import TemporaryDirectory
from time import monotonic,sleep
import unittest

from genesis.foresight import Foresight
from genesis.population_runtime import PopulationWorker,make_population
from genesis.population import WRAP_MATERIAL, PICK_MATERIAL, TASTE_MATERIAL, STEP
from test_habitat import fixture


class ForesightTests(unittest.TestCase):
    def context(self,local=0,first=0,burning=0):
        c=[0]*20
        c[6],c[7],c[12]=local,first,burning
        return tuple(c)

    def test_forecast_requires_individual_observations(self):
        a,b=Foresight(),Foresight()
        start=(.3,.4,.5,.1,0.)
        self.assertEqual(a.forecast(start),start)
        for _ in range(30):
            a.observe_needs(start,(.3003,.4005,.5002,.1001,0.))
        forecast=a.forecast(start)
        self.assertGreater(forecast[1],.5)
        self.assertGreater(forecast[0],.3)
        self.assertEqual(b.forecast(start),start)
        self.assertLessEqual(max(x-y for x,y in zip(forecast,start)),.24)

    def test_observed_transitions_and_practical_reproduction(self):
        memory=Foresight()
        local,held=self.context(local=9),self.context(first=9)
        allowed=[True]*32
        self.assertIsNone(memory.useful_practice(local,allowed,0))
        memory.observe_transition(PICK_MATERIAL,local,held)
        key=memory.remember(WRAP_MATERIAL,held,"wrapped",(0,0),1,heat_gain=3.)
        self.assertEqual(memory.useful_practice(local,allowed,2),(key,"prepare",PICK_MATERIAL,None))
        self.assertEqual(memory.useful_practice(held,allowed,3),(key,"repeat",WRAP_MATERIAL,None))
        memory.attempt(key,"repeat",3)
        memory.outcome(key,False,4)
        self.assertEqual(memory.stats["practical_reproductions"],0)
        memory.outcome(key,True,5)
        self.assertEqual(memory.stats["practical_reproductions"],1)

    def test_food_and_delayed_heat_only_from_observation(self):
        memory=Foresight()
        held=self.context(first=9)
        allowed=[True]*32
        key=memory.remember(TASTE_MATERIAL,held,"tasted",(0,0),10,need_relief=(.12,0.,0.,0.,0.))
        self.assertEqual(memory.useful_practice(held,allowed,11,(.6,0.,0.,0.,0.))[0],key)
        heat=memory.remember(WRAP_MATERIAL,held,"changed",(0,0),10)
        memory.watch_effect(heat,(0,0),0.,10)
        memory.observe_delayed((1,0),4.,11)
        self.assertEqual(memory.practices[heat].heat_gain,0.)
        memory.watch_effect(heat,(0,0),0.,12)
        memory.observe_delayed((0,0),3.,13)
        self.assertEqual(memory.practices[heat].heat_gain,3.)
        memory.remember_warm_place((0,0),3.,13)
        memory.remember_warm_place((0,0),0.,14)
        self.assertFalse(memory.warm_places)

    def test_separate_process_and_saved_model_matches_headless(self):
        world=fixture()
        with TemporaryDirectory() as output:
            worker=PopulationWorker(world,output,2,20334247)
            worker.start()
            try:
                worker.speed_index=7
                worker.paused=False
                until=monotonic()+120
                while monotonic()<until:
                    worker.poll()
                    if worker.error:
                        self.fail(worker.error)
                    if worker.ready and worker.human_frame[0].decisions>=10:
                        break
                    sleep(.05)
                self.assertTrue(worker.ready)
                self.assertNotEqual(worker.process.pid,os.getpid())
                self.assertGreaterEqual(worker.human_frame[0].decisions,10)
                worker.pause()
                worker.poll()
                self.assertTrue(worker.paused)
                worker.realtime()
                self.assertEqual(worker.speed_index,0)
                self.assertFalse(worker.paused)
                worker.pause()
            finally:
                worker.stop()
            self.assertIsNone(worker.error)
            self.assertTrue(worker.path.is_file())
            data=json.loads(worker.path.read_text())
            self.assertEqual(data["performance"]["simulation_pid"],worker.process.pid)
            self.assertGreater(data["performance"]["ticks"],0)
            self.assertEqual(data["day"],0)
            _,reference=make_population(world,20334247)
            reference.advance(data["local_second"])
            self.assertEqual(data["development"],reference.progress()["development"])
            self.assertEqual(data["fire"],reference.progress()["fire"])
            self.assertEqual(data["community"],reference.progress()["community"])


if __name__=="__main__":
    unittest.main()
