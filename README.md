# Universe Simulator

Scientific three-dimensional universe simulation in development.

Version: 0.1.0 — real-time solar system, free flight, minor bodies and Milky Way navigation.

## Start on Windows

From the repository root, using the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe -m universe
```

Show the solar system positions and velocities once per refresh until Ctrl+C:

```powershell
.\.venv\Scripts\python.exe -m universe --watch
```

The current console output includes the Sun, eight planets, Pluto, 46 moons
(including Earth’s Moon) and the Earth-Moon barycenter at the real current UTC epoch. It shows heliocentric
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

The viewer opens in solar-system overview mode. Distances use linear scaling
in an ICRS-aligned, target-relative coordinate frame. The optical 3D view
uses actual angular size: a planet or moon is drawn as a resolved disk
only when its projected diameter reaches about one screen pixel. Angular
size then grows continuously without a minimum size or exaggerated marker.
Saturn's rings scale with Saturn and may resolve before its disk. The field
of view and window resolution determine the threshold. Unresolved luminous
or reflecting objects can appear as points of light when sufficiently bright.
The default is the natural window: estimated dark-adapted naked-eye limit
6.5 with direction-dependent glare and gradual dark adaptation, black space,
no labels and no sensor diamonds or aiming crosshair. Radar remains separate.
Z cycles naked eye, wide-field instrument (9.0) and deep camera (14.5).
L and X explicitly enable labels and navigation overlay. These exposure and
human-eye models are approximations, not calibrated vision measurements.
The catalog and galaxy population remain incomplete.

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
For physical destinations the autopilot smoothly reduces speed on the final
approach, so the body remains visible while it grows rather than jumping
directly into the foreground. The selected speed is the upper limit; manual
flight and cruise still move at the selected speed. The astronomical epoch
continues at UTC in real time regardless of speed.

| Control | Action |
| --- | --- |
| F | Toggle free flight / orbit inspection |
| 0–8 | Sun and planets (direct inspection in orbit mode; destination in flight mode) |
| 9 | Earth’s Moon |
| O | Select a moon in the moon navigation panel |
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
| F7 | Impulse 10% c (29,979 km/s) |
| F8 | Impulse 30% c (89,938 km/s) |
| F9 | Warp 1 (1 c) |
| F10 | Warp 2 (8 c) |
| F11 | Warp 10 (1,000 c) |
| F12 | Warp 30 (27,000 c) |
| R | Toggle local flight radar / whole-system map |
| Shift+R | Cycle radar radius: auto by speed, 100 ly, 1 ly, 1 AU, 1 million km, 10,000 km |
| G | Autopilot to selected destination |
| Space | Stop travel, cancel autopilot and target hold |
| Home | Explicitly return to solar-system overview |
| H | Toggle the simulated and named small-body populations |
| N | Select nearest small body (within selected region if any); G flies to it |
| Shift+G | Navigate to the sunlit side of the selected small body (or select nearest first), then face it |
| Tab | Select Halley, 67P, Hartley 2, Tempel 1 or the Orion Nebula |
| M | Toggle minor-body radar/map and sensor contacts; optical sizes are unchanged |
| X | Toggle local sensor overlay and crosshair (off by default) |
| Z | Cycle naked-eye window, wide-field instrument (9.0), deep camera (14.5) |
| L | Toggle labels of optically visible bodies (off by default) |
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
keeps the spacecraft at its center, projects the actual past flight trail
and indicates the target bearing and true distance. Press R to switch to the previous
linear, top-down ecliptic system map. Cyan is the spacecraft and its trail;
amber is the destination or approximate direction to an off-scale target.
The old schematic orbital and region boundary lines are no longer drawn.
Local radar range circles and the spacecraft's course and target bearing
remain. Saturn's physical rings remain visible.

### Planetary satellites

The moon selector (O) lists 46 moons, including Earth’s Moon. The 45
additions are Mars (2), Jupiter (9), Saturn (16), Uranus (5), Neptune (8)
and Pluto (5). They are the objects with physical radii and matching orbital
elements in the selected JPL tables, not all discovered moons. Select a moon
in flight and press G for the moving target, or select it in orbit mode for
direct inspection. Each moon's radius is its published mean radius;
small bodies use illustrative irregular geometry. Masses are derived from
published GM where available and unknown where no usable value is given.

Positions use fixed elliptical Keplerian approximations advancing at the
published periods from the reference TDB epoch in the specified Laplace,
equatorial or ecliptic frame. They track the host planet’s position.
Exact current orbital phases, resonances, precession, mutual interactions,
and spin/orientation are not reproduced. Moon surfaces and rotation are
illustrative unless a cached observational map is available. The moons
move with the same real-time UTC clock as the rest of the system.

Sources:
- https://ssd.jpl.nasa.gov/sats/phys_par/
- https://ssd.jpl.nasa.gov/sats/elem/sep.html
- https://ssd.jpl.nasa.gov/sats/orbits.html

### Illustrative minor-body populations

Five distinct, deterministic synthetic populations supplement the measured
planetary model. They are illustrative samples, not a catalog of observed
asteroids or comets, nor measured population counts or densities.

| Region | Samples | Distribution |
| --- | ---: | --- |
| Main asteroid belt | 3,000 | Rocky bodies on low-to-moderate inclination orbits, 2.2–3.2 AU |
| Kuiper belt | 5,200 | Thick disk of icy bodies, 30–50 AU |
| Scattered disk | 1,200 | Eccentric and inclined trans-Neptunian orbits, 30–1,000 AU |
| Oort cloud | 5,000 | Hypothesized, roughly isotropic icy population, 5,000–100,000 AU |
| Eccentric comet nuclei | 600 | Simulated eccentric orbits returning from the outer system toward the Sun |

Each model object has a repeatable orbital phase, inclination,
eccentricity, nominal size and spin period. Positions update from the
absolute astronomical epoch using independent Kepler orbits, not the
ship's speed. There are no mutual gravitational interactions, measured
orbital elements, exact resonances or physical comet outgassing in this
illustrative model. Optical sizes are never exaggerated: up to 32
resolved irregular nuclei or resolved comet tails are drawn. A distant
unresolved nucleus appears optically only when its estimated reflected
sunlight exceeds the current exposure threshold. Albedos and Lambertian
phase brightness are approximations, not measured photometry. Radar can
still show the locations of the simulated objects; X projects hidden local
contacts in the view as hollow diamonds, never as enlarged rocks. H hides
or restores the entire population, and M toggles its radar/sensor contacts.

To inspect a modeled object, select a region (F2–F6), select a travel
speed and press G to reach the original region waypoint. Then press N
(or click Nearest small body) and G again. The new destination is
marked simulated unless it is a named observed comet. At close range the renderer draws an
irregular shaded rock or ice nucleus. The eccentric comet renderer adds approximate activity, coma, curved dust tail
and narrower ion tail near the Sun; cold outer-system nuclei do not have a
luminous tail. The optical window uses distance-dependent solar irradiance
and no arbitrary ambient illumination. Generic bodies have stable visual
variants. The 15,000 generated samples are supplemented by four individually
named comets, based on actual JPL ephemerides.

### Natural window test destinations

Select **Tab**, then choose the desired comet or the Orion Nebula.
Set a speed with B or a preset and press G. Use P for the bundled historical
spacecraft photograph of a selected comet. Its 3D nucleus is an individually
shaped approximation, not an observed global texture or a measured shape mesh.
1P/Halley, 67P/Churyumov-Gerasimenko, 103P/Hartley 2 and 9P/Tempel 1 use
bundled heliocentric ICRF Horizons state vectors for 2026-01-01 to 2028-01-01,
cubic Hermite interpolation and TDB simulation time. Outside that coverage the
program explicitly reports a two-body approximation from JPL SBDB elements.
To refresh both datasets, run:

```powershell
.\.venv\Scripts\python.exe -m universe --download-comets
```

The Orion Nebula is a contrast-mapped gray, spatial ray-marched gas and dust volume
at approximately 1,300 light-years. Background stars are attenuated through
its approximate dust column, and the volume is visible from different
viewpoints including inside it. The location is observed, but the
three-dimensional density is illustrative, not a reconstruction of M42.
See [Natural window model and sources](docs/architecture-005-natural-window.md).
The Milky Way extension provides the surrounding stellar field separately.

Scientific context:
- https://science.nasa.gov/solar-system/comets/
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
| Saturn | Cassini ISS 2011 color map with reconstructed gaps; modeled ring profile | Hubble OPAL 2023 photo |
| Uranus | Illustrative clouds | Hubble OPAL 2021 photo |
| Neptune | Illustrative clouds | Hubble OPAL 2021 photo |
| Earth’s Moon | NASA LRO color map | Global mosaic |
| Triton | Voyager 2 reconstructed global color map (if compatible and cached) | Original map |
| Io, Europa, Ganymede, Callisto, Titan, Enceladus, Charon | Illustrative | NASA spacecraft reference image |
| Other new moons | Illustrative | Not yet available |
| Pluto | New Horizons 2015 color mosaic (uneven coverage) | Global mosaic |
| Sun | Illustrative | Not yet available |

The files are cached in the git-ignored `data/textures/` directory and their
source URL, SHA-256 digest and credit are recorded. Existing downloads are
preserved. The renderer never downloads automatically. Missing maps use
explicitly labelled procedural textures. A single telescope photograph is
not a global map and is shown separately rather than stretched over a sphere.
Maps are processed historical observations, not live planetary weather,
and geographic alignment is approximate.

## Milky Way / stellar navigation

The viewer now extends continuously into interstellar space. The Milky Way
is modelled as a barred spiral disk with a central bulge, extended disk
and sparse halo. A 100,000 light-year illustrative disk diameter and
26,000 light-year solar galactocentric distance establish its scale.
The separate 45,000-star procedural sample (including 3,000 illustrative Orion cluster members) is not a measured density
or an actual observed star catalogue. It rotates at an approximate
differential galactic rotation rate against the real-time epoch.

Eight named seed stars use published astrometry: Proxima Centauri,
Alpha Centauri A, Barnard's Star, Wolf 359, Sirius, Epsilon Eridani,
Altair and Vega. Their direction, parallax, proper motions and radial
velocity define position and linear relative velocity in ICRS. The
stellar photospheres, colors, radii and temperature of seed objects are
illustrative estimates, not resolved photographs. Optical V9 adds selected modeled binary relative orbits and the confirmed
NASA exoplanet catalogue (see External objects below).

| Control | Action |
| --- | --- |
| Y | Toggle 3D Milky Way overview, without relocating the ship |
| J | Open stellar catalogue selection by name or Gaia source ID |
| V | External objects: category filter, search and select real catalogue targets |
| K | Select nearest real catalogue star |
| I | Select nearest simulated galactic sample star |
| U | Select approximate galactic center waypoint |
| T | Toggle the illustrative galactic star population |
| G | Fly to selected stellar/galactic target |
| R | Toggle local radar or broad map (galactic plane at interstellar distances) |
| B | Set custom speed, up to 1e12 c |
| Extended speed buttons in B dialog | Select 1e8, 1e10 or 1e12 c |

The galactic overview uses arrow keys to rotate and the wheel or W/S to
zoom; cruise/autopilot continues independently of that view. Select a
named star with J, pick a speed and press G. The same autopilot brings
the ship to a modeled photosphere standoff distance. In normal flight the
observer-relative star field updates with position; nearby optically visible
catalogue star labels show actual distances (L to toggle). Model stars have
illustrative distance-dependent brightness, not true measured photometry. The galactic center
and far-side disk are navigation waypoints only, not a reconstruction of
Sagittarius A* or a physical black-hole simulation.

### Bundled all-sky bright-star catalogue

The original 36 HATS partitions sampled small, separated areas rather
than an all-sky survey. HYG v4.1 (David Nash / Astronexus) now supplies a
bundled 78,163-row bright-star subset, selected to magnitude 9 with
usable catalogue distances. The HYG catalogue compilation draws from
Hipparcos, Yale Bright Star and Gliese. It is not as precise or complete
as Gaia; missing radial speeds are zero in propagation, and radii and
colours are estimates. Existing Gaia files are retained unchanged and
their six-dimensional astrometry takes precedence for approximate
J2000 position/distance matches. HYG and HIP identifiers are searchable.
The wide-field exposure is the default; deep exposure may still show
Gaia sampling footprints because the Gaia cache is incomplete.
The bundled subset requires no extra download. Data attribution and
CC BY-SA 4.0 licensing are in
[src/universe/astronomy/data/HYG_NOTICE.md](src/universe/astronomy/data/HYG_NOTICE.md).

### Add real Gaia DR3 stars

The viewer is immediately usable offline with its named seed catalogue.
To import a larger, measured selection, run once from the repository root:

```powershell
cmd.exe /d /c ".venv\Scripts\python.exe -m universe --download-stars 2>&1"
```

The importer first accesses the Space Telescope Science Institute (STScI)
MAST Gaia DR3 HATS catalog, an anonymous public S3 collection of spatially
partitioned Parquet files. It selects up to three partitions in each of
the twelve equal-area HEALPix base faces (up to 36 files), reads only
the astrometry, photometry, uncertainty and available physical columns,
and selects up to 1,250 sources per partition. No archive SQL query is
required for this path. This is a geographically distributed sample, not
a complete all-sky census; the maximum is 45,000 sources per run,
not a guaranteed count. Parquet source files can be large, so projected
reads can still transfer substantial data. The optional GitHub workflow
avoids that transfer on the user's own computer.

If the public files are unavailable, the importer tries ESA, GAVO,
NOIRLab, ARI and VizieR through smaller sky-region TAP queries without
a global sort. Both paths require positive parallax with signal-to-noise
at least 10 and measured proper motion and radial velocity. Successful
batches are merged by source ID and saved immediately to the git-ignored
`data/stars/gaia_dr3.csv`. A later failure preserves the usable cache.
An incomplete download returns a nonzero exit code.
TAP requests use VOTable, verified TLS and server diagnostics. The
importer deliberately does not query `radius_gspphot` from the Gaia
main source table: it belongs to the astrophysical parameters table.
Missing physical values remain model estimates. Gaia DR3 positions are
propagated from each row's reference epoch. The Gaia identifiers are
stored as decimal strings, not floating point. Close matches to the
seed stars are deduplicated. Inverting high-quality parallax is an
approximation, and missing radius/temperature use identified model
defaults. No photometric dust/extinction model, full galactic
gravitational integration or complete observed stellar population is
claimed.

Gaia acknowledgement: This work makes use of data from the European
Space Agency (ESA) mission Gaia (https://www.cosmos.esa.int/gaia),
processed by the Gaia Data Processing and Analysis Consortium (DPAC).
Gaia Collaboration et al., 2023, A&A 674, A1, Gaia Data Release 3.
See the data model:
https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html

Public catalogue services:
- STScI/MAST Gaia DR3 HATS public dataset: https://registry.opendata.aws/mast-gaia-dr3/
- GAVO Gaia DR3 lite: https://dc.g-vo.org/tableinfo/gaia.dr3lite
- NOIRLab Astro Data Lab: https://datalab.noirlab.edu/data-explorer?showTable=gaia_dr3.gaia_source
- ARI Heidelberg: https://gaia.ari.uni-heidelberg.de/dr3_tap.html
- CDS VizieR (I/355/gaiadr3): https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=I/355

Alternative when local internet access fails: open GitHub Actions,
select the `Gaia DR3 Catalog` workflow and run it manually. When at least
one batch is available, download the `gaia-dr3-catalog` ZIP artifact from
the workflow run and extract `gaia_dr3.csv` into `data/stars/` in this
checkout. If the run failed after downloading some batches, the artifact
can still contain a usable partial catalog. An existing locally downloaded
catalog should not be overwritten unless the replacement is preferred.

Milky Way context:
https://imagine.gsfc.nasa.gov/science/featured_science/milkyway/

Seed astrometry references are stored with each seed record in
`src/universe/astronomy/stellar_catalog.py`. Alpha Centauri A is
a coarse linear approximation using a published compilation of the
binary system's parameters, not a resolved binary orbit.
Vega's parallax is 130.23 mas (Hipparcos revised value).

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
- Stellar navigation with an offline named catalogue, optional Gaia DR3 import, 3D galactic model and independent overview.
- Explicit source and data-quality metadata.
- JPL/NASA mean radii and masses, secular IAU spin model, target-relative 3D drawing,
  solar illumination, illustrative rings/atmospheric rim, and observational map/photo import.

High-precision ephemerides/orientations, collision avoidance, spacecraft
gravity/acceleration, complete minor-body catalogues, terrain, physical atmospheric scattering, complete observed planet maps,
stellar catalogues and extragalactic coordinates are not implemented yet.

See [architecture](docs/architecture-001.md) for design rules and references.

See [3D viewer and texture credits](docs/architecture-002-viewer.md).

See [navigation and outer solar system](docs/architecture-003-navigation.md).



## Optical V6: inspection and visibility

The optical window uses a corrected low-light display transfer curve. M42 is
rendered by true three-dimensional ray intersection, with the same geometry
outside and inside the volume; it is not a background photograph. Its dust
structures, emission and dynamic range are still approximate. A deterministic
population of 3,000 explicitly simulated members supplements the incomplete
observed catalogue in and around M42. NASA describes thousands of forming
stars in the nebula: https://science.nasa.gov/asset/hubble/orion-nebula-3/

Real belts are primarily empty space. The sampled 15,004 small bodies are
not the full real population. Their positions and sizes are not forced onto
the flight path. A rapidly passing contact can be unresolved or pass between
frames. The nearest sampled body and distance are now reported on the HUD.

For a reproducible daylight approach: choose the known comet with Tab, or
press N after choosing a belt with F2/F3. Set a speed and press Shift+G.
The ship will travel around the dark side when necessary to reach a sunlit
inspection position about 4.2 modeled radii from the existing body center.
The camera faces the body on arrival. This is a geometric inspection route,
not a collision-avoidance or orbital-insertion simulation. To pass alongside
after arrival, reduce speed (for example 0.00001 c in B) before moving manually.
The ordinary G autopilot and the independent X sensor overlay are unchanged.
Cold Kuiper belt bodies do not artificially acquire glowing tails.


## Optical V7: radar contact types and actual close passes

The navigational radar is a geometric catalogue/model display, not a
physical sensor capable of returning instantaneous radar echoes over
interstellar distances. Its circle is a radius, not a view through the
window. The auto radius depends on the selected speed (25 seconds of travel,
rounded upward); Shift+R cycles fixed radii independently of movement.
The same radius applies to the optional X sensor overlay.

Amber diamonds are minor bodies, blue crosses are observed catalog stars,
and gray rings are simulated stars. Contact counts refer to the full 3D
search radius; the graphics retain a limited sample (including the nearest
contacts). Contacts behind, above or below the ship can project near its
center; fading indicates out-of-plane distance. The HUD gives the nearest
other star's actual 3D distance and the closest minor-body and other-star
passes since entering flight or starting a new autopilot leg. It measures
the center-to-center minimum along each frame's continuous linear relative
trajectory, not the distance on the 2D radar. No extra bodies are spawned.

The diagnostic "Disk-size crossings between frames" counts distinct bodies
whose physical radius-to-distance ratio was large enough to resolve a
disk at some instant between two sampled positions even though it was
below that threshold at both endpoints. It is geometric only: phase,
brightness, occlusion and viewing direction may still prevent seeing a
body. The straight relative segment is a numerical approximation to
motion over a frame. At high fictional FTL speed encounters can be shorter
than a frame. They are logged rather than rendered at false sizes or
artificially held in view.


## Optical V8: surface detail and highlight protection

A resolved illuminated body in the viewing direction meters the common
surface exposure, in all three optical modes. A gradual angular-size
weight prevents unresolved distant objects from unnecessarily reducing
the gain. Illumination and phase still depend on the scene geometry and
inverse-square solar irradiance. A highlight-compressing display curve
keeps surface detail instead of clipping it to white. Unresolved star
visibility, nebular rendering, navigation and sensor contact logic remain
independent. Display exposure is an approximation, not a calibrated
photometric or human-vision instrument.

The package includes the original 2048 × 1024 NASA LRO CGI Moon Kit
color map, so the Moon's maria and crater markings do not depend on a
separate texture download. It is an image map, not a terrain/elevation
mesh. Source: https://science.nasa.gov/svs/cgi-moon-kit/

Saturn uses a 2011 Cassini ISS RGB global-map browse product from NASA's
Planetary Data System (Li, West, Jiang, Knowles, 2023,
https://doi.org/10.17189/rkkb-6y30). The color map was cropped to its
872 × 437 plot interior (x=206:1078, y=175:612 in the browse PNG).
Missing black rows (77 of 437) were interpolated from neighboring
observed rows; at the poles the nearest observed rows were extended.
The resulting map was resized to 872 × 436. This is a reconstructed
historical cloud texture, not an observation of Saturn at today's UTC.
The original browse URL and attribution are in the asset metadata.

Saturn's equatorial and polar radii (60,268 and 54,364 km) match the
PDS map label; the radius used for navigation remains its mean radius.
The ring mesh is scaled from physical ring radii, with D, C, B, A and F
rings, the Cassini Division, Encke and Keeler gaps. The radial brightness
and optical-depth variation, ring shadows and ring-particle scattering
are approximate, not a measured high-resolution photometric ring map.
Source: https://science.nasa.gov/saturn/rings/

The optional EGL pixel regression now checks that close sunlit Moon and
Saturn disks remain visible, textured and below clipping in every
exposure mode, in addition to the prior Orion/comet/radar regressions.

## Optical V9: external objects and exoplanet systems

Press **V** (or the Objects button) to open the external-object browser.
Select a category, optionally enter a name and Search, then select a target.
The result list is paginated and, without a search string, sorted by distance
from the Sun. After selection set speed and press **G**. For a modeled
exoplanet, Shift+G approaches its illuminated side. Labels (L), radar and
the optional X sensor overlay remain visually separate from the window.
Violet radar diamonds are additional catalogue/model targets.

The bundled NASA Exoplanet Archive PSCompPars snapshot of 2026-12-27 contains
6,488 published archive entries. The simulator preserves incomplete entries:
6,461 have a usable host distance after the supplemental Luhman 16
astrometry, 6,443 exoplanets have enough parameters to model an orbit,
one additional catalogue entry is the Luhman 16 B brown dwarf, 17 are
host-only navigation waypoints and 27 lack usable distance data. The
archive includes some objects near or within the brown-dwarf mass range;
the catalogue's inclusion is not a claim that every entry is a planet by
all definitions. Archive host stars absent from the existing catalogue
are included; identifier or close direction-and-distance matches reuse
existing stars. Their astrometry may have an uncertain reference epoch and
missing motion components. New star and exoplanet positions are
not precise interstellar rendezvous ephemerides.

Orbital motion is evaluated in real time with an analytic Kepler model:
period, semimajor axis, eccentricity, inclination, argument of periapsis
and available transit/periapsis epoch are taken from the archive;
semimajor axis or period may be derived from the other and stellar mass.
Unknown orbital angles and phases use reproducible assumptions. The
longitude of ascending node is modeled, and transit epoch conversion is
approximate. Composite parameters can come from different publications.
Missing radii are estimated or assumed; no planet's surface is claimed
to have been photographed. Optical angular size uses catalogue or model
radius, reflected sunlight uses host-star luminosity and approximate
color/phase. No fake planets are placed along the flight path.

Selected other targets (16 additional distinct entries, besides the
Luhman 16 B archive entry):

| Type | Examples |
| --- | --- |
| Black holes | Sagittarius A*, Cygnus X-1 |
| Neutron stars | RX J1856.5-3754, plus the pulsars below |
| Pulsars | Crab and Vela |
| White dwarfs | Sirius B, Van Maanen 2 |
| Brown dwarfs | WISE 0855-0714, Luhman 16 A and B |
| Binary systems | Alpha Centauri AB, Sirius AB, Luhman 16 AB |
| Star clusters | Pleiades (M45), Hercules Cluster (M13) |
| Supernova remnants | Crab Nebula (M1), Cassiopeia A |
| Protoplanetary disks | HL Tauri, PDS 70 |

These are selected, documented examples, not exhaustive class catalogues.
Black holes use an approximate non-spinning Schwarzschild photon-capture
shadow radius, not a solid surface or a GR ray-traced/lensed sky. The
Cygnus X-1 waypoint has system-level astrometry. No EHT false-color
radio photograph or fictitious glowing accretion disk is injected into
the optical window. Compact stars use approximate photospheres and
pulsars list their approximate rotation period rather than drawing radio
beams as visible laser rays. Cold brown dwarfs may be virtually invisible
in the normal window. Binary relative orbits are modeled and are not
precise barycentric ephemerides; Luhman 16 uses observed barycentric
astrometry and a split relative orbit.

Optical V9.1 models M13 with 300,000 stars (an illustrative count within
NASA's hundreds-of-thousands estimate) and M45 with 1,000 model stars.
Individual absolute magnitudes follow an illustrative population mix and
are normalized to the catalogued integrated visual magnitude. M13 uses a
truncated Plummer density profile with an approximate 12 ly scale radius,
not measured individual positions. Visible members use their own observer
distance, not the cluster center distance. Overlapping light points use
bounded screen blending; faint stars are not individually drawn below the
selected magnitude limit. Far unresolved clusters may appear as a single
integrated point. The HUD distinguishes modeled cluster members from the
other catalogue/galaxy stars. Individual members are not separate flight
targets, and some model members of M45 may overlap real catalogue stars.
Supernova remnants use a filamentary shell integrated along the line of
sight, with approximate visible-light brightness, not a false-color
infrared image. This is a fixed illustrative shell at the measured
extent, not a time-resolved hydrodynamic solution. The protoplanetary
disks use documented extent and orientation and an illustrative
radial optical-depth profile. No actual 3D images of them exist.
At very large distances navigation enforces a conservative numeric
standoff based on floating-point resolution. Distances and phases
are subject to astrometric uncertainty, and FTL remains fictional.

Sources, query and data checksum: [External catalogue provenance](src/universe/astronomy/data/EXTERNAL_SOURCES.md).


### Optical V9.1: star cluster visibility regression

At the existing M13 arrival distance of 91 light-years, all three optical
modes are now tested using rendered-pixel differences with the cluster
hidden versus visible. The test verifies thousands of distinct visible
light pixels rather than just the visibility flag on the scene node.
A near-cluster HUD records the modeled membership, light-point count within
a conservative forward sight cone, and distance to the nearest modeled
member. No artificial translucent cluster billboard or enlarged stars
are added.

## Optical V10: flight deck and manual rendezvous

The default cockpit has three restrained instrument groups beneath the
unobstructed forward view: navigation, flight controls and sensors.
The previous detailed HUD is available through **Details / keys**
(Shift+D). It includes UTC, model ICRS/SSB coordinates and floating-point
coordinate spacing, not a claim of absolute positional accuracy.
Shift+H hides the entire cockpit, sensor overlays and object labels
without altering the ship's motion. Z still controls the optical exposure.

The normal flight deck is transparent. Labels, button captions, instrument
borders and radar markings adapt to the rendered scene directly behind them:
light on dark space, black on bright surfaces, even within a single label.
The contrast is calculated on the GPU, independently of optical exposure and
without modifying the astronomical scene. Buttons retain their hit areas and
brief hover/press feedback; the STOP button retains a subtle warning tint.
Detailed information and selection dialogs retain readable dark backgrounds.
If the graphics driver cannot allocate the scene colour buffer, the viewer
reports this and uses the previous dark instrument backgrounds instead.

| Control | Function |
| --- | --- |
| MANUAL / F | Enter free flight (F also switches between orbit view and flight) |
| Arrows | Yaw and pitch |
| Insert / Delete | Roll |
| W/S, A/D, Q/E | Forward/backward, lateral, vertical translation |
| Shift+F | Fine attitude control (3 degrees/s instead of 75) |
| Shift+C / DRIFT | Inertial model: releasing thrust leaves the velocity vector unchanged, including while turning |
| Shift+M / REL | Target-relative assisted translation; match the chosen object's modeled displacement without automatic pointing or approach |
| C | Previous heading-following cruise mode |
| B | Set speed in multiples of c, km/s or m/s; includes high-speed presets |
| PgUp / PgDn / wheel | Speed steps, down to 0.02998 m/s |
| Space | Immediate simulated stop, including disabling relative assist |
| G | Existing destination autopilot |
| Shift+T | Destination chooser (including existing star, moon, object, nebula and region menus) |
| Shift+N | Closest small-body contacts within the selected radar range, with bearing and elevation |
| N | Nearest modeled small body in the selected region |
| Enter | Acquire the small-body contact closest to the sightline within a 4-degree cone and sensor range |
| R / Shift+R | Radar/map / range selection (now includes 100 km and 1 km) |
| X / Z / L | Sensor overlay / optical exposure / labels |
| Shift+G | Existing sunlit inspection autopilot |
| Shift+H / Shift+D | Hide/show instruments / detailed information |

To manually rendezvous, fly to a belt region, stop, select a contact,
use AZ/EL to align the nose, and enable REL if desired. Set an appropriate
relative speed (for example 25 m/s for a close approach) and manually
translate with the movement keys. Object selection does not automatically
aim the ship or engage autopilot. The bearing and elevation use the
ship's rotated coordinate frame and the radial/lateral relative velocities
are estimated from the modeled object motion. The contact list is a
snapshot; every selected object's position continues to evolve.

The assisted mode intentionally uses direct commanded translation; REL
idealizes target velocity matching by applying the modeled reference
displacement. The optional drift mode keeps a separate velocity vector
and uses the selected speed to scale thrust (a four-second ramp from rest
to the selected speed, bounded by the current/selected speed). It is not
a mass, fuel, gravitational, relativistic, or structural-load model.
The stop button is an immediate simulator brake, not a claim about a
physical spacecraft. FTL remains fictional. A 3D radar contact is not
necessarily visible to the naked eye. No new astronomical objects or
artificial nearby fly-bys are added by the cockpit.

The functional separation of display groups and independent attitude and
translation controls is informed by the public
[NASA Orion crew systems description](https://www.nasa.gov/reference/crew-systems/).
The visual interface is an original design, not a copy of Orion or a
fictional franchise cockpit.

[Actual rendered flight-deck preview (Saturn, instrument exposure)](docs/optical-v10-flight-deck.png)


## Optical V11: relative velocities and Impulse / Warp

The instruments now distinguish the ship velocity magnitude, the selected
target velocity magnitude, and the magnitude of the vector difference
between them, all in the simulator's ICRS/SSB model frame. Opening/Closing
and lateral relative velocity remain separate directional measurements.
Target velocities are derived from the same model: barycentric planetary
states, modeled Kepler orbits, interpolated Horizons state vectors for
known comets, catalogue stellar motion, and the galactic rotational model.
Fixed model waypoints in nebulae have zero modeled velocity. Neither these
values nor the simulated frame provide an absolute universal rest frame.
Unknown radial motions, approximate orbits and model precision still limit
accuracy. The actual ship velocity and the selected command are independent.

The normal Warp slider has discrete steps 1–30 and an Impulse position.
The original-series/Kirk convention is extended to Warp 30 using
**v/c = W³** ([technical scale reference, Hubert Zitt, p. 6](https://www.startrekvorlesung.de/presse/extras/STV-Extras07_USA05_Formelsammlung.pdf#page=6)).
This is a fictional travel scale, not a physical theory of FTL.
Impulse expresses a percentage of c below Warp 1; it is not a claim about
a canonical full-impulse speed. The Impulse slider position selects 10% c,
and the two Impulse buttons select 10% or 30% c. Lower speeds are available
with B, Page Down or the mouse wheel. Spin the wheel or use Page Up/Down
to step through the same integer Warp levels (and fine sublight steps).
Selecting a speed does not by itself start a stopped ship.

| Warp | Speed |
| --- | --- |
| 1 | 1 c |
| 2 | 8 c |
| 5 | 125 c |
| 10 | 1,000 c |
| 20 | 8,000 c |
| 30 | 27,000 c |

B accepts e.g. `Warp 12`, `Warp 2.5`, `Impulse 10%`, `25 m/s`,
`5 km/s` or `1e10 c`. For intergalactic research trips, B still supports
the previous explicit numerical limit of 1e12 c. Speeds above Warp 30 are
marked **Extended**, not falsely labeled Warp 30; the slider remains
at its upper endpoint until a normal stage is selected. All six-axis
manual, drift, relative, cruise and autopilot controls remain unchanged.

## Optical V12: scientific object information and local relativity

Click an optically visible object in the window to inspect it without changing
the flight destination. A click on a catalogue choice still selects the
destination where navigation is available and also opens its information card.
Shift+I (or Object info on the sensor panel) opens/closes information for the
current destination; Esc or Close dismisses the card. Sensor-only contacts can
be inspected through Contacts, even when they are invisible in natural light.
Window only hides the card. Information contains the provenance, physical or
model parameters and available sources; statistical stars and minor-body samples
are explicitly distinguished from observed objects.

V lists two observed quasars, 3C 273 and 3C 48, and the Planet Nine hypothesis.
Their information-only entries never enter the radar, optical geometry or
autopilot. For quasars, the observed sky coordinates and redshift do not
establish an exact present-day 3D position in the static local ICRS/SSB model.
For Planet Nine, the published inferred orbital region is retained without
inventing an object position. Other theoretical phenomena with no specific
observationally motivated region are not added as destinations.

- [NASA Hubble 3C 273](https://science.nasa.gov/asset/hubble/quasar-3c-273-2/)
- [SIMBAD 3C 273](https://simbad.cds.unistra.fr/simbad/sim-id?Ident=3C+273)
- [SIMBAD 3C 48](https://simbad.cds.unistra.fr/simbad/sim-basic?Ident=3C+48)
- [Brown & Batygin 2021, The orbit of Planet Nine](https://arxiv.org/abs/2108.09868)
- [NASA hypothetical Planet X](https://science.nasa.gov/solar-system/planet-x/)

The sensor panel adds a special-relativistic sublight clock. For actual
frame-average ship speed v less than c it integrates dt sqrt(1-v²/c²);
fictional FTL motion and intervals classified as FTL are excluded, not assigned
imaginary proper time. This is a sampled flat-spacetime diagnostic, not an
onboard clock prediction for a complete FTL journey. The clock does not
advance in orbit-camera mode and starts a new sample when a new free flight is entered. The information card reports model range and
Euclidean light travel time, and, for moving bodies with modeled velocities,
the SR frequency ratio including transverse effects. The ratio is diagnostic
only: images are not retarded or Doppler-shifted, and gravitational time
dilation, lensing, cosmological expansion and relativistic flight dynamics are
not yet simulated. See [Einstein Online: Doppler effect](https://www.einstein-online.info/en/spotlight/doppler/).

## Optical V13: international scientific archives

International sources complement the existing NASA, ESA and Gaia catalogues.
The app works offline without downloading any additional data. To install
the optional original archives (about 244 MB download), from the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m universe --download-international
.\.venv\Scripts\python.exe -m universe --compare-ephemerides
```

