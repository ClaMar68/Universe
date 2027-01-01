from datetime import datetime, timedelta
from calendar import isleap
from math import sin, cos, tan, acos, asin, atan2, radians, degrees, pi
import numpy as np


EPOCH = datetime(2026,1,1,8)
DAY_SECONDS = 86400.
TROPICAL_YEAR = 365.2422


def calendar_time(days, hour_offset=0.):
    return EPOCH+timedelta(days=float(days),hours=float(hour_offset))


def year_phase(date):
    length=366 if isleap(date.year) else 365
    return (date.timetuple().tm_yday-1+(date.hour+date.minute/60+date.second/3600-12)/24)/length


def declination(date):
    gamma=2*pi*year_phase(date)
    return (.006918-.399912*cos(gamma)+.070257*sin(gamma)-.006758*cos(2*gamma)+
            .000907*sin(2*gamma)-.002697*cos(3*gamma)+.00148*sin(3*gamma))


def equation_minutes(date):
    gamma=2*pi*year_phase(date)
    return 229.18*(.000075+.001868*cos(gamma)-.032077*sin(gamma)-.014615*cos(2*gamma)-.040849*sin(2*gamma))


def sun_state(date,lat):
    latitude=radians(lat)
    d=declination(date)
    hour=date.hour+date.minute/60+date.second/3600+date.microsecond/3.6e9
    angle=radians(15*(hour+equation_minutes(date)/60-12))
    vector=(-cos(d)*sin(angle),cos(latitude)*sin(d)-sin(latitude)*cos(d)*cos(angle),
            sin(latitude)*sin(d)+cos(latitude)*cos(d)*cos(angle))
    elevation=degrees(asin(max(-1,min(1,vector[2]))))
    daylight=24/pi*acos(max(-1,min(1,-tan(latitude)*tan(d))))
    azimuth=degrees(atan2(vector[0],vector[1]))%360
    return vector,elevation,azimuth,daylight


def daylight_energy(date,latitudes):
    latitude=np.radians(latitudes)
    d=declination(date)
    h=np.arccos(np.clip(-np.tan(latitude)*tan(d),-1,1))
    return np.maximum(0,(h*np.sin(latitude)*sin(d)+np.cos(latitude)*cos(d)*np.sin(h))/pi)


def season_name(date,latitude):
    m=date.month
    s="Winter" if m in (12,1,2) else "Spring" if m in (3,4,5) else "Summer" if m in (6,7,8) else "Autumn"
    return {"Winter":"Summer","Spring":"Autumn","Summer":"Winter","Autumn":"Spring"}[s] if latitude<0 else s


def light_colors(elevation):
    t=max(0.,min(1.,(elevation+8)/16))
    t=t*t*(3-2*t)
    ambient=max(0.,min(1.,(elevation+17)/12))
    warm=max(0.,1-abs(elevation-3)/12)
    lighting=np.array((.012,.018,.032))*(1-t)+np.array((1.,1.,.98))*t
    lighting*=np.array((1.,1-.18*warm,1-.34*warm))
    sky=np.array((.003,.005,.012))*(1-ambient)+np.array((.09,.12,.19))*ambient
    sky=sky*(1-t)+np.array((.50,.65,.76))*t
    sky+=np.array((.20,.045,0))*warm*t
    return tuple(lighting),tuple(np.clip(sky,0,1))
