# Universe: phase 3 — free flight and outer solar-system navigation

## Coordinates and clocks

The navigation model stores the camera's position in the same barycentric
ICRS-axis coordinate frame and SI metres as the solar system. Motion uses
the full monotonic elapsed time of the real-time clock sample in seconds.
The independent UTC wall clock continues to determine the astronomical
epoch. Increasing the ship speed does not accelerate the universe's time
or alter its ephemerides. Flight is kinematic: no simulated acceleration,
gravity acting on the vehicle, collisions or relativistic time dilation.
Superluminal travel is a fictional simulation option.

Orbit/inspection mode retains the original target-relative camera and
direct target selection. Entering flight preserves the camera's current
position. Leaving flight re-centres the camera direction on the selected
body (or the Sun for a region); Home is an explicit reset to the overview.
Very near/inside a body, the orbit camera's safety minimum distance applies.

In flight, the camera is the scene origin. Scale depends on the distance
to the nearest modelled body; source positions remain independent of
render scale. Flight uses one continuous 3D sphere for every planet, with
its render radius and center distance scaled by the same factor when needed
to fit the viewing range. Their ratio preserves physical angular size.
Planets and moons are culled below a one-pixel projected diameter
(Saturn’s ring extent counts separately). There is no minimum rendered size,
artificial size floor for an unresolved planet, moon or nucleus.
Unresolved sunlit bodies use approximate geometric albedo, Lambert phase
and inverse-square illumination and observer distance to estimate reflected
light. Gaia/seed absolute magnitudes or model luminosity estimates determine
stellar apparent magnitude by the distance modulus. The default illustrative
wide-field camera fades to zero at 9.0; Z cycles deep camera (14.5)
and approximate naked eye (6.5).
No distance-independent minimum brightness is used. Stellar photospheres
use physical angular radii once resolved. Galactic overview and radar are
explicit schematic navigation displays, not optical renderings.


The speed entry accepts nonnegative multiples of the defined speed of light
up to 1e12 (one trillion c). The upper bound avoids impractical jumps at
this development stage. Page Up/Down and wheel select speed steps.
F7–F12 provide direct 0.1, 0.3, 1, 3, 1,000 and 100,000 c presets.
The default flight speed is 1 c, but the ship is stationary until a flight
direction or cruise/autopilot command is active. The actual displayed
relative travel speed is based on the commanded position change divided
by elapsed real time; it can be below the selected speed throughout the
final approach. The distance counter accumulates only commanded flight
movement, not the motion of the body while holding position relative to it.
The approach progress is an estimate based on remaining distance versus
the initial destination separation and can change with target motion. The
autopilot steers towards the current destination, caps its per-frame
movement to the remaining distance and holds its arrival offset relative
to the moving target. For physical destinations it begins an illustrative
kinematic braking zone within 128 arrival radii. The selected speed remains
the cap; the additional distance-dependent cap has a 1.15-second time
constant. Movement is integrated across both regimes over elapsed seconds,
and the ETA includes the final approach. Manual and cruise motion do not
use this braking. Universe time is not altered.
Manual flight or the Space key cancel the autopilot/hold.

## Input and Windows startup

The right-hand controls and keyboard bindings dispatch through the same
command path. The HUD displays the latest received command. Discrete
mouse steering buttons rotate in 12-degree steps; held keyboard keys
provide continuous steering and translational motion.

Window focus is requested at startup. A confirmed transition from focused
to unfocused clears held keys; the continuous scene update does not
discard input based on a potentially stale foreground property.
Panda3D retains its normal window-event processing. The viewer does not
automatically focus other applications or require administrator access.

The Windows PowerShell 5.1 launch example merges standard error into
standard output within cmd.exe. Normal graphics-pipe initialization and
Git progress messages are not evidence of failure. Actual errors remain
visible.

## Pluto and regions

Pluto's heliocentric position is calculated from the JPL/Standish Table 1
Keplerian elements and rates fitted for 1800–2050, using the current TDB
epoch. A centred 60-second difference provides the heliocentric velocity.
The J2000 mean ecliptic vector is rotated to equatorial axes approximately
aligned with ICRS, then the Astropy Sun barycentric position and velocity
are added. This is a lower-accuracy Pluto-system approximation, not a
precision ephemeris of Pluto relative to Charon.

