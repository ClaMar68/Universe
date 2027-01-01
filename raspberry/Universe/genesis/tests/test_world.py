from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import math
import unittest

from genesis.physics import PhysicsProfile
from genesis.world import WorldSettings, generate_world, fingerprint, save_world, neighbors

CONFIG = Path(__file__).resolve().parents[1]/"config"


class WorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = WorldSettings.load(CONFIG/"continent.json")
        cls.profile = PhysicsProfile.load(CONFIG/"earth.json")
        cls.world = generate_world(cls.settings, cls.profile)

    def test_world_shape_and_start(self):
        world = self.world
        meta = world["meta"]
        n = meta["width"]*meta["height"]
        for key in ("elevation","water_surface","temperature","rain","biome","river",
                    "flow","downstream","fertility","resources","habitats"):
            self.assertEqual(len(world[key]),n,key)
        self.assertGreater(meta["land_km2"],500000)
        self.assertGreater(meta["highest_m"],1000)
        self.assertGreater(meta["river_cells"],10)
        self.assertGreater(meta["lake_cells"],0)
        self.assertEqual(meta["physics_profile"],self.profile.fingerprint)
        i = meta["start"]
        self.assertNotIn(world["biome"][i],(0,1))
        self.assertTrue(world["resources"][i]&1)
        self.assertGreater(world["fertility"][i],0)

    def test_reproducibility_and_seed(self):
        a = replace(self.settings,width=48,height=40)
        w1 = generate_world(a,self.profile)
        w2 = generate_world(a,self.profile)
        w3 = generate_world(replace(a,seed=a.seed+1),self.profile)
        self.assertEqual(w1,w2)
        self.assertNotEqual(w1["elevation"],w3["elevation"])
        self.assertNotEqual(w1["meta"]["fingerprint"],w3["meta"]["fingerprint"])

    def test_water_drains_to_ocean(self):
        world = self.world
        m = world["meta"]
        w,h = m["width"],m["height"]
        done = set()
        for i,b in enumerate(world["biome"]):
            if b==0:
                self.assertEqual(world["downstream"][i],-1)
                self.assertLessEqual(world["elevation"][i],0)
                done.add(i)
        for i in range(w*h):
            path = set()
            j = i
            while j not in done:
                self.assertNotIn(j,path)
                path.add(j)
                k = world["downstream"][j]
                self.assertIn(k,neighbors(j,w,h))
                self.assertGreaterEqual(world["flow"][k]+.001,world["flow"][j])
                j = k
            done.update(path)
        self.assertEqual(len(done),w*h)
        self.assertAlmostEqual(m["runoff_total_m3_s"],m["ocean_outflow_m3_s"],places=3)

    def test_resources_habitats_and_values(self):
        for i,b in enumerate(self.world["biome"]):
            self.assertTrue(math.isfinite(self.world["temperature"][i]))
            self.assertGreater(self.world["rain"][i],0)
            self.assertLessEqual(self.world["fertility"][i],100)
            self.assertLessEqual(self.world["resources"][i],255)
            self.assertLessEqual(self.world["habitats"][i],63)
            if b==0:
                self.assertEqual(self.world["resources"][i],0)
                self.assertEqual(self.world["river"][i],0)
            if b==1:
                self.assertGreater(self.world["water_surface"][i],self.world["elevation"][i])

    def test_export_is_standalone(self):
        with TemporaryDirectory() as directory:
            viewer = save_world(self.world,directory)
            data = json.loads((Path(directory)/"continent.json").read_text())
            self.assertEqual(data["meta"]["fingerprint"],self.world["meta"]["fingerprint"])
            expected = data["meta"].pop("fingerprint")
            self.assertEqual(fingerprint(data),expected)
            html = viewer.read_text(encoding="utf-8")
            self.assertNotIn("__WORLD_DATA__",html)
            self.assertIn(expected,html)
            self.assertNotIn("<script src=",html)

    def test_modified_gravity_remains_explicit(self):
        low = PhysicsProfile.load(CONFIG/"low_gravity.json")
        w = generate_world(replace(self.settings,width=40,height=32),low)
        self.assertAlmostEqual(w["meta"]["gravity"],1.44)
        self.assertEqual(w["meta"]["physics_profile"],low.fingerprint)

    def test_invalid_configuration(self):
        data = json.loads((CONFIG/"continent.json").read_text())
        for key,value in (("seed",-1),("width_cells",0),("cell_km",0),("river_threshold_m3_s",0),
                          ("center_latitude_deg",91),("schema_version",True)):
            with self.subTest(key=key):
                bad = dict(data,**{key:value})
                with self.assertRaises(ValueError):
                    WorldSettings.from_dict(bad)
