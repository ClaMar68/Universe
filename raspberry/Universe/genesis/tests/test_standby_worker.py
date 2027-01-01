import time
import json
import unittest
from tempfile import TemporaryDirectory

from genesis.population_runtime import PopulationWorker
from test_habitat import fixture


class StandbyWorkerTests(unittest.TestCase):
    def wait_for(self,worker,predicate):
        limit=time.monotonic()+120
        while time.monotonic()<limit:
            worker.poll()
            self.assertIsNone(worker.error)
            if predicate():
                return
            time.sleep(.05)
        self.fail("worker did not publish the expected state")

    def test_graphics_state_does_not_change_learner_time_or_pause(self):
        with TemporaryDirectory() as output:
            worker=PopulationWorker(fixture(),output,2,20334247)
            worker.start()
            try:
                worker.speed_index=7
                worker.paused=False
                self.wait_for(worker,lambda:worker.ready)
                begin=worker.clock
                worker.set_graphics_idle(True)
                self.wait_for(worker,lambda:worker.graphics_idle_active and worker.clock>begin)
                self.assertEqual(worker.speed_index,7)
                self.assertFalse(worker.paused)
                old_snapshot=worker.snapshot
                old_material=worker.material_frame
                worker.set_graphics_idle(False)
                self.wait_for(worker,lambda:not worker.graphics_idle_active and worker.snapshot is not old_snapshot and worker.material_frame is not old_material)
                self.assertEqual(worker.speed_index,7)
                self.assertFalse(worker.paused)
            finally:
                worker.stop()
            self.assertIsNone(worker.error)
            self.assertTrue(worker.path.is_file())
            perf=json.loads(worker.path.read_text(encoding="utf-8"))["performance"]
            self.assertEqual(perf.get("graphics_idle_ticks",0)+perf.get("graphics_active_ticks",0),perf["ticks"])
            self.assertGreater(perf.get("graphics_idle_ticks",0),0)
            self.assertGreater(perf.get("graphics_idle_advance_wall_seconds",0),0)
            self.assertGreater(perf.get("graphics_idle_frames",0),0)


if __name__=="__main__":
    unittest.main()
