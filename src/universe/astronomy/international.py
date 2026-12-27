from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPSHandler, HTTPRedirectHandler, build_opener
import csv
import json
import math
import shutil
import ssl
import tarfile

import numpy as np

DIRECTORY = Path("data/international")
DATA_DIR = Path(__file__).with_name("data")
LAMOST_REFERENCE = "https://doi.org/10.12149/100036"
EU_REFERENCE = "https://exoplanet.eu/catalog/"
MARS_REFERENCE = "https://doi.org/10.12350/CLPDS.GRAS.TW1.MoRIC-DOM_076_Global.vA"
MARS_CREDIT = ("Tianwen-1 MoRIC / CLPDS, NAOC/GRAS, Chinese Academy of Sciences; "
               "Liu et al. (2024), doi:10.1016/j.scib.2024.04.045; CDS HiPS (ODbL-1.0); "
               "resampled Allsky preview to equirectangular east-positive longitude")
MARS_URL = "https://alasky.cds.unistra.fr/Planets/CDS_P_Mars_Tianwen1-MoRIC/Norder3/Allsky.png"
RYUGU_REFERENCE = "https://doi.org/10.1126/science.aav8032"
RYUGU_URL = "https://data.darts.isas.jaxa.jp/pub/hayabusa2/paper/Watanabe_2019/SHAPE_SFM_49k_v20180804.obj"
MARS_METADATA = "https://alasky.cds.unistra.fr/Planets/CDS_P_Mars_Tianwen1-MoRIC/properties"


@dataclass(frozen=True)
class Archive:
    name: str
    filename: str
    url: str
    source: str
    max_bytes: int


ARCHIVES = (
    Archive("JPL DE440s (USA)", "de440s.bsp",
        "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp",
        "https://ssd.jpl.nasa.gov/announcements/an20210412a.html", 40_000_000),
    Archive("IAA RAS EPM2021 (Russia)", "epm2021.bsp",
        "https://ftp.iaaras.ru/pub/epm/EPM2021/SPICE/epm2021.bsp",
        "https://iaaras.ru/en/dept/ephemeris/epm/2021/", 180_000_000),
    Archive("IMCCE INPOP21a (France)", "inpop21a.tar.gz",
        "https://ftp.imcce.fr/pub/ephem/planets/inpop21a/inpop21a_TDB_m100_p100_spice.tar.gz",
        "https://ftp.imcce.fr/pub/ephem/planets/inpop21a/", 35_000_000),
    Archive("LAMOST phase I QSO (China)", "lamost-quasars.fits",
        "https://nadc.china-vo.org/data/s-data/dataset/lamost_quasar_catalog/lamost_phase1_v03.fits",
        LAMOST_REFERENCE, 145_000_000),
    Archive("Exoplanet.eu (France)", "exoplanet-eu.csv",
        "https://exoplanet.eu/catalog/csv/", EU_REFERENCE, 30_000_000),
    Archive("Tianwen-1 MoRIC / CDS HiPS (China / France)", "mars-allsky.png",
        MARS_URL, MARS_REFERENCE, 20_000_000),
    Archive("JAXA Hayabusa2 Ryugu (Japan)", "ryugu-49k.obj",
        RYUGU_URL, RYUGU_REFERENCE, 10_000_000),
)


def file_digest(path):
    with Path(path).open("rb") as f:
        digest = sha256()
        while chunk := f.read(1024*1024):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def metadata_path(path):
    path = Path(path)
    return path.with_suffix(path.suffix+".json")


def verified(path, url):
    try:
        record = json.loads(metadata_path(path).read_text(encoding="utf-8"))
        return record["url"] == url and record["sha256"] == file_digest(path)
    except (OSError,ValueError,TypeError,KeyError):
        return False


def record(path, archive, **extra):
    write_json(metadata_path(path),{"url":archive.url,"source":archive.source,
        "archive":archive.name,"sha256":file_digest(path),
        "bytes":Path(path).stat().st_size,"retrieved_utc":datetime.now(timezone.utc).isoformat(),**extra})


