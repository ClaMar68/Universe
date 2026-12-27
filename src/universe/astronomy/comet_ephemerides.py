from datetime import date, timedelta
from pathlib import Path
import gzip
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np

API = "https://ssd.jpl.nasa.gov/api/horizons.api"
REFERENCE = "https://ssd.jpl.nasa.gov/horizons/"
BUNDLED = Path(__file__).with_name("data") / "comets_horizons.json.gz"
CACHE = Path("data/comets/horizons.json.gz")
J2000 = 2451545.0


def fetch_vectors(designation, start, stop):
    params = {
        "format": "json", "COMMAND": f"'DES={designation}; CAP'", "OBJ_DATA": "'NO'",
        "MAKE_EPHEM": "'YES'", "EPHEM_TYPE": "'VECTORS'", "CENTER": "'500@10'",
        "START_TIME": f"'{start}'", "STOP_TIME": f"'{stop}'", "STEP_SIZE": "'1 d'",
        "REF_PLANE": "'FRAME'", "REF_SYSTEM": "'ICRF'", "OUT_UNITS": "'KM-S'",
        "VEC_TABLE": "'2'", "CSV_FORMAT": "'YES'", "VEC_CORR": "'NONE'",
    }
    request = Request(API + "?" + urlencode(params), headers={"User-Agent": "Universe-Simulator/0.1"})
    with urlopen(request, timeout=60) as reply:
        raw = reply.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("Horizons response too large")
    result = json.loads(raw)["result"]
    target = next((line for line in result.splitlines() if line.startswith("Target body name:")), "")
    if (f"Target body name: {designation}/" not in target or "Center body name: Sun (10)" not in result
            or "Reference frame : ICRF" not in result or "Output units    : KM-S" not in result):
        raise ValueError("Unexpected Horizons target, frame or units")
    lines = result.split("$$SOE", 1)[1].split("$$EOE", 1)[0].strip().splitlines()
    rows = []
    for line in lines:
        columns = line.split(",")
        rows.append([float(columns[0])-J2000, *(float(value)*1000. for value in columns[2:8])])
    table = np.asarray(rows)
    validate_vectors(table)
    return {"designation": designation, "target": target, "reference": REFERENCE,
            "frame": "heliocentric ICRF geometric; TDB days from J2000; m, m/s", "rows": rows}


def validate_vectors(table):
    if (table.ndim != 2 or table.shape[1] != 7 or len(table) < 2 or not np.isfinite(table).all()
            or np.any(np.diff(table[:,0]) <= 0.) or np.max(np.diff(table[:,0])) > 1.01):
        raise ValueError("Invalid daily Horizons state-vector table")


def read_payload(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, EOFError):
        return {}


def load_ephemerides(comets, cache=CACHE):
    payload = read_payload(BUNDLED)
    payload.update(read_payload(cache))
    tables = {}
    for comet in comets:
        try:
            item = payload[comet.key]
            if item["designation"] != comet.designation:
                continue
            table = np.asarray(item["rows"], dtype=float)
            validate_vectors(table)
            tables[comet.key] = table
        except (KeyError, TypeError, ValueError):
            continue
    return tables


def interpolate_position(table, time):
    if not table[0,0] <= time <= table[-1,0]:
        return None
    i = min(len(table)-2, max(0, int(np.searchsorted(table[:,0], time, side="right")-1)))
    start, end = table[i], table[i+1]
    duration = end[0]-start[0]
    f = (time-start[0])/duration
    t2, t3 = f*f, f*f*f
    seconds = duration*86400.
    return ((2*t3-3*t2+1)*start[1:4] + (t3-2*t2+f)*seconds*start[4:7]
            + (-2*t3+3*t2)*end[1:4] + (t3-t2)*seconds*end[4:7])


def interpolate_velocity(table, time):
    if not table[0,0] <= time <= table[-1,0]:
        return None
    i = min(len(table)-2, max(0, int(np.searchsorted(table[:,0], time, side="right")-1)))
    start, end = table[i], table[i+1]
    duration = end[0]-start[0]
    f = (time-start[0])/duration
    seconds = duration*86400.
    return ((6*f*f-6*f)*(start[1:4]-end[1:4])/seconds
            + (3*f*f-4*f+1)*start[4:7] + (3*f*f-2*f)*end[4:7])


def download_ephemerides(comets, path=CACHE, start=None, stop=None):
    today = date.today()
    start = start or (today-timedelta(days=365)).isoformat()
    stop = stop or (today+timedelta(days=730)).isoformat()
    payload = read_payload(path)
    failures = 0
    for comet in comets:
        try:
            payload[comet.key] = fetch_vectors(comet.designation, start, stop)
            print(f"{comet.name}: Horizons {start} through {stop}")
        except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
            failures += 1
            print(f"{comet.name}: Horizons download failed: {error}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as file:
        json.dump(payload, file, separators=(",", ":"))
    temporary.replace(path)
    return failures
