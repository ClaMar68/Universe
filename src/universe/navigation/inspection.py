import numpy as np


def segment_clearance(start, end):
    start, end = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
    delta = end-start
    t = float(np.clip(-np.dot(start,delta)/max(np.dot(delta,delta),1.e-30),0.,1.))
    return float(np.linalg.norm(start+t*delta))


def sunlit_inspection_offsets(observer_relative_m, heliocentric_m, radius_m):
    observer = np.asarray(observer_relative_m, dtype=float)
    body = np.asarray(heliocentric_m, dtype=float)
    if radius_m <= 0 or np.linalg.norm(body) == 0:
        raise ValueError("Invalid inspection body")
    sunward = -body/np.linalg.norm(body)
    final = 4.2*radius_m*sunward
    if segment_clearance(observer, final) >= 1.5*radius_m:
        return [tuple(final)]
    radial = np.linalg.norm(observer)
    initial = []
    if 0. < radial < 3.*radius_m:
        observer = observer/radial*(3.*radius_m)
        initial.append(tuple(observer))
    perpendicular = observer-np.dot(observer,sunward)*sunward
    if np.linalg.norm(perpendicular) < radius_m*.01:
        axis = np.eye(3)[np.argmin(np.abs(sunward))]
        perpendicular = axis-np.dot(axis,sunward)*sunward
    perpendicular /= np.linalg.norm(perpendicular)
    side = 6.*radius_m*perpendicular
    return [*initial,tuple(side),tuple(final)]
