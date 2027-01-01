from pathlib import Path
import json
import sys
import numpy as np


def parse_sources(root):
    root = Path(root)
    if root.is_file():
        return json.loads(root.read_text())
    vertices, groups, group = [], {}, ""
    for line in (root/"base.obj").read_text().splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            vertices.append([float(x) for x in p[1:4]])
        elif p[0] == "g":
            group = p[1]
        elif p[0] == "f":
            groups.setdefault(group, []).append([int(x.split("/")[0])-1 for x in p[1:]])
    base = np.asarray(vertices)
    targets = {}
    for sex in ("male", "female"):
        points = base.copy()
        for line in (root/f"caucasian-{sex}-young.target").read_text().splitlines():
            p = line.split()
            if p and p[0].isdigit():
                points[int(p[0])] += [float(x) for x in p[1:4]]
        targets[sex] = points.round(4).tolist()
    weights = np.zeros((len(base), 9))
    source = json.loads((root/"default_weights.mhw").read_text())["weights"]
    for bone, values in source.items():
        side = 0 if bone.endswith(".L") else 1 if bone.endswith(".R") else -1
        i = 0
        if side >= 0:
            if bone.startswith("upperarm"):
                i = 1+2*side
            elif bone.startswith(("lowerarm", "wrist", "finger", "metacarpal")):
                i = 2+2*side
            elif bone.startswith("upperleg"):
                i = 5+2*side
            elif bone.startswith(("lowerleg", "foot", "toe")):
                i = 6+2*side
        for vertex, weight in values:
            weights[vertex, i] += weight
    totals = weights.sum(axis=1)
    weights[totals == 0, 0] = 1.
    weights /= weights.sum(axis=1, keepdims=True)
    return dict(groups=groups, targets=targets, weights=weights.round(4).tolist())


def center(v, group):
    return v[np.unique(np.concatenate(group))].mean(axis=0)


def triangulate(faces):
    for f in faces:
        for i in range(1, len(f)-1):
            yield (f[0], f[i+1], f[i])


