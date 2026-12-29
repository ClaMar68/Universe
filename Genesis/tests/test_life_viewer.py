import os
import sys
import tempfile
import unittest
import time
from unittest.mock import patch
from functools import partial
from importlib.util import find_spec


@unittest.skipUnless(sys.platform == "linux" and os.getenv("GENESIS_RENDER_TESTS") == "1"
                     and find_spec("panda3d"), "optional Panda3D EGL render test")
class LifeViewerTests(unittest.TestCase):
    def test_graphical_benchmark(self):
        from panda3d.core import PNMImage, loadPrcFileData
        from genesis.life_benchmark import memory_bytes, finish_graphical_report
        from genesis.life_seeds import LifeSeeds
        from genesis.life_viewer import LifeViewer
        loadPrcFileData("", "load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null")
        quick = partial(finish_graphical_report,episodes=1)
        with tempfile.TemporaryDirectory() as output, patch('genesis.life_viewer.finish_graphical_report',quick):
            viewer = LifeViewer(output, memory_bytes(), decisions=75, tick_interval=0., seeds=LifeSeeds.fixed())
            try:
                deadline = time.monotonic()+120
                while not viewer.done and time.monotonic() < deadline:
                    viewer.taskMgr.step()
                self.assertTrue(viewer.done)
                self.assertEqual(viewer.pair.ticks,75)
                self.assertIsNotNone(viewer.report_future)
                viewer.change_speed()
                self.assertEqual(viewer.tick_interval,.35)
                viewer.tick_interval = 0.
                for _ in range(5):
                    viewer.taskMgr.step()
                self.assertEqual(viewer.pair.ticks,80)
                viewer.toggle_live()
                while viewer.report is None and not viewer.report_error and time.monotonic() < deadline:
                    viewer.taskMgr.step()
                    time.sleep(.005)
                self.assertIsNotNone(viewer.report)
                self.assertEqual(viewer.report["mode"], "3d")
                self.assertEqual(viewer.report["graphics"]["frames"],75)
                self.assertEqual(viewer.report["training_world_ticks"],75)
                self.assertEqual(viewer.pair.ticks,80)
                viewer.toggle_live()
                self.assertEqual(len(viewer.arena.people), 2)
                self.assertEqual(set(viewer.arena.animal_nodes), {"cat", "lion"})
                self.assertFalse(viewer.arena.shelter_node.isEmpty())
                self.assertFalse(viewer.arena.object_nodes[viewer.pair.env.bed.id].isEmpty())
                self.assertFalse(viewer.arena.object_nodes[viewer.pair.env.chair.id].isEmpty())
                self.assertEqual(len(viewer.pair.env.beds),2)
                self.assertEqual(len(viewer.pair.env.chairs),2)
                self.assertFalse(viewer.arena.object_nodes[viewer.pair.env.table.id].isEmpty())
                env = viewer.pair.env
                self.assertEqual(len(env.shelter),9)
                root=viewer.arena.object_nodes[env.table.id]
                food=viewer.arena.object_nodes[env.table_supply.id]
                self.assertAlmostEqual(root.getX(), food.getX())
                self.assertAlmostEqual(root.getY(), food.getY())
                self.assertAlmostEqual(food.getZ(),.74,places=5)
                self.assertFalse(food.isHidden())
                self.assertEqual(len(food.getChildren()),env.table_supply_capacity)

                for obj in (*viewer.pair.env.beds,*viewer.pair.env.chairs):
                    self.assertFalse(viewer.arena.object_nodes[obj.id].isEmpty())
                self.assertTrue(all(n > 20000 for n in viewer.report["graphics"]["human_triangles"]))
                for subject in viewer.subjects:
                    self.assertGreater(subject.bot.decisions, 0)
                    self.assertLessEqual(subject.bot.decisions, 80)
                viewer.select_person(0)
                viewer.update_camera()
                self.assertEqual(viewer.follow, 0)
                env = viewer.pair.env
                food = env.food_remaining()
                for _ in range(5):
                    viewer.taskMgr.step()
                self.assertIs(viewer.pair.env, env)
                self.assertLessEqual(env.food_remaining(), food)
                self.assertEqual(len(viewer.arena.object_nodes), len(env.objects))
                image = PNMImage()
                self.assertTrue(viewer.win.getScreenshot(image))
                self.assertGreater(image.getXSize(), 300)
                self.assertTrue(viewer.output.joinpath("report.json").is_file())
            finally:
                viewer.destroy()
