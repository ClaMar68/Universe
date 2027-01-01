from math import sin, cos, pi
from functools import lru_cache
import numpy as np
from .solar import DAY_SECONDS


def river_speed(discharge, width, mean_depth=2.1):
    return max(0.,float(discharge))/max(.01,float(width)*mean_depth)


@lru_cache(maxsize=2048)
def atmosphere(day, fraction, rain, soil_fraction, seed):
    seconds=(float(day)+float(fraction))*DAY_SECONDS
    phase=(int(seed)%10007)/10007*2*pi
    period=5.8*DAY_SECONDS
    omega=2*pi/period
    theta=phase+omega*seconds
    base=np.array([cos(phase),sin(phase)])*4.8
    drift=np.array([sin(theta),cos(theta)])*2.7
    wind=base+drift
    offset=base*seconds+np.array([cos(phase)-cos(theta),sin(theta)-sin(phase)])*(2.7/omega)
    cover=float(np.clip(.17+.37*soil_fraction+.38*(1-np.exp(-max(0.,rain)/3.)),.10,.96))
    return tuple(map(float,wind)),tuple(map(float,offset)),cover
