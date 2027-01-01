import ast
import os
import re
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path


class ShaderCompatibilityTests(unittest.TestCase):
    def test_shader_helpers_do_not_redeclare_glsl_noise_functions(self):
        root=Path(__file__).resolve().parents[1]/"genesis"
        for path in (root/"nature_render.py",root/"inhabitant_viewer.py"):
            source=ast.parse(path.read_text(encoding="utf-8"))
            shaders=[n.value for n in ast.walk(source) if isinstance(n,ast.Constant) and isinstance(n.value,str) and "#version" in n.value]
            self.assertTrue(shaders)
            for shader in shaders:
                self.assertIsNone(re.search(r"\b(?:float|vec[234])\s+noise[1234]\s*\(",shader),path.name)

    @unittest.skipUnless(sys.platform=="linux" and os.getenv("GENESIS_RENDER_TESTS")=="1" and find_spec("panda3d"),"optional EGL graphics test")
    def test_all_environment_and_skin_shaders_compile(self):
        from panda3d.core import loadPrcFileData
        from direct.showbase.ShowBase import ShowBase
        from genesis.nature_render import cloud_shader,water_shader
        from genesis.inhabitant_viewer import terrain_season_shader,cave_rock_shader,skin_shader
        loadPrcFileData("","load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null\nsync-video false\nwin-size 64 64")
        app=ShowBase(windowType="offscreen")
        try:
            gsg=app.win.getGsg()
            for factory in (cloud_shader,water_shader,terrain_season_shader,cave_rock_shader,skin_shader):
                with self.subTest(shader=factory.__name__):
                    shader=factory()
                    self.assertIsNotNone(shader.prepareNow(gsg.getPreparedObjects(),gsg))
                    self.assertFalse(shader.getErrorFlag())
        finally:
            app.destroy()


if __name__=="__main__":
    unittest.main()
