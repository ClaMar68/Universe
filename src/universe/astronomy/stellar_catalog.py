from dataclasses import dataclass
from math import cos, isfinite, pi, radians, sin
from pathlib import Path
import csv
import gzip
from io import BytesIO, StringIO
import ssl
from urllib.error import HTTPError
from xml.etree import ElementTree
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np

from universe.navigation.travel import LIGHT_YEAR_M, JULIAN_YEAR_SECONDS

PARSEC_M = 3.085677581491367e16
SOLAR_RADIUS_M = 695700000.0
MAS_RAD = pi / (180 * 3600 * 1000)
GAIA_URL = "https://gea.esac.esa.int/archive/"
CATALOG_PATH = Path("data/stars/gaia_dr3.csv")
HYG_PATH = Path(__file__).with_name("data") / "hyg_bright.csv.gz"
HYG_SOURCE = "https://github.com/astronexus/HYG-Database/blob/main/hyg/CURRENT/hygdata_v41.csv"
GAIA_COLUMNS = (
    "source_id", "ra", "dec", "parallax", "pmra", "pmdec", "radial_velocity",
    "phot_g_mean_mag", "teff_gspphot", "radius_gspphot", "ref_epoch",
)
GAIA_HATS_ROOT = "stpubdata/gaia/gaia_dr3/public/hats/gaia"
GAIA_HATS_FILES_PER_FACE = 3
GAIA_HATS_STARS_PER_FILE = 1250
GAIA_SERVICES = (
    ("ESA Gaia Archive", "https://gea.esac.esa.int/tap-server/tap/sync", "esa"),
    ("GAVO Data Center", "https://dc.g-vo.org/tap/sync", "gavo"),
    ("NOIRLab Astro Data Lab", "https://datalab.noirlab.edu/tap/sync", "noirlab"),
    ("ARI Heidelberg", "https://gaia.ari.uni-heidelberg.de/tap/sync", "esa"),
    ("CDS VizieR", "https://tapvizier.cds.unistra.fr/TAPVizieR/tap/sync", "vizier"),
)
GAIA_BATCHES = tuple(
    (limit, selection, face)
    for limit, selection in (
        (2500, "{p} >= 2 AND {g} < 14"),
        (1250, "{p} >= 0.1 AND {p} < 2 AND {g} < 9"),
    )
    for face in range(12)
)
GAIA_REQUIRED = tuple(key for key in GAIA_COLUMNS if key not in ("teff_gspphot", "radius_gspphot"))


def gaia_query(batch, schema="esa"):
    limit, selection, face = batch
    lower, upper = face * 2**59, (face + 1) * 2**59
    if schema == "vizier":
        columns = (
            '"Source" AS source_id, "RA_ICRS" AS ra, "DE_ICRS" AS dec, '
            '"Plx" AS parallax, "pmRA" AS pmra, "pmDE" AS pmdec, '
            '"RV" AS radial_velocity, "Gmag" AS phot_g_mean_mag, '
            '"Teff" AS teff_gspphot'
        )
        table = '"I/355/gaiadr3"'
        p, g, sid = '"Plx"', '"Gmag"', '"Source"'
        snr = '"e_Plx" > 0 AND "Plx" >= 10 * "e_Plx"'
        motion = '"pmRA" IS NOT NULL AND "pmDE" IS NOT NULL AND "RV" IS NOT NULL'
    else:
        p, g, sid = "parallax", "phot_g_mean_mag", "source_id"
        motion = "pmra IS NOT NULL AND pmdec IS NOT NULL AND radial_velocity IS NOT NULL"
        if schema == "gavo":
            columns = ", ".join(key for key in GAIA_REQUIRED if key != "ref_epoch")
            table = "gaia.dr3lite"
            snr = "parallax_error > 0 AND parallax >= 10 * parallax_error"
        else:
            columns = ", ".join(key for key in GAIA_COLUMNS if key != "radius_gspphot")
            table = "gaia_dr3.gaia_source" if schema == "noirlab" else "gaiadr3.gaia_source"
            snr = "parallax_over_error >= 10"
    return (
        f"SELECT TOP {limit} {columns} FROM {table} "
        f"WHERE {p} > 0 AND {snr} AND {motion} AND {g} IS NOT NULL "
        f"AND {sid} >= {lower} AND {sid} < {upper} AND {selection.format(p=p, g=g)}"
    )


