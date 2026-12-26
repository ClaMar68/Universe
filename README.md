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
| Esc | Exit |

To load NASA's observational Earth and Moon maps, optionally run this from
the project directory before starting the viewer:

```powershell
.\.venv\Scripts\python.exe -m universe --download-textures
```

The command downloads only the two maps from their known NASA URLs into
the git-ignored `data/textures/` directory and records their source and
SHA-256 digest. The renderer never downloads automatically. If a map is
missing, an explicitly labelled procedural surface is shown. Other bodies
currently use procedural surfaces. The NASA mosaics are static historical
images, not images of today's weather or cloud patterns.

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
  solar illumination, illustrative rings/atmospheric rim, and Earth/Moon map import.

Unrestricted user-controlled flight, high-precision ephemerides/orientations,
terrain, physical atmospheric scattering, complete observed planet maps,
stellar catalogues and extragalactic coordinates are not implemented yet.

See [architecture](docs/architecture-001.md) for design rules and references.

See [3D viewer and texture credits](docs/architecture-002-viewer.md).
