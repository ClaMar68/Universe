from math import sin, cos, asin, atan2, radians, pi
from .solar import EPOCH, equation_minutes, year_phase, sun_state
import numpy as np

SYNODIC_DAYS=29.53059
OBLIQUITY=radians(23.44)


def equatorial_basis(date,latitude):
    lon=2*pi*(year_phase(date)-.218)
    ra=atan2(sin(lon)*cos(OBLIQUITY),cos(lon))
    hour=date.hour+date.minute/60+date.second/3600+date.microsecond/3.6e9
    h=ra+radians(15*(hour+equation_minutes(date)/60-12))
    lat=radians(latitude)
    return np.array(((-sin(h),-sin(lat)*cos(h),cos(lat)*cos(h)),
                     (cos(h),-sin(lat)*sin(h),cos(lat)*sin(h)),
                     (0.,cos(lat),sin(lat))))


def lunar_view(date,latitude,sun=None):
    days=(date-EPOCH).total_seconds()/86400.
    phase=2*pi*(days/SYNODIC_DAYS+.12)
    lon=2*pi*(year_phase(date)-.218)+phase
    beta=radians(5.14)*sin(2*pi*days/27.21222+.8)
    x,y,z=cos(beta)*cos(lon),cos(beta)*sin(lon),sin(beta)
    eq=np.array((x,y*cos(OBLIQUITY)-z*sin(OBLIQUITY),y*sin(OBLIQUITY)+z*cos(OBLIQUITY)))
    direction=eq@equatorial_basis(date,latitude)
    if sun is None:
        sun=sun_state(date,latitude)[0]
    illuminated=(1.-float(np.clip(direction@sun,-1.,1.)))*.5
    return tuple(direction),illuminated


def moonlight(direction,phase,solar_elevation,cloud=0.):
    return .025*phase**2*max(0.,direction[2])**.6*max(0.,min(1.,(-solar_elevation-4.)/12.))*(1.-.85*cloud)


def star_catalogue():
    rng=np.random.default_rng(20270102)
    count=4600
    z=rng.uniform(-1.,1.,count)
    phi=rng.uniform(0.,2*pi,count)
    r=np.sqrt(1-z*z)
    dirs=np.column_stack((r*np.cos(phi),r*np.sin(phi),z))
    magnitude=np.maximum(-1.,6.+np.log10(np.maximum(1e-8,rng.random(count)))/.60)
    brightness=np.clip(10**(-.18*(magnitude-1.)),.10,1.)
    return dirs,brightness
