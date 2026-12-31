from dataclasses import dataclass
from pathlib import Path
import math
import numpy as np


ASSET_DIR = Path(__file__).with_name("assets")/"humans"


def align_vectors(source, target):
    a = source/np.linalg.norm(source)
    b = np.asarray(target, dtype=float)
    b /= np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(np.clip(np.dot(a, b), -1, 1))
    if c < -.999999:
        axis = np.cross(a, (1., 0., 0.))
        if np.linalg.norm(axis) < .001:
            axis = np.cross(a, (0., 1., 0.))
        axis /= np.linalg.norm(axis)
        return 2*np.outer(axis, axis)-np.eye(3)
    x, y, z = v
    skew = np.asarray(((0, -z, y), (z, 0, -x), (-y, x, 0)))
    return np.eye(3)+skew+skew@skew/(1+c)


@dataclass
class HumanMesh:
    vertices: np.ndarray
    triangles: np.ndarray
    colors: np.ndarray
    weights: np.ndarray
    joints: np.ndarray

    @classmethod
    def load(cls, name):
        if name not in ("adam", "eva"):
            raise ValueError("Unknown test person")
        path = ASSET_DIR/(name+".npz")
        with np.load(path, allow_pickle=False) as data:
            mesh = cls(*(data[key].copy() for key in
                         ("vertices", "triangles", "colors", "weights", "joints")))
        mesh.validate()
        return mesh

    def validate(self):
        n = len(self.vertices)
        if self.vertices.shape != (n, 3) or self.colors.shape != (n, 4):
            raise ValueError("Invalid human vertex data")
        if self.triangles.ndim != 2 or self.triangles.shape[1] != 3 or not len(self.triangles):
            raise ValueError("Invalid human faces")
        if self.triangles.min() < 0 or self.triangles.max() >= n:
            raise ValueError("Invalid triangle index")
        if self.weights.shape != (n, 9) or self.joints.shape != (4, 3, 3):
            raise ValueError("Invalid human rig")
        if not all(np.isfinite(a).all() for a in (self.vertices, self.colors, self.weights, self.joints)):
            raise ValueError("Nonfinite human mesh")
        if np.any(self.weights < 0) or not np.allclose(self.weights.sum(axis=1), 1., atol=.001):
            raise ValueError("Invalid human skin weights")

    def pose(self, phase=0., walking=False, signaling=False, sitting=False, activity=""):
        v = self.vertices
        result = v*self.weights[:, :1]
        swing = math.sin(phase) if walking else 0.
        for limb in range(4):
            side = 1 if limb % 2 == 0 else -1
            base, joint, tip = self.joints[limb]
            if limb < 2:
                target_upper = (side*.16, -.98, -.28*side*swing)
                target_lower = (side*.10, -.98, .13-.38*side*swing)
                if activity=="inspect":
                    target_upper=(side*.26,-.64,.72)
                    target_lower=(-side*.16,.28,.96)
                elif activity=="strike":
                    target_upper=(side*.29,-.44-.12*math.sin(phase),.83)
                    target_lower=(-side*.20,.52+.20*math.sin(phase+limb*math.pi),.53)
                elif activity=="eat" and limb==0:
                    target_upper=(.22,-.56,.80)
                    target_lower=(-.08,.90,.38)
                elif activity=="reach":
                    target_upper=(side*.22,-.54,.81)
                    target_lower=(-side*.07,-.52,.85)
                if signaling and limb == 0:
                    target_upper = (.75, .12, .48)
                    target_lower = (.05, .90, .28)
            else:
                target_upper = (side*.045, -1., .48*side*swing)
                knee_bend = .35*max(0., -side*swing) if walking else 0.
                target_lower = (side*.045, -1., .35*side*swing-knee_bend)
                if sitting:
                    target_upper = (side*.085, -.05, 1.)
                    target_lower = (side*.03, -1., -.05)
            upper = align_vectors(joint-base, target_upper)
            lower = align_vectors(tip-joint, target_lower)
            new_joint = base+upper@(joint-base)
            first = (v-base)@upper.T+base
            second = (v-joint)@lower.T+new_joint
            result += first*self.weights[:, 1+limb*2:2+limb*2]
            result += second*self.weights[:, 2+limb*2:3+limb*2]
        result = result[:, (0, 2, 1)]
        return result.astype(np.float32)

    def normals(self, positions):
        faces = self.triangles
        vectors = np.cross(positions[faces[:, 1]]-positions[faces[:, 0]],
                           positions[faces[:, 2]]-positions[faces[:, 0]])
        n = np.zeros_like(positions)
        for corner in range(3):
            np.add.at(n, faces[:, corner], vectors)
        norm = np.linalg.norm(n, axis=1, keepdims=True)
        return n/np.maximum(norm, 1e-10)

    @property
    def triangle_count(self):
        return len(self.triangles)