def sexagesimal(ra, dec):
    h, m, s = map(float, ra.split())
    sign = -1 if dec.startswith("-") else 1
    d, dm, ds = map(float, dec.lstrip("+-").split())
    return (h + m/60 + s/3600)*15, sign*(d + dm/60 + ds/3600)


@dataclass(frozen=True)
class Star:
    name: str
    ra_deg: float
    dec_deg: float
    parallax_mas: float
    pmra_mas_year: float
    pmdec_mas_year: float
    radial_km_s: float
    magnitude: float
    temperature_k: float
    radius_solar: float
    epoch: float
    source: str
    model_radius: bool = True

    def state(self):
        ra, dec = radians(self.ra_deg), radians(self.dec_deg)
        unit = np.array((cos(dec)*cos(ra), cos(dec)*sin(ra), sin(dec)))
        east = np.array((-sin(ra), cos(ra), 0.0))
        north = np.array((-sin(dec)*cos(ra), -sin(dec)*sin(ra), cos(dec)))
        distance = 1000/self.parallax_mas * PARSEC_M
        velocity = (unit*self.radial_km_s*1000 + distance*MAS_RAD/JULIAN_YEAR_SECONDS *
                    (east*self.pmra_mas_year+north*self.pmdec_mas_year))
        return unit*distance, velocity


def seed_star(name, ra, dec, parallax, pmra, pmdec, rv, mag, temperature, radius, reference):
    return Star(name, *sexagesimal(ra, dec), parallax, pmra, pmdec, rv,
                mag, temperature, radius, 2000.0, reference)