def generate(data, sex, height, output):
    groups = data["groups"]
    raw = np.array(data["targets"][sex])
    feet = raw[np.unique(np.concatenate(groups["body"])), 1].min()
    head = raw[np.unique(np.concatenate(groups["body"])), 1].max()
    factor = height/(head-feet)
    v = raw.copy()
    v[:, 1] -= feet
    v *= factor
    joints = np.array([
        [center(v, groups[f"joint-{side}-{part}"]) for part in parts]
        for parts in (("shoulder", "elbow", "hand"), ("upper-leg", "knee", "ankle"))
        for side in ("l", "r")])
    neck = center(v, groups["joint-neck"])
    mouth = center(v, groups["joint-mouth"])
    eyes = [center(v, groups[f"joint-{side}-eye"]) for side in ("l", "r")]
    weights = np.array(data["weights"])
    weights /= weights.sum(axis=1, keepdims=True)
    body = groups["body"]
    tights = groups["helper-tights"]
    skin_faces = []
    for f in body:
        p = v[f].mean(axis=0)
        if p[1] >= neck[1]-.018 or abs(p[0]) >= abs(joints[0, 2, 0])-.042:
            skin_faces.append(f)
    skin_idx = np.unique(np.concatenate(skin_faces))
    suit_idx = np.unique(np.concatenate(tights))
    all_v, all_w, all_c, all_f = [], [], [], []
    def append_surface(ids, faces, colors, pts=None, skin_weights=None):
        offset = sum(len(a) for a in all_v)
        remap = {int(i): j+offset for j, i in enumerate(ids)}
        all_v.append(v[ids] if pts is None else pts)
        all_w.append(weights[ids] if skin_weights is None else skin_weights)
        all_c.append(colors)
        all_f.extend(tuple(remap[i] for i in tri) for tri in triangulate(faces))
    p = v[skin_idx]
    skin = np.array((.68, .47, .34) if sex == "male" else (.76, .55, .43))
    shade = .985+.015*np.sin(113*p[:, 0])*np.sin(97*p[:, 1])*np.cos(67*p[:, 2])
    colors = np.tile(skin, (len(p), 1))*shade[:, None]
    lip = np.exp(-((p[:, 0]-mouth[0])/.028)**2-((p[:, 1]-mouth[1])/.009)**2-
                 ((p[:, 2]-(mouth[2]+.025))/.036)**2)
    colors = colors*(1-.38*lip[:, None])+np.array((.55, .24, .24))*.38*lip[:, None]
    eye_y = np.mean([e[1] for e in eyes])
    eye_z = np.mean([e[2] for e in eyes])
    brow = np.zeros(len(p))
    for e in eyes:
        brow = np.maximum(brow, np.exp(-((p[:, 0]-e[0])/.027)**4-
                                        ((p[:, 1]-e[1]-.019)/.005)**2-
                                        ((p[:, 2]-e[2]-.011)/.025)**2))
    colors = colors*(1-.80*brow[:, None])+np.array((.13, .075, .045))*.8*brow[:, None]
    level = eye_y+.063-.037*np.clip((eye_z-p[:, 2])/.13, 0, 1)
    hair_mask = np.clip((p[:, 1]-level)/.009+.5, 0, 1)
    hair = np.array((.105, .062, .038) if sex == "male" else (.18, .092, .049))
    streak = .86+.14*np.sin(240*p[:, 0]+54*p[:, 2])**2
    colors = colors*(1-hair_mask[:, None])+hair*streak[:, None]*hair_mask[:, None]
    scalp_center = np.array((0., eye_y+.04, eye_z-.065))
    hair_dir = p-scalp_center
    hair_dir /= np.maximum(np.linalg.norm(hair_dir, axis=1, keepdims=True), .001)
    p = p+hair_dir*hair_mask[:, None]*(.004 if sex == "male" else .009)
    append_surface(skin_idx, skin_faces, np.column_stack((colors, np.ones(len(p)))), p)
    p = v[suit_idx]
    top = np.asarray((.18, .29, .31) if sex == "male" else (.42, .27, .23))
    trousers = np.array((.22, .24, .25) if sex == "male" else (.24, .27, .30))
    waist = np.mean(joints[2:, 0, 1])+.065
    blend = np.clip((p[:, 1]-waist)/.018+.5, 0, 1)
    rgb = trousers[None, :]*(1-blend[:, None])+top[None, :]*blend[:, None]
    shoe = np.clip((.10-p[:, 1])/.025, 0, 1)
    rgb = rgb*(1-shoe[:, None])+np.array((.10, .095, .09))*shoe[:, None]
    rgb *= (.96+.04*np.sin(65*p[:, 1])*np.sin(80*p[:, 0]))[:, None]
    append_surface(suit_idx, tights, np.column_stack((rgb, np.ones(len(p)))))
    for index, side in enumerate(("l", "r")):
        helper = v[np.unique(np.concatenate(groups[f"helper-{side}-eye"]))]
        c = helper.mean(axis=0)
        radius = (helper.max(axis=0)-helper.min(axis=0))/2
        radius = np.maximum(radius, .009)
        pts, cvals, faces = [], [], []
        rings, sectors = 24, 40
        for row in range(rings+1):
            angle = np.pi*row/rings
            for col in range(sectors):
                phi = 2*np.pi*col/sectors
                vector = np.array((np.sin(angle)*np.cos(phi), np.sin(angle)*np.sin(phi), np.cos(angle)))
                point = c+vector*radius
                iris = np.sin(angle)
                if angle < .21:
                    rgb = (.025, .019, .016)
                elif angle < .55:
                    streak = .70+.30*np.sin(phi*17+angle*29)**2
                    rgb = np.array((.20, .31, .26) if sex == "male" else (.34, .23, .13))*streak
                else:
                    rgb = (.86, .84, .80)
                pts.append(point)
                cvals.append((*rgb, 1.))
        for row in range(rings):
            for col in range(sectors):
                a = row*sectors+col
                b = row*sectors+(col+1)%sectors
                d = a+sectors
                e = b+sectors
                faces.append((a, d, e, b))
        ids = np.arange(len(pts))
        eye_weights = np.zeros((len(pts), 9))
        eye_weights[:, 0] = 1.
        append_surface(ids, faces, np.array(cvals), np.array(pts), eye_weights)
    vertices = np.concatenate(all_v).astype(np.float32)
    tris = np.array(all_f, dtype=np.int32)
    colors = np.concatenate(all_c).astype(np.float32)
    skin_weights = np.concatenate(all_w).astype(np.float32)
    np.savez_compressed(output, vertices=vertices, triangles=tris, colors=colors,
                        weights=skin_weights, joints=joints.astype(np.float32))
    print(output, len(vertices), len(tris))


if __name__ == "__main__":
    data = parse_sources(sys.argv[1])
    output = Path(__file__).resolve().parents[1]/"genesis"/"assets"/"humans"
    output.mkdir(parents=True, exist_ok=True)
    generate(data, "male", 1.79, output/"adam.npz")
    generate(data, "female", 1.67, output/"eva.npz")
