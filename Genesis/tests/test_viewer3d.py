import os
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path


@unittest.skipUnless(sys.platform=="linux" and os.getenv("GENESIS_RENDER_TESTS")=="1"
                     and find_spec("panda3d") and find_spec("numpy"),"optional Linux EGL render test")
class ViewerTests(unittest.TestCase):
    def test_native_observer_keeps_world_unchanged(self):
        from panda3d.core import PNMImage, loadPrcFileData
        from genesis.physics import PhysicsProfile
        from genesis.world import WorldSettings, generate_world, fingerprint
        from genesis.viewer import ContinentViewer
        config=Path(__file__).resolve().parents[1]/"config"
        loadPrcFileData("","load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null\nsync-video false")
        world=generate_world(WorldSettings.load(config/"continent.json"),PhysicsProfile.load(config/"earth.json"))
        checksum=fingerprint(world)
        observer=ContinentViewer(world)
        try:
            def capture():
                for _ in range(5):
                    observer.taskMgr.step()
                image=PNMImage()
                self.assertTrue(observer.win.getScreenshot(image))
                w,h=image.getXSize(),image.getYSize()
                samples=[image.getGray(x,y) for x in range(w//5,4*w//5,32)
                         for y in range(h//5,4*h//5,32)]
                self.assertGreater(max(samples)-min(samples),.10)
                return image
            observer.home()
            overview=capture()
            self.assertTrue(observer.camera.getZ()>100)
            observer.start()
            capture()
            observer.near_ground()
            capture()
            chunk=observer.terrain.chunk_at(observer.camera.getX(),observer.camera.getY())
            self.assertEqual(observer.active[chunk],32)
            self.assertIsNotNone(observer.vegetation)
            observer.mountains()
            capture()
            observer.lake()
            capture()
            observer.home()
            capture()
            self.assertIsNone(observer.vegetation)
            self.assertEqual(checksum,fingerprint(world))
            self.assertGreater(overview.getXSize(),300)
        finally:
            observer.destroy()
