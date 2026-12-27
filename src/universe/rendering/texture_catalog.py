from dataclasses import dataclass
from hashlib import sha256
from functools import lru_cache
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

from universe.core.celestial_object import DataQuality, Provenance

MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class TextureSource:
    body: str
    filename: str
    url: str
    provenance: Provenance
    credit: str
    kind: str = "map"
    longitude_offset: float = 0.0
    bundled_only: bool = False


TEXTURE_SOURCES = (
    TextureSource(
        "earth", "earth.png",
        "https://assets.science.nasa.gov/content/dam/science/cds/svs/a000000/a002900/a002915/bluemarble-2048.png",
        Provenance("NASA Blue Marble (satellite observation composite)", DataQuality.MEASURED,
                   "https://science.nasa.gov/svs/blue-marble-a-seamless-image-mosaic-of-the-earth-wms/"),
        "NASA/Goddard Space Flight Center Scientific Visualization Studio; Reto Stockli/NASA Earth Observatory",
    ),
    TextureSource(
        "moon", "moon.jpg",
        "https://assets.science.nasa.gov/content/dam/science/cds/svs/a000000/a004700/a004720/lroc_color_2k.jpg",
        Provenance("NASA LRO CGI Moon Kit (observational mosaic)", DataQuality.MEASURED,
                   "https://science.nasa.gov/svs/cgi-moon-kit/"),
        "NASA/Goddard Space Flight Center Scientific Visualization Studio; Ernie Wright; LROC camera team",
    ),
    TextureSource(
        "mercury", "mercury-messenger.jpg",
        "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia17/pia17386/PIA17386.jpg",
        Provenance("MESSENGER 2013 (enhanced-color mosaic)", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/enhanced-color-mercury-map/"),
        "NASA/Johns Hopkins University Applied Physics Laboratory/Carnegie Institution of Washington",
        longitude_offset=0.5,
    ),
    TextureSource(
        "mars", "mars-viking.jpg",
        "https://space.jpl.nasa.gov/tmaps/pix/mar0kuu2.jpg",
        Provenance("Viking / USGS (processed image mosaic)", DataQuality.MEASURED,
                   "https://space.jpl.nasa.gov/tmaps/mars.html"),
        "Caltech/JPL/USGS",
    ),
    TextureSource(
        "jupiter", "jupiter-hubble-2015.jpg",
        "https://assets.science.nasa.gov/content/dam/science/cds/svs/a010000/a012000/a012021/Hubble_Jupiter_color_global_map_2015a_print.jpg",
        Provenance("Hubble OPAL 2015 (historical cloud map)", DataQuality.MEASURED,
                   "https://science.nasa.gov/svs/hubble-maps-jupiter-in-4k-ultra-hd/"),
        "NASA/ESA/Hubble OPAL team; NASA Goddard Space Flight Center Scientific Visualization Studio",
    ),
    TextureSource(
        "venus", "venus-radar.jpg",
        "https://space.jpl.nasa.gov/tmaps/pix/ven0ajj2.jpg",
        Provenance("Magellan / Venera / Pioneer (radar surface)", DataQuality.MEASURED,
                   "https://space.jpl.nasa.gov/tmaps/venus.html"),
        "JPL/Caltech (McAuley)",
        kind="radar",
    ),
    TextureSource(
        "venus", "venus-mariner-photo.png",
        "https://science.nasa.gov/wp-content/uploads/2023/05/venus-single.png",
        Provenance("Mariner 10 (historical cloud photograph)", DataQuality.MEASURED,
                   "https://science.nasa.gov/image-detail/venus-single/"),
        "NASA/JPL-Caltech",
        kind="photo",
    ),
    TextureSource(
        "saturn", "saturn-cassini-2011.jpg",
        "https://atmos.nmsu.edu/PDS/data/PDS4/co_iss_global-maps/browse/Browse_Cassini_ISS_RGB_Saturn_global_color_map_original.png",
        Provenance("Cassini ISS 2011 / reconstructed missing latitude bands", DataQuality.INFERRED,
                   "https://doi.org/10.17189/rkkb-6y30"),
        "NASA/JPL/Space Science Institute; Li, West, Jiang, Knowles (2023), Cassini ISS Saturn global maps; cropped browse map, missing rows interpolated",
        longitude_offset=0.5, bundled_only=True,
    ),
    TextureSource(
        "saturn", "saturn-hubble-photo.jpg",
        "https://cdn.esahubble.org/archives/images/large/heic2312a.jpg",
        Provenance("Hubble OPAL, 22 Oct 2023 (reference photo)", DataQuality.MEASURED,
                   "https://esahubble.org/images/heic2312a/"),
        "NASA, ESA, STScI, A. Simon (NASA-GSFC)",
        kind="photo",
    ),
    TextureSource(
        "uranus", "uranus-hubble-photo.jpg",
        "https://cdn.esahubble.org/archives/images/large/heic2113d.jpg",
        Provenance("Hubble OPAL, 25 Oct 2021 (reference photo)", DataQuality.MEASURED,
                   "https://esahubble.org/images/heic2113d/"),
        "NASA, ESA, A. Simon (GSFC), M.H. Wong (UC Berkeley) and the OPAL team",
        kind="photo",
    ),
    TextureSource(
        "neptune", "neptune-hubble-photo.jpg",
        "https://cdn.esahubble.org/archives/images/large/heic2113e.jpg",
        Provenance("Hubble OPAL, 7 Sep 2021 (reference photo)", DataQuality.MEASURED,
                   "https://esahubble.org/images/heic2113e/"),
        "NASA, ESA, A. Simon (GSFC), M.H. Wong (UC Berkeley) and the OPAL team",
        kind="photo",
    ),
    TextureSource(
        "pluto", "pluto-new-horizons.jpg",
        "https://images-assets.nasa.gov/image/PIA11707/PIA11707~large.jpg",
        Provenance("New Horizons 2015 (color mosaic, uneven coverage)", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/pluto-color-map/"),
        "NASA/Johns Hopkins University Applied Physics Laboratory/Southwest Research Institute",
    ),
    TextureSource(
        "io", "io-galileo-photo.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia02/pia02308/PIA02308.jpg?fit=clip&h=1536&w=1536",
        Provenance("Galileo true-color mosaic", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/global-image-of-io-true-color"),
        "NASA/JPL/University of Arizona", kind="photo",
    ),
    TextureSource(
        "europa", "europa-galileo-photo.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia01/pia01295/PIA01295.jpg?fit=clip&h=260&w=520",
        Provenance("Galileo natural and enhanced color comparison", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/pj-europa-global-views-in-natural-and-enhanced-colors"),
        "NASA/JPL/University of Arizona", kind="photo",
    ),
    TextureSource(
        "ganymede", "ganymede-galileo-photo.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia00/pia00716/PIA00716.jpg?fit=clip&h=800&w=800",
        Provenance("Galileo natural color image", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/ganymede-color-global"),
        "NASA/JPL", kind="photo",
    ),
    TextureSource(
        "callisto", "callisto-galileo-photo.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia03/pia03456/PIA03456.jpg?fit=clip&h=753&w=740",
        Provenance("Galileo global color image", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/global-callisto-in-color"),
        "NASA/JPL/DLR", kind="photo",
    ),
    TextureSource(
        "titan", "titan-cassini-photo.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia06/pia06230/PIA06230.jpg?fit=clip&h=766&w=758",
        Provenance("Cassini natural color composite", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/cassinis-view-of-titan-natural-color-composite"),
        "NASA/JPL/Space Science Institute", kind="photo",
    ),
    TextureSource(
        "enceladus", "enceladus-cassini-photo.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia18/pia18435/PIA18435.jpg?fit=clip&h=640&w=1280",
        Provenance("Cassini global color mosaic set", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/color-maps-of-enceladus-2014"),
        "NASA/JPL-Caltech/Space Science Institute/Lunar and Planetary Institute", kind="photo",
    ),
    TextureSource(
        "triton", "triton-voyager-map.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia18/pia18668/PIA18668.jpg?fit=clip&h=640&w=1280",
        Provenance("Voyager 2 reconstructed global color map", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/map-of-triton"),
        "NASA/JPL-Caltech/Lunar & Planetary Institute", kind="map",
    ),
    TextureSource(
        "charon", "charon-new-horizons-photo.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia19/pia19968/PIA19968.jpg?fit=clip&h=1536&w=1536",
        Provenance("New Horizons enhanced color image", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/charon-in-enhanced-color"),
        "NASA/Johns Hopkins University Applied Physics Laboratory/Southwest Research Institute", kind="photo",
    ),
    TextureSource(
        "halley", "halley-giotto.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia17/pia17485/PIA17485.jpg?fit=clip&h=1024&w=1024",
        Provenance("Giotto 1986 (enhanced nucleus photograph)", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/comet-halley/"),
        "NASA/ESA/Giotto Project", kind="photo",
    ),
    TextureSource(
        "67p", "67p-navcam.jpg",
        "https://media.esa.int/legacy/web/images/esa_multimedia/images/2014/12/comet_on_1_december_2014_navcam/15100570-1-eng-GB/Comet_on_1_December_2014_NavCam.jpg?dl=",
        Provenance("Rosetta NAVCAM 2014 (unaltered reference mosaic)", DataQuality.MEASURED,
                   "https://www.esa.int/media/comet-on-1-december-2014-navcam"),
        "European Space Agency - ESA/Rosetta/NAVCAM | CC BY-SA 3.0 IGO | https://creativecommons.org/licenses/by-sa/3.0/igo/", kind="photo",
    ),
    TextureSource(
        "hartley2", "hartley2-epoxi.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia13/pia13570/PIA13570.jpg?fit=clip&h=1024&w=1024",
        Provenance("EPOXI 2010 (nucleus and jets)", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/introducing-comet-hartley-2/"),
        "NASA/JPL-Caltech/UMD", kind="photo",
    ),
    TextureSource(
        "tempel1", "tempel1-deep-impact.jpg",
        "https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia02/pia02127/PIA02127.jpg?fit=clip&h=1024&w=1024",
        Provenance("Deep Impact 2005 (nucleus photograph)", DataQuality.MEASURED,
                   "https://science.nasa.gov/photojournal/hit-me-with-your-best-shot/"),
        "NASA/JPL-Caltech/UMD", kind="photo",
    ),
)


from universe.astronomy.international import MARS_URL, MARS_REFERENCE, MARS_CREDIT

TIANWEN_MARS = TextureSource(
    "mars", "mars-tianwen1.jpg", MARS_URL,
    Provenance("Tianwen-1 MoRIC (historical map, reprojected HiPS)", DataQuality.INFERRED, MARS_REFERENCE),
    MARS_CREDIT,
)


@lru_cache(maxsize=8)
def _valid_tianwen(path, image_stamp, metadata_stamp):
    return valid_texture(path) and recorded_source(TIANWEN_MARS, path)


def asset_source(body: str, kind: str = "map") -> TextureSource | None:
    if body == "mars" and kind == "map":
        path = texture_directory() / TIANWEN_MARS.filename
        try:
            if _valid_tianwen(path, path.stat().st_mtime_ns, path.with_suffix(path.suffix+".json").stat().st_mtime_ns):
                return TIANWEN_MARS
        except OSError:
            pass
    return next((source for source in TEXTURE_SOURCES if source.body == body and source.kind == kind), None)


def texture_directory() -> Path:
    return Path.cwd() / "data" / "textures"


def asset_path(source: TextureSource) -> Path:
    local = texture_directory() / source.filename
    if valid_texture(local, photo=source.kind == "photo"):
        return local
    bundled = Path(__file__).with_name("data") / source.filename
    if valid_texture(bundled, photo=source.kind == "photo"):
        return bundled
    return local


def valid_texture(path: Path, *, photo: bool = False) -> bool:
    from panda3d.core import Filename, PNMImage

    if not path.is_file() or path.stat().st_size > MAX_DOWNLOAD_BYTES:
        return False
    image = PNMImage()
    return (
        image.read(Filename.fromOsSpecific(str(path)))
        and image.getXSize() >= 256
        and image.getYSize() >= 128
        and (photo or image.getXSize() == image.getYSize() * 2)
    )


def recorded_source(source: TextureSource, path: Path) -> bool:
    try:
        metadata = json.loads(path.with_suffix(path.suffix + ".json").read_text(encoding="utf-8"))
        return metadata["url"] == source.url and metadata["sha256"] == sha256(path.read_bytes()).hexdigest()
    except (OSError, ValueError, KeyError, TypeError):
        return False


def record_source(source: TextureSource, path: Path) -> None:
    metadata = {
        "url": source.url,
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "credit": source.credit,
        "kind": source.kind,
        "reference": source.provenance.reference,
    }
    path.with_suffix(path.suffix + ".json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def download_textures() -> int:
    target_dir = texture_directory()
    target_dir.mkdir(parents=True, exist_ok=True)
    failed = 0

    for source in TEXTURE_SOURCES:
        target = target_dir / source.filename
        bundled = asset_path(source)
        if bundled != target and recorded_source(source, bundled):
            print(f"{source.body} ({source.kind}): bundled asset ({bundled}) | {source.credit}")
            continue
        if valid_texture(target, photo=source.kind == "photo"):
            status = "source recorded" if recorded_source(source, target) else "local image; source unverified"
            print(f"{source.body} ({source.kind}): already present ({target}) | {status}")
            continue

        if source.bundled_only:
            failed += 1
            print(f"{source.body}: bundled derived map unavailable; reinstall the package")
            continue

        tmp = None
        try:
            request = Request(source.url, headers={"User-Agent": "Universe-Simulator/0.1"})
            with urlopen(request, timeout=30) as response:
                with NamedTemporaryFile(
                    dir=target_dir, suffix=target.suffix, delete=False
                ) as output:
                    tmp = Path(output.name)
                    size = 0
                    while chunk := response.read(64 * 1024):
                        size += len(chunk)
                        if size > MAX_DOWNLOAD_BYTES:
                            raise ValueError("Texture exceeds size limit")
                        output.write(chunk)

            if not valid_texture(tmp, photo=source.kind == "photo"):
                raise ValueError("Downloaded file is not a valid image for this asset type")
            tmp.replace(target)
            record_source(source, target)
            print(f"{source.body} ({source.kind}): {target} | {source.credit}")
        except (OSError, ValueError) as error:
            failed += 1
            print(f"{source.body} ({source.kind}): download failed: {error}")
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    return failed


if __name__ == "__main__":
    raise SystemExit(1 if download_textures() else 0)

