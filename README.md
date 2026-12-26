# Universe Simulator

Scientific three-dimensional universe simulation in development.

Version: 0.1.0 — real-time solar system, free flight and outer-region navigation.

## Start on Windows

From the repository root, using the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe -m universe
```

Show the solar system positions and velocities once per refresh until Ctrl+C:

```powershell
.\.venv\Scripts\python.exe -m universe --watch
```

The current console output includes the Sun, eight planets, the Moon, Pluto and the
Earth-Moon barycenter at the real current UTC epoch. It shows heliocentric
ICRS-axis positions in AU, distance from Earth and heliocentric speed.
The underlying state vectors are barycentric ICRS position (m) and velocity
(m/s). Astropy's built-in ephemeris is an approximate analytical source, not a
live measurement or a high-precision JPL kernel. Pluto uses a historical
JPL/Standish Keplerian approximation for 1800–2050.

## 3D viewer

```powershell
cmd.exe /d /c ".venv\Scripts\python.exe -m universe --view 2>&1"
```

On Windows PowerShell 5.1, the native program's standard error stream can be
displayed as a `NativeCommandError` even for normal Git progress or Panda3D
startup information. `Known pipe types: wglGraphicsPipe` is informational,
not a graphics failure. Use the command above to keep those messages in
the normal console output. To update the checkout, use:

```powershell
cmd.exe /d /c "git pull 2>&1"
$LASTEXITCODE
```

A Git exit code of zero means the update succeeded. The viewer prints a
ready message after the first scene update.

The viewer opens with a solar-system overview. Distances use linear scaling
in an ICRS-aligned, target-relative coordinate frame. Small bodies are shown
as explicitly marked, enlarged indicators; at close range the spheres have
their measured mean radii. Press M to disable the exaggerated markers.

### Navigation

The viewer begins in orbit/inspection mode and requests foreground focus.
The right-hand navigation panel has clickable target, steering, speed,
autopilot, cruise, stop, and radar commands. The HUD's Last input field
shows the most recently received keyboard or mouse button command.
Click the 3D viewer window before using the keyboard. Held keys are cleared
on an observed focus-loss transition, not on every frame reporting an
unfocused window.

For a short input check, click Earth or press 3, hold an arrow key, then
release it. The view must rotate while held. Click F or a speed preset,
select Pluto, click F9 (1 c), and click G (autopilot). Verify the Moving
speed, accumulated distance, local radar trail and Last input field.
Click Stop or press Space to stop. C, B, speed presets and Page Up/Down
can also initiate free-flight mode directly from the overview.

Select Earth with 3, then press F
to enter free flight at the current camera position. Select a destination
with 0–9 or F1–F6, press B to set a speed in multiples of c (for example
3, 100000, or 0.00001), then G to engage autopilot. The autopilot pursues
the destination's current position and stops at a viewing distance or the
selected region waypoint. It holds that relative position on arrival.
The astronomical epoch continues at UTC in real time regardless of speed.

| Control | Action |
| --- | --- |
| F | Toggle free flight / orbit inspection |
| 0–8 | Sun and planets (direct inspection in orbit mode; destination in flight mode) |
| 9 | Moon |
| F1 | Pluto |
| F2 | Main asteroid belt (2.7 AU waypoint) |
| F3 | Kuiper belt (40 AU waypoint) |
| F4 | Scattered disk (100 AU waypoint) |
| F5 | Hypothesized inner Oort cloud (5,000 AU waypoint) |
| F6 | Hypothesized outer Oort cloud (100,000 AU waypoint) |
| Arrow keys | Steer in flight / rotate camera in orbit mode |
| W/S | Forward/backward in flight / zoom in orbit mode |
| A/D | Lateral movement in flight |
| Q/E | Down/up in flight |
| C | Toggle cruise in the current direction |
| B | Set arbitrary numerical speed in multiples of c (0–1e12) |
| Page Up / Page Down, mouse wheel | Change speed in flight / wheel zoom in orbit |
| F7 | 0.1 c (29,979 km/s) |
| F8 | 0.3 c (89,938 km/s) |
| F9 | 1 c (299,792 km/s) |
| F10 | 3 c |
| F11 | 1,000 c |
| F12 | 100,000 c |
| R | Toggle local flight radar / whole-system map |
| G | Autopilot to selected destination |
| Space | Stop travel, cancel autopilot and target hold |
| Home | Explicitly return to solar-system overview |
| H | Toggle the illustrative small-body populations |
| N | Select nearest simulated small body (within selected region if any); G flies to it |
| M | Toggle enlarged navigation markers |
| L | Toggle marker labels |
| P | Open/close the original source image of the selected body |
| V | Switch Venus between illustrative clouds and measured radar surface |
| Esc | Close reference image / speed entry, or exit |

The selected speed and the actual commanded travel speed are displayed
in multiples of c and conventional km/s or m/s, together with the travelled
distance and estimated approach progress. The default flight speed is 1 c.
For continued motion press C (cruise), hold W (manual flight), or press G
(autopilot). Low speeds remain available for manoeuvring near a body.

The lower-right panel defaults to a local flight radar whose range is
adapted to the selected speed, approximately 25–50 seconds of travel. It
keeps a fixed local origin between recalibrations, records the actual flight
trail and indicates the target bearing. Press R to switch to the previous
linear, top-down ecliptic system map. Cyan is the spacecraft and its trail;
amber is the destination or approximate direction to an off-scale target.
The old schematic orbital and region boundary lines are no longer drawn.
Local radar range circles and the spacecraft's course and target bearing
remain. Saturn's physical rings remain visible.

### Illustrative minor-body populations

Four distinct, deterministic synthetic populations supplement the measured
planetary model. They are illustrative samples, not a catalog of observed
asteroids or comets, nor measured population counts or densities.

| Region | Samples | Distribution |
| --- | ---: | --- |
| Main asteroid belt | 3,000 | Rocky bodies on low-to-moderate inclination orbits, 2.2–3.2 AU |
| Kuiper belt | 5,200 | Thick disk of icy bodies, 30–50 AU |
| Scattered disk | 1,200 | Eccentric and inclined trans-Neptunian orbits, 30–1,000 AU |
| Oort cloud | 5,000 | Hypothesized, roughly isotropic icy population, 5,000–100,000 AU |

Each model object has a repeatable orbital phase, inclination,
eccentricity, nominal size and spin period. Positions update from the
absolute astronomical epoch using independent Kepler orbits, not the
ship's speed. There are no mutual gravitational interactions, measured
orbital elements, exact resonances or physical comet outgassing in this
illustrative model. Distant point markers are intentionally enlarged and
subsampled at some viewing distances. Press M to hide those markers
and retain only bodies large enough to resolve at their actual angular
size; the scene may then look almost empty. H hides or restores the
entire simulated small-body population. The Oort population's distant
point indicators appear only when approaching or zooming toward the cloud.

To inspect a modeled object, select a region (F2–F6), select a travel
speed and press G to reach the original region waypoint. Then press N
(or click Nearest small body) and G again. The new destination is
explicitly marked simulated. At close range the renderer draws an
irregular shaded rock or ice nucleus at its modeled radius. Cold
outer-system bodies do not have artificial luminous comet tails.
The shader uses illustrative virtual-camera exposure so the shape
remains visible even far from the Sun.

Region waypoints remain navigational coordinates. Pluto retains its
independent astronomical model. Saturn's actual rings and all planetary
maps remain unchanged. Outside the planetary system there is not yet a
stellar background catalogue; real minor-body and comet catalog entries
are a future extension.

Scientific context:
- https://science.nasa.gov/solar-system/asteroids/facts/
- https://science.nasa.gov/solar-system/kuiper-belt/facts/
- https://science.nasa.gov/solar-system/oort-cloud/facts/
- https://science.nasa.gov/learn/basics-of-space-flight/chapter1-3/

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
| Pluto | New Horizons 2015 color mosaic (uneven coverage) | Global mosaic |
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
- Real-time free flight in barycentric metres, independent of astronomical time;
  direct-destination autopilot, speed presets/custom input, and target hold.
- Pluto's fitted elliptical orbit and outer solar-system navigation waypoints.
- Deterministic illustrative small-body populations with real-time Keplerian motion and close-range geometry.
- Explicit source and data-quality metadata.
- JPL/NASA mean radii and masses, secular IAU spin model, target-relative 3D drawing,
  solar illumination, illustrative rings/atmospheric rim, and observational map/photo import.

High-precision ephemerides/orientations, collision avoidance, spacecraft
gravity/acceleration, registered minor-body and comet catalogues, terrain, physical atmospheric scattering, complete observed planet maps,
stellar catalogues and extragalactic coordinates are not implemented yet.

See [architecture](docs/architecture-001.md) for design rules and references.

See [3D viewer and texture credits](docs/architecture-002-viewer.md).

See [navigation and outer solar system](docs/architecture-003-navigation.md).
