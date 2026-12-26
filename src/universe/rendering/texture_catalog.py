from dataclasses import dataclass
from hashlib import sha256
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
)


def asset_source(body: str, kind: str = "map") -> TextureSource | None:
    return next((source for source in TEXTURE_SOURCES if source.body == body and source.kind == kind), None)


def texture_directory() -> Path:
    return Path.cwd() / "data" / "textures"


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
        if valid_texture(target, photo=source.kind == "photo"):
            status = "source recorded" if recorded_source(source, target) else "local image; source unverified"
            print(f"{source.body} ({source.kind}): already present ({target}) | {status}")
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
