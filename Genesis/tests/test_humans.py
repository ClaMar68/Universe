import unittest
from genesis.humans import HumanMesh
import numpy as np


class HumanTests(unittest.TestCase):
    def test_detailed_meshes_and_poses(self):
        adam, eva = (HumanMesh.load(name) for name in ("adam", "eva"))
        for mesh, height in ((adam, 1.79), (eva, 1.67)):
            self.assertGreater(len(mesh.vertices), 10000)
            self.assertGreater(mesh.triangle_count, 20000)
            neutral = mesh.pose()
            self.assertAlmostEqual(float(np.ptp(neutral[:, 2])), height, delta=.06)
            self.assertTrue(np.all(np.isfinite(mesh.normals(neutral))))
            self.assertGreater(float(np.max(np.abs(mesh.pose(1.2, True)-neutral))), .05)
            self.assertTrue(np.allclose(mesh.weights.sum(axis=1), 1.))
            seated = mesh.pose(sitting=True)
            self.assertTrue(np.all(np.isfinite(seated)))
            self.assertTrue(np.all(np.isfinite(mesh.normals(seated))))
            self.assertLess(float(np.ptp(seated[:, 2])), float(np.ptp(neutral[:, 2]))-.15)
            self.assertGreater(float(np.max(np.abs(mesh.pose(signaling=True)-neutral))), .05)
        self.assertNotEqual(adam.triangle_count, eva.triangle_count)
