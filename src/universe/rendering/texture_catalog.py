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
)


def texture_directory() -> Path:
    return Path.cwd() / "data" / "textures"


def valid_texture(path: Path) -> bool:
    from panda3d.core import Filename, PNMImage

    if not path.is_file() or path.stat().st_size > MAX_DOWNLOAD_BYTES:
        return False
    image = PNMImage()
    return (
        image.read(Filename.fromOsSpecific(str(path)))
        and image.getXSize() >= 256
        and image.getXSize() == image.getYSize() * 2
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
        "reference": source.provenance.reference,
    }
    path.with_suffix(path.suffix + ".json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def download_textures() -> int:
    target_dir = texture_directory()
    target_dir.mkdir(parents=True, exist_ok=True)
    failed = 0

    for source in TEXTURE_SOURCES:
        target = target_dir / source.filename
        if valid_texture(target):
            status = "NASA source recorded" if recorded_source(source, target) else "local image; source unverified"
            print(f"{source.body}: already present ({target}) | {status}")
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

            if not valid_texture(tmp):
                raise ValueError("Downloaded file is not a valid 2:1 image")
            tmp.replace(target)
            record_source(source, target)
            print(f"{source.body}: {target} | {source.credit}")
        except (OSError, ValueError) as error:
            failed += 1
            print(f"{source.body}: download failed: {error}")
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    return failed


if __name__ == "__main__":
    raise SystemExit(1 if download_textures() else 0)
