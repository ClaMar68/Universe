from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from genesis.physics import PhysicsProfile
from genesis.world import WorldSettings, generate_world, save_world, load_saved_world

CONFIG=Path(__file__).resolve().parents[1]/"config"


@unittest.skipUnless(find_spec("numpy"),"optional 3D terrain dependency")
class TerrainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from genesis.terrain import Terrain
        settings=replace(WorldSettings.load(CONFIG/"continent.json"),width=48,height=40)
        cls.world=generate_world(settings,PhysicsProfile.load(CONFIG/"earth.json"))
        cls.terrain=Terrain(cls.world)

    def test_exact_grid_and_scale(self):
        import numpy as np
        t=self.terrain
        x,y=np.meshgrid(np.arange(t.w),np.arange(t.h))
        np.testing.assert_array_equal(t.height_m(x,y),t.elevation)
        gx,gy=t.grid(*t.coordinates(x,y))
        np.testing.assert_allclose(gx,x,atol=1e-10)
        np.testing.assert_allclose(gy,y,atol=1e-10)
        self.assertAlmostEqual(t.extent_km[0],(t.w-1)*t.cell)

    def test_chunk_boundaries_match(self):
        import numpy as np
        t=self.terrain
        a,b=t.chunks[0:2]
        low,_=t.mesh(a,1)
        high,_=t.mesh(b,16)
        np.testing.assert_allclose(high[::16,0,:],low[:,-1,:],atol=1e-6)
        np.testing.assert_allclose(high[:,0,2],np.interp(np.arange(len(high))/16,
            np.arange(len(low)),low[:,-1,2]),atol=1e-6)

    def test_detail_lod_is_repeatable(self):
        import numpy as np
        t=self.terrain
        chunk=t.chunks[len(t.chunks)//2]
        v,c=t.mesh(chunk,16)
        again,colors=t.mesh(chunk,16)
        np.testing.assert_array_equal(v,again)
        np.testing.assert_array_equal(c,colors)
        self.assertTrue(np.all(np.isfinite(v)))
        self.assertTrue(np.all((c>=0)&(c<=1)))

    def test_mesh_height_matches_rendered_surface(self):
        import numpy as np
        t=self.terrain
        vertices,_=t.mesh(t.chunks[len(t.chunks)//2],16)
        sample=vertices[::19,::19]
        actual=t.rendered_height_m(sample[:,:,0],sample[:,:,1],16)
        np.testing.assert_allclose(actual,sample[:,:,2]*1000,atol=.02)

    def test_saved_world_is_verified(self):
        with TemporaryDirectory() as directory:
            save_world(self.world,directory)
            path=Path(directory)/"continent.json"
            self.assertEqual(load_saved_world(path)["meta"]["fingerprint"],self.world["meta"]["fingerprint"])
            data=json.loads(path.read_text())
            data["elevation"][0]+=1
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_saved_world(path)