def validate_archive(path, archive):
    with Path(path).open("rb") as file:
        header = file.read(16)
    name = archive.filename
    if name.endswith(".bsp"):
        if not header.startswith(b"DAF/SPK"):
            raise ValueError("Not a binary SPICE ephemeris")
        from .international_ephemeris import validate_kernel
        validate_kernel(path)
    elif name.endswith(".tar.gz"):
        with tarfile.open(path,"r:gz") as source:
            member = source.getmember("inpop21a_TDB_m100_p100_spice.bsp")
            if not member.isfile() or not 1_000_000 < member.size <= 35_000_000:
                raise ValueError("Unexpected INPOP state kernel")
            with source.extractfile(member) as f:
                if not f.read(8).startswith(b"DAF/SPK"):
                    raise ValueError("Invalid INPOP SPK header")
    elif name.endswith(".fits"):
        if not header.startswith(b"SIMPLE"):
            raise ValueError("Not a FITS catalogue")
        if not lamost_rows(path):
            raise ValueError("No quality-filtered LAMOST records")
    elif name.endswith(".csv"):
        with Path(path).open(encoding="utf-8-sig",newline="") as file:
            reader=csv.DictReader(file)
            if not {"name","planet_status","radius","orbital_period","semi_major_axis"}.issubset(reader.fieldnames or ()):
                raise ValueError("Unexpected Exoplanet.eu schema")
            if not any(row["planet_status"].strip().casefold()=="confirmed" for row in reader):
                raise ValueError("No confirmed exoplanets")
    elif name.endswith(".obj"):
        ryugu_shape_summary(path)
    elif name.endswith(".png"):
        from PIL import Image
        with Image.open(path) as image:
            if image.format!="PNG" or image.size!=(1728,1856):
                raise ValueError("Unexpected order-3 HiPS Allsky image size")
            image.verify()


class HTTPSOnlyRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme.lower() != "https":
            raise HTTPError(req.full_url,code,"Non-HTTPS archive redirect refused",headers,fp)
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def archive_https_context():
    import certifi
    import truststore

    context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.verify_mode=ssl.CERT_REQUIRED
    context.check_hostname=True
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile=certifi.where())
    return context


def open_archive(request, timeout=90):
    if urlsplit(request.full_url).scheme.lower() != "https":
        raise ValueError("Non-HTTPS archive URL refused")
    opener=build_opener(HTTPSHandler(context=archive_https_context()),HTTPSOnlyRedirectHandler())
    try:
        return opener.open(request,timeout=timeout)
    except URLError as error:
        if isinstance(error.reason,ssl.SSLCertVerificationError):
            raise OSError(
                f"TLS certificate verification failed: {error.reason}. "
                "System trust store and public CA bundle were used; "
                "check system time, certificate-chain access or the archive provider. "
                "No insecure retry was attempted."
            ) from error
        raise


def fetch_archive(archive, directory=DIRECTORY):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    target=directory/archive.filename
    if verified(target,archive.url):
        print(f"{archive.name}: verified local cache",flush=True)
        return target
    temp=None
    try:
        req=Request(archive.url,headers={"User-Agent":"Universe scientific simulator / v13"})
        with open_archive(req,timeout=90) as response, NamedTemporaryFile(dir=directory,delete=False) as out:
            temp=Path(out.name)
            size=0
            while chunk:=response.read(1024*1024):
                size+=len(chunk)
                if size>archive.max_bytes:
                    raise ValueError("Archive exceeds size limit")
                out.write(chunk)
            expected=response.headers.get("Content-Length")
            if expected and size!=int(expected):
                raise ValueError("Incomplete HTTP response")
        validate_archive(temp,archive)
        temp.replace(target)
        record(target,archive)
        print(f"{archive.name}: {size:,} bytes verified",flush=True)
        return target
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def extract_inpop(path, directory=DIRECTORY):
    archive=ARCHIVES[2]
    target=Path(directory)/"inpop21a.bsp"
    if verified(target,archive.url):
        return target
    temp=None
    try:
        with tarfile.open(path,"r:gz") as tar:
            member=tar.getmember("inpop21a_TDB_m100_p100_spice.bsp")
            if not member.isfile() or not 1_000_000<member.size<=35_000_000:
                raise ValueError("Invalid INPOP member")
            with tar.extractfile(member) as source, NamedTemporaryFile(dir=directory,delete=False) as output:
                temp=Path(output.name)
                shutil.copyfileobj(source,output,1024*1024)
        from .international_ephemeris import validate_kernel
        validate_kernel(temp)
        temp.replace(target)
        record(target,archive,member=member.name,archive_sha256=file_digest(path))
        return target
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def lamost_rows(path):
    from astropy.io import fits
    with fits.open(path,memmap=True) as hdus:
        data=hdus[1].data
        required={"OBSID","DESIGNATION","RA","DEC","Z_VI","ZWARNING","SNR_SPEC","MJD"}
        if not required.issubset(data.names or ()):
            raise ValueError("Unexpected LAMOST phase-I FITS schema")
        best={}
        for row in data:
            designation=str(row["DESIGNATION"]).strip()
            name="J"+designation.upper().lstrip("J") if designation else ""
            ra,dec,z,snr=map(float,(row["RA"],row["DEC"],row["Z_VI"],row["SNR_SPEC"]))
            if (not name or int(row["ZWARNING"])!=0 or not all(map(math.isfinite,(ra,dec,z,snr)))
                or not (0<=ra<360 and -90<=dec<=90 and z>0 and snr>0)):
                continue
            item={"name":name,"designation":designation,"ra":ra,"dec":dec,"z":z,"snr":snr,"mjd":int(row["MJD"]),"obsid":int(row["OBSID"])}
            if name not in best or snr>best[name]["snr"]:
                best[name]=item
    return list(best.values())


