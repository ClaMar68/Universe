# Universe Simulator

Scientific three-dimensional universe simulation in development.

Version: 0.1.0 — time, ephemeris and first interactive 3D view.

## Start on Windows

From the repository root, using the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe -m universe
```

Show the solar system positions and velocities once per refresh until Ctrl+C:

```powershell
.\.venv\Scripts\python.exe -m universe --watch
```

The current console output includes the Sun, eight planets, the Moon and the
Earth-Moon barycenter at the real current UTC epoch. It shows heliocentric
ICRS-axis positions in AU, distance from Earth and heliocentric speed.
The underlying state vectors are barycentric ICRS position (m) and velocity
(m/s). Astropy's built-in ephemeris is an approximate analytical source, not a
live measurement or a high-precision JPL kernel.

## 3D viewer

```powershell
.\.venv\Scripts\python.exe -m universe --view
```

The viewer opens with a solar-system overview. Distances use linear scaling
in an ICRS-aligned, target-relative coordinate frame. Small bodies are shown
as explicitly marked, enlarged indicators; at close range the spheres have
their measured mean radii. Press M to disable the exaggerated markers.

| Control | Action |
| --- | --- |
| 0 | Focus Sun |
| 1–8 | Focus Mercury through Neptune |
| 9 | Focus Moon |
| Arrow keys | Orbit camera |
| Mouse wheel or W/S | Zoom |
| Home | Return to overview |
| M | Toggle enlarged markers |
| L | Toggle marker labels |
| P | Open/close the original source image of the focused body |
| V | Switch Venus between illustrative clouds and measured radar surface |
| Esc | Exit |

To download the observational maps and reference photographs from NASA, JPL
and ESA/Hubble, run this from the project directory before starting the viewer:

```powershell
.\.venv\Scripts\python.exe -m universe --download-textures
```

| Body | 3D surface | Original source image (P) |
| --- | --- | --- |
| Mercury | MESSENGER enhanced-color map | Global mosaic |
| Venus | Illustrative clouds; V switches to Magellan/Venera/Pioneer radar map | Mariner 10 cloud photo |
| Earth | NASA Blue Marble | Global mosaic |
| Mars | Viking/USGS map | Global mosaic |
| Jupiter | Hubble OPAL 2015 cloud map | Global mosaic |
| Saturn | Illustrative clouds/rings | Hubble OPAL 2023 photo |
| Uranus | Illustrative clouds | Hubble OPAL 2021 photo |
| Neptune | Illustrative clouds | Hubble OPAL 2021 photo |
| Moon | NASA LRO color map | Global mosaic |
| Sun | Illustrative | Not yet available |

The files are cached in the git-ignored `data/textures/` directory and their
source URL, SHA-256 digest and credit are recorded. Existing downloads are
preserved. The renderer never downloads automatically. Missing maps use
explicitly labelled procedural textures. A single telescope photograph is
not a global map and is shown separately rather than stretched over a sphere.
Maps are processed historical observations, not live planetary weather,
and geographic alignment is approximate.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Current scope

- Real UTC simulation epoch and separate monotonic elapsed time.
- Validated astronomical objects, SI state vectors and relationships.
- Solar system snapshot evaluated on demand, including after a restart.
- Navigation speed and travel-time primitives independent of astronomical time.
- Explicit source and data-quality metadata.
- JPL/NASA mean radii and masses, secular IAU spin model, target-relative 3D drawing,
  solar illumination, illustrative rings/atmospheric rim, and observational map/photo import.

Unrestricted user-controlled flight, high-precision ephemerides/orientations,
terrain, physical atmospheric scattering, complete observed planet maps,
stellar catalogues and extragalactic coordinates are not implemented yet.

See [architecture](docs/architecture-001.md) for design rules and references.

See [3D viewer and texture credits](docs/architecture-002-viewer.md).
