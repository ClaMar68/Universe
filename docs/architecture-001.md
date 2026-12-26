# Universe: phase 1 — time and data contracts

- The simulation uses the real current UTC date from the operating system. There is no global simulation speed multiplier. A monotonic clock measures intervals independently of wall-clock corrections.
- Ephemerides will use astronomical time scales (e.g. TDB for appropriate JPL ephemerides). Astropy converts a UTC snapshot to the appropriate scale. The clock's Python datetime representation is limited to microseconds and cannot directly represent a leap second. The host clock must itself be synchronized.
- When restarted, absolute time comes from the current host clock, not the last stored frame. The solar system provider evaluates astronomical positions for that epoch; the clock itself does not propagate objects.
- User navigation speed will be independent of simulation time. Superluminal travel is a fictional navigation feature, not a physical prediction or a relativistic proper-time calculation.
- Positions and velocities have explicit SI units, reference frames, epochs and provenance. Distances are only calculated between positions in the same frame and epoch. Future imports must retain the original catalogue timestamp/time scale and uncertainty; the initial model's normalized UTC datetime is not a full archival astrometric epoch format.
- Unknown physical properties and velocities are None, never silently zero. Numeric values and visual approximations have provenance. The solar system provider supplies calculated ephemeris states; physical parameters and stellar catalogue values are not yet imported.
- Object IDs are stable and namespaced. Relations are independent of object ownership: a binary can have two stars related to one barycenter; a rogue planet can have no orbit relation. This first graph records relationships but does not calculate gravity.
- Observed and reconstructed image assets need a reference; procedural representation has generated provenance. A deterministic seed is derived from the object's stable ID. Rendering and actual image generation are later phases.
- The initial in-memory model is for validation and small systems. It must not be instantiated as millions of individual Python objects; the catalogue layer will use columnar data and streamed spatial queries.
- Coordinates may be in local reference frames. A single global float coordinate is not capable of preserving small-scale precision at galaxy-sized distances. General frame transformations and camera-relative rendering are future work; the report supports same-epoch heliocentric translation.

References:
- https://docs.astropy.org/en/stable/time/
- https://ssd.jpl.nasa.gov/horizons/
- https://gea.esac.esa.int/archive/

## First ephemeris implementation

The default provider evaluates one consistent UTC epoch via Astropy Time (TDB)
and get_body_barycentric_posvel(..., ephemeris="builtin"). The resulting ICRS
Cartesian positions and velocities are stored in metres and metres per second.
The state provenance is inferred, as it is computed from an approximate
ephemeris rather than a direct measurement. The models for outer planets can
represent planetary-system barycenters approximately; no moon-level precision
or live spacecraft data is implied. The body relationships are descriptive,
not a gravitational integrator. Only the Moon and Earth-Moon barycenter are
included beyond the Sun and eight planets. The built-in ephemeris needs no
kernel download. IERS auto-download is disabled for this calculation.

The command-line report translates positions and velocities by subtracting
the Sun's state vectors (ICRS-aligned axes); distances from Earth use the
original, common-frame positions. It does not display light-travel-time
corrected observed sky positions. A future rendering mode may model the
difference between simultaneous modeled position and observed light.

NavigationSpeed supports configurable finite nonnegative multiples of c. Its
distance and displacement calculations use elapsed seconds and never modify
astronomical time. It does not implement acceleration, relativistic effects
or gravity; superluminal movement is deliberately fictional. A 2.5 million
light-year journey at 100,000 c would take 25 Julian years in this model.

Additional references:
- https://docs.astropy.org/en/stable/api/astropy.coordinates.get_body_barycentric_posvel.html
- https://docs.astropy.org/en/stable/coordinates/solarsystem.html
- https://science.nasa.gov/solar-system/
- https://www.iau.org/public/themes/measuring/
