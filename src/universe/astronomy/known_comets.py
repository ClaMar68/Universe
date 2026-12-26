from dataclasses import dataclass, replace
from pathlib import Path
from math import isfinite
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

JPL_API = "https://ssd-api.jpl.nasa.gov/sbdb.api"
JPL_REFERENCE = "https://ssd.jpl.nasa.gov/sb/orbits.html"
CACHE = Path("data/comets/sbdb.json")
BUNDLED = Path(__file__).with_name("data") / "comets_sbdb.json"
J2000 = 2451545.0


@dataclass(frozen=True, slots=True)
class KnownComet:
    key: str
    designation: str
    name: str
    a: float
    e: float
    inc: float
    node: float
    arg: float
    perihelion_jd: float
    epoch_jd: float
    radius_km: float
    axes: tuple[float, float, float]
    neck: float
    spin_h: float
    source: str
    estimate: str = "Historical osculating elements (two-body approximation)"


KNOWN_COMETS = (
    KnownComet("halley", "1P", "1P/Halley", 17.92863505, .96793600, 162.19053004,
               59.098947206124, 112.24143146378, 2446469.9736, 2439875.5,
               7.5, (1., .48, .48), .04, 52.8, "https://theskylive.com/halley-info"),
    KnownComet("67p", "67P", "67P/Churyumov-Gerasimenko", 3.46224949, .64090813, 7.04029494,
               50.13557377155, 12.798249702282, 2457247.5887, 2457305.5,
               2.2, (1., .64, .62), .55, 12.4, "https://theskylive.com/67p-info"),
    KnownComet("hartley2", "103P", "103P/Hartley 2", 3.47565249, .69359786, 13.59946823,
               219.74217403318, 181.32184527403, 2457863.9580, 2457152.5,
               1.1, (1., .40, .38), .62, 18., "https://theskylive.com/103p-info"),
    KnownComet("tempel1", "9P", "9P/Tempel 1", 3.14609306, .50969595, 10.47345885,
               68.753115279425, 179.19792474471, 2457603.0715, 2457475.5,
               3.8, (1., .76, .68), .02, 40.8, "https://theskylive.com/9p-info"),
)


def comet_from_sbdb(comet: KnownComet, payload: dict) -> KnownComet:
    designation = str(payload["object"]["des"]).strip()
    if designation != comet.designation:
        raise ValueError(f"Unexpected comet designation: {designation}")
    orbit = payload["orbit"]
    elements = {item["name"]: float(item["value"]) for item in orbit["elements"] if item.get("value") is not None}
    e = elements["e"]
    a = elements["q"] / (1. - e) if 0. < e < 1. else 0.
    values = (a, e, elements["i"], elements["om"], elements["w"], elements["tp"], float(orbit["epoch"]))
    if not all(map(isfinite, values)) or a <= 0. or not 0. < e < 1. or not 0. <= values[2] <= 180.:
        raise ValueError("An elliptic heliocentric comet orbit is required")
    return replace(comet, a=a, e=e, inc=values[2], node=values[3], arg=values[4],
                   perihelion_jd=values[5], epoch_jd=values[6], source=JPL_REFERENCE,
                   estimate="JPL SBDB osculating elements (two-body approximation)")


def load_known_comets(path: Path = CACHE):
    data = []
    for source in (path, BUNDLED):
        try:
            payload = json.loads(source.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                data.append(payload)
        except (OSError, ValueError):
            pass
    result = []
    for comet in KNOWN_COMETS:
        for payload in data:
            try:
                result.append(comet_from_sbdb(comet, payload[comet.key]))
                break
            except (KeyError, TypeError, ValueError, ZeroDivisionError, AttributeError):
                continue
        else:
            result.append(comet)
    return tuple(result)


def download_comets(path: Path = CACHE) -> int:
    payloads = {}
    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(existing, dict):
            payloads = existing
    except (OSError, ValueError):
        pass
    failures = 0
    for comet in KNOWN_COMETS:
        try:
            url = JPL_API + "?" + urlencode({"sstr": comet.designation, "full-prec": "true"})
            with urlopen(Request(url, headers={"User-Agent": "Universe-Simulator/0.1"}), timeout=30) as reply:
                raw = reply.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError("JPL response too large")
            data = json.loads(raw)
            updated = comet_from_sbdb(comet, data)
            payloads[comet.key] = data
            print(f"{updated.name}: JPL epoch {updated.epoch_jd:.1f}")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            failures += 1
            print(f"{comet.name}: download failed; using cached or historical orbit: {error}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payloads, indent=2), encoding="utf-8")
    temporary.replace(path)
    from universe.astronomy.comet_ephemerides import download_ephemerides

    return failures + download_ephemerides(KNOWN_COMETS)