def sample_lamost(rows, limit=1024):
    buckets={}
    for row in sorted(rows,key=lambda a:(-a["snr"],a["name"])):
        key=(int(row["ra"]//15),int((row["dec"]+90)//15))
        buckets.setdefault(key,[]).append(row)
    result=[]
    depth=0
    while len(result)<limit:
        layer=[v[depth] for _,v in sorted(buckets.items()) if depth<len(v)]
        if not layer:
            break
        result.extend(layer[:limit-len(result)])
        depth+=1
    return sorted(result,key=lambda r:r["name"])


def load_lamost_sample(directory=DIRECTORY):
    cached=Path(directory)/"lamost-sample.json"
    bundled=DATA_DIR/"lamost_sample.json"
    for path in (cached,bundled):
        try:
            if path==cached and not verified(path,ARCHIVES[3].url):
                continue
            payload=json.loads(path.read_text(encoding="utf-8"))
            rows=payload["rows"]
            if not isinstance(rows,list) or len(rows)>2048:
                raise ValueError("Invalid LAMOST sample")
            valid={}
            for row in rows:
                if all(math.isfinite(float(row[k])) for k in ("ra","dec","z","snr")) and 0<=row["ra"]<360 and -90<=row["dec"]<=90 and row["z"]>0 and row["snr"]>0:
                    name="J"+row["name"].upper().lstrip("J")
                    if name not in valid or row["snr"]>valid[name]["snr"]:
                        valid[name]={**row,"name":name}
            return list(valid.values())
        except (OSError,ValueError,TypeError,KeyError):
            continue
    return []


def lamost_entries(directory=DIRECTORY):
    from .scientific_entries import ScientificEntry
    rows=load_lamost_sample(directory)
    return tuple(ScientificEntry("LAMOST J"+r["name"].lstrip("J"),"Quasars",
        "OBSERVED | COSMOLOGICAL",
        "Visually confirmed quasar spectrum from the Chinese LAMOST phase-I survey.",
        (f"Catalogued J2000 sky position: {r['ra']:.6f} / {r['dec']:+.6f} deg",
         f"Spectroscopic redshift z = {r['z']:.6g}",
         f"S/N: {r['snr']:.2f} | MJD {r['mjd']} | OBSID {r['obsid']}",
         "No present-day 3D position in the local model."),
        (LAMOST_REFERENCE,"https://nadc.china-vo.org/data/article/20190107155838"),
        (r["name"],)) for r in rows)


def combined_scientific_entries(directory=DIRECTORY):
    from dataclasses import replace
    from .scientific_entries import SCIENTIFIC_ENTRIES
    existing=list(SCIENTIFIC_ENTRIES)
    additions=[]
    cross_ids={"LAMOST J013741.30+330935.0":"3C 48"}
    for entry in lamost_entries(directory):
        known_name=cross_ids.get(entry.name)
        if known_name:
            index=next(j for j,old in enumerate(existing) if old.name==known_name)
            old=existing[index]
            existing[index]=replace(old,facts=(*old.facts,*entry.facts[1:3]),
                sources=tuple(dict.fromkeys((*old.sources,*entry.sources))),
                aliases=(*old.aliases,entry.name,*entry.aliases))
        else:
            additions.append(entry)
    ryugu=ryugu_entry(directory)
    return (*existing,*additions,*((ryugu,) if ryugu else ()))


def normalize_name(name):
    return " ".join(str(name).casefold().split()).replace(" ","")


def finite_number(value):
    try:
        number=float(value)
        return number if math.isfinite(number) else None
    except (TypeError,ValueError):
        return None


def load_eu_catalog(directory=DIRECTORY):
    path=Path(directory)/"exoplanet-eu.csv"
    if not verified(path,ARCHIVES[4].url):
        return {}
    with path.open(encoding="utf-8-sig",newline="") as f:
        return index_eu_catalog(csv.DictReader(f))


def index_eu_catalog(rows):
    matches={}
    duplicates=set()
    for row in rows:
        if row.get("planet_status","").strip().casefold()!="confirmed":
            continue
        key=normalize_name(row.get("name",""))
        if not key:
            continue
        if key in matches:
            duplicates.add(key)
        matches[key]=row
    return {key:row for key,row in matches.items() if key not in duplicates}


def compare_planet(nasa, european, aliases=()):
    keys={normalize_name(nasa.get("pl_name","")),*(normalize_name(a) for a in aliases)}
    hits=[european[key] for key in keys if key in european]
    if len({r.get("name") for r in hits})!=1:
        return None
    eu=hits[0]
    comparisons=[]
    for label,nkey,ekey,unit,scale in (
        ("Period","pl_orbper","orbital_period","d",1.),
        ("Orbit a","pl_orbsmax","semi_major_axis","AU",1.),
        ("Eccentricity","pl_orbeccen","eccentricity","",1.)):
        a,b=finite_number(nasa.get(nkey)),finite_number(eu.get(ekey))
        if a is None or b is None or a<0 or b<0:
            continue
        aa,bb=finite_number(nasa.get(nkey+"err1")),finite_number(nasa.get(nkey+"err2"))
        ea,eb=finite_number(eu.get(ekey+"_error_max")),finite_number(eu.get(ekey+"_error_min"))
        nasa_error=max(abs(aa),abs(bb)) if None not in (aa,bb) else None
        eu_error=max(abs(ea),abs(eb)) if None not in (ea,eb) else None
        comparisons.append({"field":label,"unit":unit,"nasa":a*scale,"eu":b,"difference":abs(a*scale-b),
            "nasa_error":nasa_error, "eu_error":eu_error, "nasa_error_positive":abs(aa) if aa is not None else None})
    return {"name":eu["name"],"comparisons":comparisons}


def mars_equirectangular(path, width=2048):
    from PIL import Image
    from astropy_healpix import HEALPix
    from astropy import units as u
    from scipy.ndimage import distance_transform_edt
    with Image.open(path) as image:
        if image.size!=(1728,1856):
            raise ValueError("Expected order-3 Allsky tiles of 64x64")
        data=np.asarray(image.convert("RGBA"))
    height=width//2
    lon=(-180+(np.arange(width)+.5)*360/width)[None,:]
    lat=(90-(np.arange(height)+.5)*180/height)[:,None]
    pix=HEALPix(nside=512,order="nested").lonlat_to_healpix(lon*u.deg,lat*u.deg)
    tile,local=divmod(pix,4096)
    ix=np.zeros_like(local)
    iy=np.zeros_like(local)
    for bit in range(6):
        ix|=((local>>(2*bit))&1)<<bit
        iy|=((local>>(2*bit+1))&1)<<bit
    rgba=data[tile//27*64+ix,tile%27*64+iy]
    missing=rgba[:,:,3]==0
    rgb=rgba[:,:,:3].copy()
    count=int(missing.sum())
    if count>width*height*.001:
        raise ValueError("Tianwen-1 map has excessive missing coverage")
    if count:
        indexes=distance_transform_edt(missing,return_distances=False,return_indices=True)
        rgb[missing]=rgb[indexes[0][missing],indexes[1][missing]]
    return Image.fromarray(rgb),count


def install_mars(path):
    from universe.rendering.texture_catalog import TIANWEN_MARS, texture_directory, record_source, valid_texture
    target=texture_directory()/TIANWEN_MARS.filename
    target.parent.mkdir(parents=True,exist_ok=True)
    image,count=mars_equirectangular(path)
    with NamedTemporaryFile(dir=target.parent,suffix=".jpg",delete=False) as f:
        tmp=Path(f.name)
    try:
        image.save(tmp,quality=95,subsampling=0)
        if not valid_texture(tmp):
            raise ValueError("Invalid derived Mars texture")
        tmp.replace(target)
        record_source(TIANWEN_MARS,target)
        metadata=json.loads(metadata_path(target).read_text(encoding="utf-8"))
        metadata.update(input_sha256=file_digest(path),missing_pixels_interpolated=count,
            projection="equirectangular; -180 to +180 east longitude, north-up",resolution="2048 x 1024")
        write_json(metadata_path(target),metadata)
    finally:
        tmp.unlink(missing_ok=True)
    return target


def ryugu_shape_summary(path):
    vertices=[]
    faces=[]
    with Path(path).open(encoding="ascii") as f:
        for line in f:
            parts=line.split()
            if not parts or parts[0].startswith("#"):
                continue
            if parts[0]=="v" and len(parts)==4:
                vertices.append([float(x) for x in parts[1:]])
            elif parts[0]=="f" and len(parts)==4:
                faces.append([int(x) for x in parts[1:]])
            else:
                raise ValueError("Unexpected Ryugu OBJ record")
    xyz=np.asarray(vertices)
    triangles=np.asarray(faces)
    if xyz.shape!=(25350,3) or triangles.shape!=(49152,3) or not np.isfinite(xyz).all() or triangles.min()<1 or triangles.max()>len(xyz):
        raise ValueError("Unexpected Ryugu 49k model geometry")
    extent=np.ptp(xyz,axis=0)
    if np.any((extent<.5)|(extent>1.5)):
        raise ValueError("Unexpected Ryugu shape scale")
    return {"vertices":len(xyz),"triangular_faces":len(triangles),"extent_km":extent.tolist(),
        "max_radius_km":float(np.max(np.linalg.norm(xyz,axis=1))),"sha256":file_digest(path),
        "reference":RYUGU_REFERENCE,"url":RYUGU_URL}


def ryugu_entry(directory=DIRECTORY):
    from .scientific_entries import ScientificEntry
    path=Path(directory)/"ryugu-summary.json"
    try:
        if not verified(path,RYUGU_URL):
            path=DATA_DIR/"ryugu_summary.json"
        summary=json.loads(path.read_text(encoding="utf-8"))
        x,y,z=summary["extent_km"]
        return ScientificEntry("162173 Ryugu","Other observations","OBSERVED | SHAPE MODEL",
            "Near-Earth asteroid measured by the Japanese Hayabusa2 spacecraft; its published shape data have been analyzed.",
            (f"JAXA 49k model: {summary['vertices']:,} vertices / {summary['triangular_faces']:,} faces",
             f"Body-fixed span: {1000*x:.1f} x {1000*y:.1f} x {1000*z:.1f} m",
             "No current ephemeris in simulator; no flight marker or rendered shape yet."),
            (RYUGU_REFERENCE,"https://data.darts.isas.jaxa.jp/pub/hayabusa2/paper/Watanabe_2019/"),("Ryugu",))
    except (OSError,ValueError,TypeError,KeyError):
        return None


def download_international(directory=DIRECTORY):
    failures=0
    for archive in ARCHIVES:
        try:
            path=fetch_archive(archive,directory)
            if archive.filename=="inpop21a.tar.gz":
                extract_inpop(path,directory)
            elif archive.filename=="lamost-quasars.fits":
                rows=lamost_rows(path)
                sample=sample_lamost(rows)
                target=Path(directory)/"lamost-sample.json"
                write_json(target,{"rows":sample,"quality_filtered_unique":len(rows),
                    "input_sha256":file_digest(path),"reference":LAMOST_REFERENCE})
                record(target,archive,sample_size=len(sample),input_sha256=file_digest(path))
                print(f"LAMOST: {len(rows):,} unique quality-filtered rows; {len(sample):,} imported information entries",flush=True)
            elif archive.filename=="ryugu-49k.obj":
                summary=ryugu_shape_summary(path)
                target=Path(directory)/"ryugu-summary.json"
                write_json(target,summary)
                record(target,archive,input_sha256=summary["sha256"])
                print(f"Ryugu: {summary['vertices']:,} vertices, {summary['triangular_faces']:,} triangular faces; information only",flush=True)
            elif archive.filename=="mars-allsky.png":
                print(f"Tianwen-1 Mars texture: {install_mars(path)}",flush=True)
        except Exception as error:
            failures+=1
            print(f"{archive.name}: NOT updated: {error}",flush=True)
    return failures

def report_catalogue_matches(directory=DIRECTORY):
    from .extras import load_archive
    european=load_eu_catalog(directory)
    if not european:
        print("Exoplanet.eu comparison unavailable; using NASA archive only.")
        return
    nasa=load_archive()
    results=[]
    for row in nasa:
        match=compare_planet(row,european)
        if match is not None:
            results.append({"nasa_name":row["pl_name"],**match})
    report={"nasa_rows":len(nasa),"unique_confirmed_eu_names":len(european),
        "matched_planets":len(results),"matched_with_common_fields":sum(bool(r["comparisons"]) for r in results),
        "matching":"Unique normalized planet names only; no coordinate or host-name merges",
        "interpretation":"Catalogues may use the same publications; differences are not independent error bounds",
        "matched":results,"references":["https://exoplanetarchive.ipac.caltech.edu/",EU_REFERENCE]}
    write_json(Path(directory)/"exoplanet_comparison.json",report)
    print(f"Exoplanet.eu: {len(results):,} / {len(nasa):,} NASA entries matched by unique planet name; "
          f"{report['matched_with_common_fields']:,} have comparable fields. NASA values unchanged.",flush=True)