SEED_STARS = (
    seed_star("Proxima Centauri", "14 29 42.946133", "-62 40 46.16468",
              768.0665, -3781.741, 769.465, -20.578199, 11.13, 3000, .15,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=Proxima+Centauri"),
    seed_star("Alpha Centauri A", "14 39 36.49400", "-60 50 02.3737",
              750.81, -3679.25, 473.67, -21.4, .01, 5800, 1.22,
              "https://en.wikipedia.org/wiki/Alpha_Centauri"),
    seed_star("Barnard's Star", "17 57 48.498470", "+04 41 36.11388",
              546.9759, -801.551, 10362.394, -110.11, 9.5, 3200, .20,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=BD%2B043561a"),
    seed_star("Wolf 359", "10 56 28.920870", "+07 00 53.003285",
              415.1794, -3866.338, -2699.215, 19.57, 13.5, 2800, .16,
              "https://simbad.cfa.harvard.edu/simbad/sim-basic?Ident=Wolf+359"),
    seed_star("Sirius", "06 45 08.91728", "-16 42 58.0171",
              379.21, -546.01, -1223.07, -5.50, -1.46, 9900, 1.71,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=Sirius"),
    seed_star("Epsilon Eridani", "03 32 55.844491", "-09 27 29.73949",
              310.5773, -974.758, 20.876, 16.376, 3.7, 5100, .74,
              "https://simbad.u-strasbg.fr/simbad/sim-id?Ident=EPS+ERI"),
    seed_star("Altair", "19 50 46.99855", "+08 52 05.9563",
              194.95, 536.23, 385.29, -26.60, .76, 7700, 1.8,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=Altair"),
    seed_star("Vega", "18 36 56.33635", "+38 47 01.2802",
              130.23, 200.94, 286.23, -13.5, .026, 9600, 2.4,
              "https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=Vega"),
)


def temperature_colors(temperature):
    t = np.asarray(temperature, dtype=float)
    keys = [2500, 3300, 4500, 5800, 7500, 10000, 30000]
    palette = np.array(((1., .48, .29), (1., .65, .42), (1., .79, .59),
                        (1., .92, .79), (.92, .94, 1.), (.75, .85, 1.),
                        (.58, .72, 1.)))
    return np.stack([np.interp(t, keys, palette[:, i]) for i in range(3)], axis=-1)


def gaia_star(row):
    try:
        values = [float(row[k]) for k in ("ra", "dec", "parallax", "pmra", "pmdec",
                                         "radial_velocity", "phot_g_mean_mag", "ref_epoch")]
        ra, dec, parallax, pmra, pmdec, rv, mag, epoch = values
        sid = str(row["source_id"]).strip()
        if (not sid.isdigit() or not all(map(isfinite, values)) or parallax <= 0 or
                not 0 <= ra < 360 or not -90 <= dec <= 90):
            return None
        try:
            temperature = float(row["teff_gspphot"])
        except (ValueError, TypeError):
            temperature = 5800
        if not isfinite(temperature) or not 2000 <= temperature <= 60000:
            temperature = 5800
        try:
            radius = float(row["radius_gspphot"])
        except (ValueError, TypeError):
            radius = float("nan")
        estimated = not isfinite(radius) or not .001 <= radius <= 3000
        if estimated:
            radius = 1.0
        return Star(f"Gaia DR3 {sid}", ra, dec, parallax, pmra, pmdec, rv, mag,
                    temperature, radius, epoch, GAIA_URL, estimated)
    except (ValueError, TypeError, KeyError):
        return None


def hyg_star(row):
    try:
        ident = int(row["id"])
        ra = float(row["ra"])*15.
        dec = float(row["dec"])
        distance = float(row["dist"])
        magnitude = float(row["mag"])
        if ident <= 0 or not all(map(isfinite, (ra, dec, distance, magnitude))):
            return None
        if not (0 <= ra < 360 and -90 <= dec <= 90 and 0 < distance < 100000 and magnitude <= 9.):
            return None
        def optional(key, default):
            try:
                value = float(row[key])
                return value if isfinite(value) else default
            except (ValueError, KeyError, TypeError):
                return default
        bv = optional("ci", .656)
        bv = min(2.4, max(-.35, bv))
        temperature = 4600.*(1/(.92*bv+1.7)+1/(.92*bv+.62))
        temperature = min(30000., max(2500., temperature))
        luminosity = max(1e-6, optional("lum", 1.))
        radius = min(3000., max(.01, luminosity**.5*(5772./temperature)**2))
        hip = row.get("hip", "").strip()
        name = row.get("proper", "").strip() or (f"HIP {hip}" if hip else f"HYG {ident}")
        star = Star(name, ra, dec, 1000./distance, optional("pmra", 0.),
                    optional("pmdec", 0.), optional("rv", 0.), magnitude,
                    temperature, radius, 2000., HYG_SOURCE, True)
        aliases = (f"HYG {ident}", f"HIP {hip}" if hip else "", row.get("proper", "").strip())
        return star, tuple(alias.casefold() for alias in aliases if alias)
    except (ValueError, TypeError, KeyError):
        return None


def read_hyg(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if not {"id", "hip", "proper", "ra", "dec", "dist", "pmra", "pmdec", "rv", "mag", "ci", "lum"}.issubset(reader.fieldnames or ()):
            raise ValueError("Incomplete HYG catalogue columns")
        return [result for row in reader if (result := hyg_star(row)) is not None]


class StarCatalog:
    def __init__(self, path=CATALOG_PATH, bright_path=None):
        self.stars = list(SEED_STARS)
        self.cache_error = None
        self.hyg_error = None
        self.hyg_count = 0
        self.aliases = {}
        path = Path(path)
        if bright_path is None and path == CATALOG_PATH:
            bright_path = HYG_PATH
        if path.exists():
            try:
                with path.open(newline="", encoding="utf-8-sig") as file:
                    reader = csv.DictReader(file)
                    if not set(GAIA_COLUMNS).issubset(reader.fieldnames or ()):
                        raise ValueError("Incomplete Gaia cache columns")
                    seen = set()
                    for row in reader:
                        star = gaia_star(row)
                        if star is not None and star.name not in seen:
                            self.stars.append(star)
                            seen.add(star.name)
            except (OSError, ValueError, UnicodeError, csv.Error) as error:
                self.stars = list(SEED_STARS)
                self.cache_error = str(error)
        self._arrays()
        if len(self.stars) > len(SEED_STARS):
            self._remove_seed_duplicates()
        self.gaia_count = len(self.stars) - len(SEED_STARS)
        if bright_path is not None:
            try:
                self._merge_hyg(read_hyg(bright_path))
            except (OSError, EOFError, ValueError, UnicodeError, csv.Error) as error:
                self.hyg_error = str(error)

    def _arrays(self):
        ra = np.deg2rad([s.ra_deg for s in self.stars])
        dec = np.deg2rad([s.dec_deg for s in self.stars])
        cr, sr, cd, sd = np.cos(ra), np.sin(ra), np.cos(dec), np.sin(dec)
        unit = np.column_stack((cd*cr, cd*sr, sd))
        east = np.column_stack((-sr, cr, np.zeros(len(ra))))
        north = np.column_stack((-sd*cr, -sd*sr, cd))
        distance = PARSEC_M*1000./np.array([s.parallax_mas for s in self.stars])
        pmra = np.array([s.pmra_mas_year for s in self.stars])
        pmdec = np.array([s.pmdec_mas_year for s in self.stars])
        rv = np.array([s.radial_km_s for s in self.stars])
        self.reference_m = unit*distance[:, None]
        self.velocity_m_s = unit*rv[:, None]*1000 + (east*pmra[:, None]+north*pmdec[:, None])*(distance*MAS_RAD/JULIAN_YEAR_SECONDS)[:, None]
        self.position_j2000_m = self.reference_m + self.velocity_m_s * np.array(
            [(2000-star.epoch)*JULIAN_YEAR_SECONDS for star in self.stars])[:, None]
        self.radii_m = np.array([star.radius_solar*SOLAR_RADIUS_M for star in self.stars])
        self.temperature_k = np.array([star.temperature_k for star in self.stars])
        self.colors = temperature_colors(self.temperature_k)
        d_pc = np.linalg.norm(self.reference_m, axis=1)/PARSEC_M
        self.absolute_mag = np.array([s.magnitude for s in self.stars]) - 5*np.log10(d_pc/10)

    def _remove_seed_duplicates(self):
        count = len(SEED_STARS)
        other = self.position_j2000_m[count:]
        norms = np.linalg.norm(other, axis=1)
        directions = other/norms[:, None]
        keep = np.ones(len(other), dtype=bool)
        for seed in self.position_j2000_m[:count]:
            d = np.linalg.norm(seed)
            aligned = (directions @ (seed/d)) > cos(radians(10/3600))
            keep &= ~(aligned & (np.abs(norms-d) < .02*d))
        self.stars = self.stars[:count]+[s for s, k in zip(self.stars[count:], keep, strict=True) if k]
        self._arrays()

    def _merge_hyg(self, records):
        from scipy.spatial import cKDTree

        if not records:
            return
        existing = self.position_j2000_m
        existing_distance = np.linalg.norm(existing, axis=1)
        tree = cKDTree(existing/existing_distance[:, None])
        incoming = [star for star, _ in records]
        ra = np.deg2rad([s.ra_deg for s in incoming])
        dec = np.deg2rad([s.dec_deg for s in incoming])
        incoming_direction = np.column_stack((np.cos(dec)*np.cos(ra), np.cos(dec)*np.sin(ra), np.sin(dec)))
        incoming_distance = PARSEC_M*1000./np.array([s.parallax_mas for s in incoming])
        separation, nearest = tree.query(incoming_direction, k=1)
        seed_names = {star.name.casefold(): i for i, star in enumerate(self.stars[:len(SEED_STARS)])}
        for i, ((star, aliases), match) in enumerate(zip(records, nearest, strict=True)):
            match = int(match)
            same_angle = separation[i] <= 2*sin(radians(6/3600)/2)
            similar_distance = abs(existing_distance[match]-incoming_distance[i]) <= .4*max(existing_distance[match], incoming_distance[i])
            if star.name.casefold() in seed_names:
                target = seed_names[star.name.casefold()]
            elif same_angle and similar_distance:
                target = match
            else:
                target = len(self.stars)
                self.stars.append(star)
                self.hyg_count += 1
            for alias in aliases:
                previous = self.aliases.get(alias)
                if previous is None and alias not in self.aliases:
                    self.aliases[alias] = target
                elif previous != target:
                    self.aliases[alias] = None
        self._arrays()

    def __len__(self):
        return len(self.stars)

    def positions_m(self, days_j2000):
        return self.position_j2000_m + self.velocity_m_s*(days_j2000*86400)

    def nearest(self, position_m, current_positions):
        delta = current_positions-np.asarray(position_m)
        return int(np.argmin(np.einsum("ij,ij->i", delta, delta)))

    def find(self, query):
        query = query.strip().casefold()
        if not query:
            return None
        if query in self.aliases and self.aliases[query] is not None:
            return self.aliases[query]
        exact = [i for i, star in enumerate(self.stars)
                 if star.name.casefold() == query or star.name.casefold() == "gaia dr3 "+query]
        if exact:
            return exact[0]
        partial = [i for i, star in enumerate(self.stars) if query in star.name.casefold()]
        return partial[0] if len(partial) == 1 else None


def _gaia_ssl_context():
    context = ssl.create_default_context()
    try:
        import certifi
    except ImportError:
        pass
    else:
        context.load_verify_locations(cafile=certifi.where())
    return context


def _tap_error_detail(payload):
    try:
        root = ElementTree.fromstring(payload)
        for node in root.iter():
            if node.tag.rsplit("}", 1)[-1] == "INFO" and node.get("name", "").upper() == "QUERY_STATUS":
                if node.get("value", "").upper() == "ERROR":
                    return " ".join("".join(node.itertext()).split())[:600] or "TAP query error"
    except ElementTree.ParseError:
        pass
    text = " ".join(payload.decode("utf-8", errors="replace").split())
    return text[:600]


def _gaia_rows(payload):
    if payload.lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"<"):
        from astropy.io.votable import parse
        try:
            xml = parse(BytesIO(payload))
        except Exception as error:
            raise RuntimeError(f"Invalid TAP VOTable: {_tap_error_detail(payload)}") from error
        resources = list(xml.resources)
        infos = list(xml.infos)
        while resources:
            resource = resources.pop()
            infos.extend(resource.infos)
            resources.extend(resource.resources)
        for info in infos:
            if info.name == "QUERY_STATUS" and info.value == "ERROR":
                raise RuntimeError(info.content or "TAP query error")
            if info.name == "QUERY_STATUS" and info.value == "OVERFLOW":
                raise RuntimeError("TAP result exceeded its row limit")
        table = xml.get_first_table().to_table(use_names_over_ids=True)
        return table.colnames, (
            {key: "" if np.ma.is_masked(row[key]) else str(row[key]) for key in table.colnames}
            for row in table
        )
    reader = csv.DictReader(StringIO(payload.decode("utf-8-sig")), strict=True)
    return reader.fieldnames or (), reader


def _gaia_request(service, batch):
    name, url, schema = service
    query = gaia_query(batch, schema)
    parameters = urlencode({
        "REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "votable",
        "MAXREC": batch[0], "QUERY": query,
    }).encode("ascii")
    request = Request(url, data=parameters, headers={
        "User-Agent": "Universe-Simulator/0.1 (Gaia DR3 catalogue importer)",
        "Accept": "application/x-votable+xml, application/xml, text/csv;q=0.8, */*;q=0.1",
        "Content-Type": "application/x-www-form-urlencoded",
    })
    try:
        with urlopen(request, timeout=90, context=_gaia_ssl_context()) as response:
            payload = response.read()
    except HTTPError as error:
        try:
            detail = _tap_error_detail(error.read(16384))
        except Exception:
            detail = ""
        raise RuntimeError(f"HTTP {error.code} {error.reason}: {detail}".rstrip(": ")) from error
    headers, rows = _gaia_rows(payload)
    names = {field.strip().casefold() for field in headers}
    required = set(GAIA_REQUIRED)
    fixed_epoch = schema in ("vizier", "gavo")
    if fixed_epoch:
        required.remove("ref_epoch")
    if not required.issubset(names):
        raise RuntimeError(f"{name} returned incompatible columns; missing {', '.join(sorted(required-names))}")
    records = {}
    for raw_row in rows:
        row = {key.strip().casefold(): value for key, value in raw_row.items() if key is not None}
        if fixed_epoch:
            row["ref_epoch"] = "2016.0"
        record = {key: (row.get(key) or "").strip() for key in GAIA_COLUMNS}
        if gaia_star(record) is not None:
            records[record["source_id"]] = record
    if not records:
        raise RuntimeError(f"{name} returned no valid Gaia stars for this batch")
    return records


def _read_gaia_cache(path):
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not set(GAIA_COLUMNS).issubset(reader.fieldnames or ()):
            raise ValueError(f"Existing Gaia cache has incomplete columns: {path}")
        return {row["source_id"]: {key: row[key] for key in GAIA_COLUMNS}
                for row in reader if gaia_star(row) is not None}


def _save_gaia_cache(path, records):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=GAIA_COLUMNS)
        writer.writeheader()
        writer.writerows(records.values())
    tmp.replace(path)


def _merge_gaia_records(records, incoming):
    for source_id, record in incoming.items():
        previous = records.get(source_id, {})
        for key in ("teff_gspphot", "radius_gspphot"):
            if not record[key] and previous.get(key):
                record[key] = previous[key]
        records[source_id] = record


def _hats_partitions(filesystem):
    import pyarrow.fs as fs

    try:
        with filesystem.open_input_file(f"{GAIA_HATS_ROOT}/partition_info.csv") as handle:
            reader = csv.DictReader(StringIO(handle.read().decode("utf-8-sig")))
            partitions = []
            for raw in reader:
                row = {key.strip().casefold(): value for key, value in raw.items()}
                partitions.append((int(row["norder"]), int(row["npix"])))
            if partitions:
                return partitions
    except Exception as error:
        print(f"HATS partition index unavailable; listing catalog files: {error}", flush=True)
    partitions = []
    for item in filesystem.get_file_info(fs.FileSelector(f"{GAIA_HATS_ROOT}/dataset", recursive=True)):
        if not item.path.endswith(".parquet"):
            continue
        chunks = item.path.split("/")
        order = next((part[7:] for part in chunks if part.startswith("Norder=")), None)
        pixel = next((part[5:-8] for part in chunks if part.startswith("Npix=") and part.endswith(".parquet")), None)
        if order is not None and pixel is not None:
            partitions.append((int(order), int(pixel)))
    return partitions


def _select_hats_partitions(partitions):
    faces = [[] for _ in range(12)]
    for order, pixel in set(partitions):
        if not 0 <= order <= 29 or not 0 <= pixel < 12*4**order:
            continue
        face = pixel // 4**order
        center = (pixel + .5)/4**order - face
        faces[face].append((center, order, pixel))
    selected = []
    for i in range(GAIA_HATS_FILES_PER_FACE):
        target = (i + .5)/GAIA_HATS_FILES_PER_FACE
        for items in faces:
            available = [item for item in items if item[1:] not in selected]
            if available:
                _, order, pixel = min(available, key=lambda item: (abs(item[0]-target), item[1], item[2]))
                selected.append((order, pixel))
    return selected


def _hats_file_records(filesystem, file_path):
    import pyarrow.dataset as ds

    dataset = ds.dataset(file_path, filesystem=filesystem, format="parquet")
    names = set(dataset.schema.names)
    required = set(GAIA_REQUIRED) - {"ref_epoch"}
    if not required.issubset(names):
        raise RuntimeError(f"Incomplete HATS astrometry columns: {', '.join(sorted(required-names))}")
    columns = [key for key in GAIA_COLUMNS if key in names]
    p, g = ds.field("parallax"), ds.field("phot_g_mean_mag")
    if "parallax_over_error" in names:
        quality = ds.field("parallax_over_error") >= 10
    elif "parallax_error" in names:
        error = ds.field("parallax_error")
        quality = (error > 0) & (p >= error*10)
    else:
        raise RuntimeError("HATS catalog has no parallax uncertainty column")
    selection = quality & (
        ((p >= 2) & (g < 14)) | ((p >= .1) & (p < 2) & (g < 9))
    )
    for name in ("pmra", "pmdec", "radial_velocity"):
        selection = selection & ds.field(name).is_valid()
    table = dataset.to_table(columns=columns, filter=selection)
    nearby, distant = [], []
    for row in table.to_pylist():
        row.setdefault("ref_epoch", 2016.0)
        record = {key: "" if row.get(key) is None else str(row[key]) for key in GAIA_COLUMNS}
        star = gaia_star(record)
        if star is not None:
            (nearby if star.parallax_mas >= 2 else distant).append(record)
    nearby.sort(key=lambda row: float(row["parallax"]), reverse=True)
    distant.sort(key=lambda row: float(row["phot_g_mean_mag"]))
    limit = GAIA_HATS_STARS_PER_FILE
    distant_quota = min(len(distant), limit*3//10)
    near_count = min(len(nearby), limit-distant_quota)
    distant_count = min(len(distant), limit-near_count)
    return {row["source_id"]: row for row in nearby[:near_count] + distant[:distant_count]}


def _download_hats(path, records):
    from pyarrow.fs import S3FileSystem

    print("Reading Gaia DR3 directly from the public STScI/MAST HATS Parquet catalog.", flush=True)
    try:
        filesystem = S3FileSystem(anonymous=True, region="us-east-1", connect_timeout=15, request_timeout=60)
        partitions = _select_hats_partitions(_hats_partitions(filesystem))
        if not partitions:
            raise RuntimeError("No Gaia catalog partitions found")
    except Exception as error:
        print(f"MAST catalog unavailable: {error}", flush=True)
        return None
    successful = failed = consecutive_failures = valid_partitions = 0
    for index, (order, pixel) in enumerate(partitions, 1):
        file_path = f"{GAIA_HATS_ROOT}/dataset/Norder={order}/Dir={pixel//10000*10000}/Npix={pixel}.parquet"
        print(f"MAST partition {index}/{len(partitions)}: order {order}, pixel {pixel}", flush=True)
        try:
            incoming = _hats_file_records(filesystem, file_path)
        except Exception as error:
            failed += 1
            consecutive_failures += 1
            print(f"MAST partition failed: {error}", flush=True)
            if consecutive_failures >= 2:
                break
            continue
        consecutive_failures = 0
        successful += 1
        if incoming:
            valid_partitions += 1
            _merge_gaia_records(records, incoming)
            _save_gaia_cache(path, records)
        print(f"MAST: {len(incoming):,} valid rows; {len(records):,} unique Gaia DR3 sources cached.", flush=True)
    if not valid_partitions:
        print("MAST returned no usable catalog; trying TAP services.", flush=True)
        return None
    if failed:
        print(f"MAST download partial: {successful}/{len(partitions)} partitions; {len(records):,} cached stars.", flush=True)
        return 1
    print(f"MAST download complete: {len(records):,} unique Gaia DR3 sources available offline.", flush=True)
    return 0


def download_gaia(path=CATALOG_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    records = _read_gaia_cache(path)
    print(f"Downloading Gaia DR3 six-dimensional star sample ({len(records):,} cached sources).", flush=True)
    try:
        result = _download_hats(path, records)
    except ImportError as error:
        print(f"Direct Parquet import unavailable: {error}", flush=True)
        result = None
    if result is not None:
        return result
    return _download_tap(path, records)


def _download_tap(path, records):
    completed = 0
    services = list(GAIA_SERVICES)
    for index, batch in enumerate(GAIA_BATCHES, 1):
        for service in services:
            print(f"Batch {index}/{len(GAIA_BATCHES)}: {service[0]} (up to {batch[0]:,} stars)...", flush=True)
            try:
                incoming = _gaia_request(service, batch)
            except Exception as error:
                print(f"{service[0]} failed: {error}", flush=True)
                continue
            _merge_gaia_records(records, incoming)
            _save_gaia_cache(path, records)
            completed += 1
            print(f"Saved {len(records):,} unique Gaia DR3 sources to {path}", flush=True)
            services = [service] + [other for other in services if other != service]
            break
        else:
            print(f"All Gaia services failed for batch {index}; previous cache retained.", flush=True)
            break
    if completed != len(GAIA_BATCHES):
        print(f"Download incomplete: {completed}/{len(GAIA_BATCHES)} batches finished. "
              f"{len(records):,} cached sources are available. Run again to retry.", flush=True)
        return 1
    print(f"Download complete: {len(records):,} unique Gaia DR3 sources available offline.", flush=True)
    return 0
