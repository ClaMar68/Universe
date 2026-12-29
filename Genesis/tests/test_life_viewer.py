import os
import sys
import tempfile
import unittest
from importlib.util import find_spec


@unittest.skipUnless(sys.platform == "linux" and os.getenv("GENESIS_RENDER_TESTS") == "1"
                     and find_spec("panda3d"), "optional Panda3D EGL render test")
class LifeViewerTests(unittest.TestCase):
    def test_graphical_benchmark(self):
        from panda3d.core import PNMImage, loadPrcFileData
        from genesis.life_benchmark import memory_bytes
        from genesis.life_seeds import LifeSeeds
        from genesis.life_viewer import LifeViewer
        loadPrcFileData("", "load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null")
        with tempfile.TemporaryDirectory() as output:
            viewer = LifeViewer(output, memory_bytes(), decisions=75, tick_interval=0., seeds=LifeSeeds.fixed())
            try:
                for _ in range(120):
                    viewer.taskMgr.step()
                    if viewer.done:
                        break
                self.assertTrue(viewer.done)
                self.assertEqual(viewer.report["mode"], "3d")
                self.assertEqual(viewer.report["graphics"]["frames"], 75)
                self.assertEqual(viewer.pair.ticks, 75)
                self.assertEqual(len(viewer.arena.people), 2)
                self.assertEqual(set(viewer.arena.animal_nodes), {"cat", "lion"})
                self.assertFalse(viewer.arena.shelter_node.isEmpty())
                self.assertFalse(viewer.arena.object_nodes[viewer.pair.env.bed.id].isEmpty())
                self.assertFalse(viewer.arena.object_nodes[viewer.pair.env.chair.id].isEmpty())
                self.assertTrue(all(n > 20000 for n in viewer.report["graphics"]["human_triangles"]))
                for subject in viewer.subjects:
                    self.assertGreater(subject.bot.decisions, 0)
                    self.assertLessEqual(subject.bot.decisions, 75)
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
