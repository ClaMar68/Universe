from datetime import datetime, timezone
from pathlib import Path
import json

import numpy as np

from .international import ARCHIVES, DIRECTORY, verified, write_json

BODIES = {
    "sun":10, "mercury":1, "venus":2, "earth-moon-barycenter":3,
    "earth":399, "moon":301, "mars":4, "jupiter":5, "saturn":6,
    "uranus":7, "neptune":8, "pluto":9,
}
BARYCENTRIC_MODELS={"mars","jupiter","saturn","uranus","neptune","pluto"}


def epoch_seconds(epoch):
    from astropy.time import Time
    from astropy.utils import iers
    if epoch.utcoffset() is None:
        raise ValueError("UTC epoch must be timezone aware")
    with iers.conf.set_temp("auto_download",False):
        tdb=Time(epoch,scale="utc").tdb
    return ((float(tdb.jd1)-2451545.)+float(tdb.jd2))*86400.


def kernel_states(path, epoch, bodies=BODIES):
    import spiceypy as spice
    et=epoch_seconds(epoch)
    result={}
    with spice.KernelPool(str(Path(path).resolve())):
        for name,naif in bodies.items():
            state, _=spice.spkezr(str(naif),et,"J2000","NONE","0")
            state=np.asarray(state,dtype=float)*1000.
            if not np.isfinite(state).all():
                raise ValueError("Nonfinite SPICE state")
            result[name]=state
    return result


def validate_kernel(path):
    with Path(path).open("rb") as f:
        if not f.read(8).startswith(b"DAF/SPK"):
            raise ValueError("Expected DAF/SPK file")
    kernel_states(path,datetime(2026,1,1,tzinfo=timezone.utc))


def available_kernels(directory=DIRECTORY):
    path=Path(directory)
    items=((ARCHIVES[0],"de440s.bsp"),(ARCHIVES[1],"epm2021.bsp"),(ARCHIVES[2],"inpop21a.bsp"))
    return [(archive,path/filename) for archive,filename in items if verified(path/filename,archive.url)]


def compare_states(states):
    names=list(states)
    rows=[]
    for i,first in enumerate(names):
        for second in names[i+1:]:
            a,b=states[first],states[second]
            for body in BODIES:
                if body not in a or body not in b:
                    continue
                x,y=np.asarray(a[body]),np.asarray(b[body])
                dx=x[:3]-y[:3]
                dv=x[3:]-y[3:]
                rows.append({"a":first,"b":second,"body":body,
                    "naif":BODIES[body],"position_difference_m":float(np.linalg.norm(dx)),
                    "velocity_difference_m_s":float(np.linalg.norm(dv)),
                    "sun_relative_difference_m":float(np.linalg.norm(dx-(a["sun"][:3]-b["sun"][:3])))})
    return rows


def compare_ephemerides(epoch=None,directory=DIRECTORY):
    epoch=epoch or datetime.now(timezone.utc)
    states={}
    sources={}
    for archive,path in available_kernels(directory):
        try:
            states[archive.name]=kernel_states(path,epoch)
            sources[archive.name]=archive.source
        except Exception as error:
            print(f"{archive.name}: no matching epoch / kernel state: {error}")
    if len(states)<2:
        print("At least two verified kernels are required. Run --download-international.")
        return 1
    rows=compare_states(states)
    report={"utc":epoch.astimezone(timezone.utc).isoformat(),"frame":"SPICE J2000 / SSB / TDB, geometric states",
        "interpretation":"Inter-model differences, not statistical error bounds; giant planets and Pluto use system barycenters.",
        "sources":sources,"comparisons":rows}
    write_json(Path(directory)/"ephemeris_comparison.json",report)
    print(f"UTC {report['utc']} | {report['frame']}")
    print("Position difference SSB / heliocentric, velocity difference SSB; NOT accuracy guarantees.")
    for row in rows:
        print(f"{row['a']} vs {row['b']} | {row['body']:<22} | {row['position_difference_m']/1000:13,.4f} km | {row['sun_relative_difference_m']/1000:13,.4f} km | {row['velocity_difference_m_s']:12.6g} m/s")
    return 0


def load_comparison(directory=DIRECTORY):
    try:
        data=json.loads((Path(directory)/"ephemeris_comparison.json").read_text(encoding="utf-8"))
        datetime.fromisoformat(data["utc"])
        return data
    except (OSError,ValueError,KeyError,TypeError):
        return None
