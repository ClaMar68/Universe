import numpy as np


def pick_objects(ray, eye, groups, tolerance_rad):
    ray = np.asarray(ray,dtype=float)
    ray /= np.linalg.norm(ray)
    surfaces, points, diffuse = [], [], []
    for kind, keys, positions, radii, extended in groups:
        positions = np.asarray(positions,dtype=float)
        if positions.size == 0:
            continue
        offsets = positions-eye
        distances = np.linalg.norm(offsets,axis=1)
        projection = offsets @ ray
        good = (projection > 0) & (distances > 0)
        perpendicular = np.linalg.norm(np.cross(offsets,ray),axis=1)
        radii = np.broadcast_to(np.asarray(radii,dtype=float),distances.shape)
        angle = np.arctan2(perpendicular,projection)
        disks = good & (perpendicular <= radii) & (distances > radii)
        for i in np.flatnonzero(disks):
            near = projection[i]-np.sqrt(max(0.,radii[i]**2-perpendicular[i]**2))
            (diffuse if extended else surfaces).append((float(near),kind,keys[i]))
        for i in np.flatnonzero(good & (angle <= tolerance_rad) & ~disks & (not extended)):
            points.append((float(angle[i]),float(distances[i]),kind,keys[i]))
    if surfaces:
        near,kind,key = min(surfaces,key=lambda x:x[0])
        foreground = [p for p in points if p[1] < near]
        if foreground:
            _,_,kind,key = min(foreground)
        return kind,key
    if points:
        _,_,kind,key = min(points)
        return kind,key
    if diffuse:
        _,kind,key = min(diffuse)
        return kind,key
    return None
