from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class SweptEncounter:
    index: int
    distance_m: float
    fraction: float
    radius_m: float

    @property
    def surface_clearance_m(self):
        return self.distance_m-self.radius_m


def swept_encounters(previous_m, current_m, ship_before_m, ship_after_m, radii_m, min_ratio):
    start = np.asarray(previous_m, dtype=float)-np.asarray(ship_before_m, dtype=float)
    end = np.asarray(current_m, dtype=float)-np.asarray(ship_after_m, dtype=float)
    radii = np.asarray(radii_m,dtype=float)
    if not len(start):
        return None, np.empty(0,dtype=int)
    motion = end-start
    length2 = np.einsum("ij,ij->i",motion,motion)
    fraction = np.clip(-np.einsum("ij,ij->i",start,motion)/np.maximum(length2,1.e-30),0.,1.)
    closest = start+fraction[:,None]*motion
    distance2 = np.einsum("ij,ij->i",closest,closest)
    index = int(np.argmin(distance2))
    encounter = SweptEncounter(index,float(np.sqrt(distance2[index])),float(fraction[index]),float(radii[index]))
    resolving_distance2 = (radii/max(min_ratio,1.e-30))**2
    interior = (fraction > 0.) & (fraction < 1.) & (distance2 <= resolving_distance2)
    if not np.any(interior):
        return encounter,np.empty(0,dtype=int)
    indices = np.flatnonzero(interior)
    s,e = start[indices],end[indices]
    missed = indices[(np.einsum("ij,ij->i",s,s) > resolving_distance2[indices]) &
                     (np.einsum("ij,ij->i",e,e) > resolving_distance2[indices])]
    return encounter,missed