The downloader checks file format/content, source URLs and SHA-256 and
records the retrieval in local `data/international`. The app uses verified
JPL DE440s solar-system states if present, with the original approximate
ephemeris as fallback. Russian EPM2021 and French INPOP21a independently
run as calculations, not independently established measurements: their
pairwise spreads are reported at the specified UTC epoch in common
geometric SSB and heliocentric frames. The report is saved in
`data/international/ephemeris_comparison.json`. These spreads are not
navigation uncertainty bounds; many planet positions are system barycenters.

The Chinese LAMOST data adds 256 bundled (1,024 after download) observed
quasar information entries, with recorded sky coordinates and redshift;
no invented galactic-scale navigation markers. Use V > Quasars, Candidates,
or Other observations. Japanese Hayabusa2's original Ryugu shape is analyzed
for object information; it is not yet a flyable rendered asteroid. India’s
Chandrayaan research is referenced in the Moon information card. The
downloaded Chinese Tianwen-1 historical Mars mosaic replaces the Viking
texture only when its receipt and texture are valid. French Exoplanet.eu
matches are displayed in existing planet information cards and saved to
`data/international/exoplanet_comparison.json`; existing NASA data remains
the basis of orbital calculations. No duplicate planet targets are added.

See [international archive sources and limitations](docs/international_sources.md)
for integration status, references, credits and example measured differences.