- Orbital elements: E. M. Standish, JPL/Caltech, *Keplerian Elements for
  Approximate Positions of the Major Planets*, Table 1
  (historical paper mirrored at https://www.rschr.de/PRPDF/aprx_pos_planets.pdf).
- Formulae/current JPL reference: https://ssd.jpl.nasa.gov/planets/approx_pos.html
- Pluto physical parameters: https://nssdc.gsfc.nasa.gov/planetary/factsheet/plutofact.html
- Pluto rotation: https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00011.tpc
- Pluto color mosaic PIA11707: https://science.nasa.gov/photojournal/pluto-color-map/
  Credit: NASA/Johns Hopkins University Applied Physics Laboratory/Southwest Research Institute.
  Historical New Horizons images, with markedly lower resolution on the
  non-encounter hemisphere and incomplete observational coverage.

Region waypoints are fixed heliocentric offsets determined on selection.
Disk region waypoints lie in the mean ecliptic; Oort cloud waypoints use
the current radial direction. They follow the Sun's barycentric position.
These are navigational coordinates, not individually discovered objects.

| Region | Approximate extent | Selected navigation distance |
| --- | --- | --- |
| Main asteroid belt | 2.2–3.2 AU | 2.7 AU |
| Main Kuiper belt | 30–50 AU | 40 AU |
| Scattered disk | Extends to nearly 1,000 AU and beyond | 100 AU |
| Oort cloud | Hypothesized ~5,000–100,000 AU | 5,000 / 100,000 AU |

Sources:
- https://science.nasa.gov/mission/dawn/faq/
- https://science.nasa.gov/solar-system/kuiper-belt/facts/
- https://science.nasa.gov/solar-system/comets/
- https://science.nasa.gov/solar-system/oort-cloud/facts/

The renderer no longer shows schematic ecliptic boundary circles and
great-circle guides. Instead, it generates a separately identified,
deterministic illustrative sample of small bodies. Each object carries
an orbital semimajor axis, eccentricity, inclination, node, periapsis
argument, mean anomaly at J2000, nominal radius and spin period.
The mean anomaly advances according to Kepler's third law at the
absolute TDB epoch; Kepler's equation yields heliocentric coordinates
in the fixed ICRS-aligned axes. No perturbations, actual comet catalog
elements, or physical population-density estimates are inferred.

The radar belt markers indicate synthetic locations independently of optical
resolution. The asteroid belt
and Kuiper belt are inclined disk distributions, the scattered population
has more eccentric orbits, and the Oort sample has isotropic orbital
planes. The Oort cloud remains a hypothesis, not a mapped region.
Up to 32 sufficiently resolved irregular bodies/tails are rendered without
visual amplification; unresolved bodies can be points of reflected light, if sufficiently bright.
Actual positions, nominal dimensions and navigation distances remain unchanged. The additional
600 eccentric simulated comet nuclei can show illustrative dust tails
pointing away from the Sun when within 4 AU. This is not a physical
outgassing model. Local illumination and procedural surfaces
are illustrative; cold bodies have no fabricated tails. Near the outer
cloud, exposure is schematic, not photometry. N selects the nearest
simulated object in the current selected region; if no region is selected
it chooses the nearest sample across the populations. The existing
autopilot then pursues that object's moving position.
H toggles the synthetic population; M toggles its radar/sensor contacts.
Saturn's physical ring geometry is unaffected.

The local flight radar uses the current spacecraft position as origin at
every update and a plane aligned with its current heading. Its radius is
the selected velocity multiplied by 25 seconds, rounded up to a 1/2/5/10
power-of-ten distance. The cyan flight trail contains actual sampled
positions reprojected about the spacecraft; amber is the projected target
or its off-scale direction. True target separation is shown numerically.
The local contacts use a shared spherical range test and sample for radar
and the 3D viewing direction. X toggles hollow sensor diamonds in the
flight camera for contacts not otherwise rendered optically. This is a
navigation projection, not a real radar detection/visibility model. Press R to
switch to the whole-system navigation map, a linear ecliptic projection
with a dynamic range;
objects above or below the plane have projected positions, not true
three-dimensional distances. The flight HUD reports the true 3D range.


## Moon catalogue

The satellite dataset joins the selected JPL physical-parameter and
mean-element tables for 45 additional moons. Every body is an independent
solar-system object with a measured equivalent mean radius, host relation
and independently advancing state vector. We add its planet-centric
Keplerian position and velocity to the host's approximate barycentric
state. Frame alignment uses the listed local Laplace-pole direction,
host equatorial pole (Uranus prograde orbital pole), or ecliptic.
The reference epoch and published sidereal periods are used; frozen
orbital elements neglect precession and perturbations, so current
orbital phases are approximate and must not be used as precision ephemerides.
Unknown masses are retained as unknown, not invented. Spin and geometry
are illustrative. The O panel exposes all 46 available moons including
Earth's Moon, using the existing focus/autopilot paths. 
- https://ssd.jpl.nasa.gov/sats/phys_par/
- https://ssd.jpl.nasa.gov/sats/elem/sep.html
- https://ssd.jpl.nasa.gov/sats/orbits.html
