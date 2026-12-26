# Universe Simulator

Scientific three-dimensional universe simulation in development.

Version: 0.1.0 — time and ephemeris foundation.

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

The 3D renderer, user-controlled flight, historical and high-precision
ephemerides, planetary physical parameters/textures, stellar catalogues and
extragalactic coordinates are not implemented yet.

See [architecture](docs/architecture-001.md) for design rules and references.
