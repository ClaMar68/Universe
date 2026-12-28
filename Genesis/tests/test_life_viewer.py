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
        from genesis.life_viewer import LifeViewer
        loadPrcFileData("", "load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null")
        with tempfile.TemporaryDirectory() as output:
            viewer = LifeViewer(output, memory_bytes(), decisions=75)
            try:
                for _ in range(45):
                    viewer.taskMgr.step()
                    if viewer.done:
                        break
                self.assertTrue(viewer.done)
                self.assertEqual(viewer.report["mode"], "3d")
                self.assertEqual(viewer.report["graphics"]["frames"], 3)
                for subject in viewer.subjects:
                    self.assertEqual(subject.bot.decisions, 75)
                image = PNMImage()
                self.assertTrue(viewer.win.getScreenshot(image))
                self.assertGreater(image.getXSize(), 300)
                self.assertTrue(viewer.output.joinpath("report.json").is_file())
            finally:
                viewer.destroy()
