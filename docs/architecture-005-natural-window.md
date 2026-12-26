# Natural optical window

The normal viewport represents the unaided optical view through a spacecraft window.
Navigation aids do not alter visibility. Labels (L), sensor diamonds/crosshair (X)
and instrument exposure (Z) are explicit opt-ins. The radar still uses geometric
positions and independent contact ranges. The visual threshold is set by actual
angular size, measured or estimated apparent magnitude, and an approximate
direction-dependent eye-adaptation model.

The black background, inverse-square incident sunlight, Lambertian phase law,
zero artificial night-side ambient light, simplified surface exposure and Saturn
ring illumination/shadows are intentionally approximate. Display contrast cannot
reproduce the dynamic range of human vision, and there is no radiometric
calibration, realistic eye point-spread function, multiple illumination,
relativistic aberration, full light-time correction or photometric comet model.
Instrument exposures are explicitly separate from the window. Higher-than-light
cruise speeds remain an existing fictional simulation convenience.

Four individually named nuclei use independent shapes derived from the observed
general morphology (elongated Halley, bilobed 67P, narrow-necked Hartley 2,
irregular Tempel 1), sizes, illustrative surface maps and approximate rotation.
The historical photographs are unmodified references available via P; a single
photograph is not used as a global texture. Generic asteroid and icy nuclei
retain stable geometry variants. Dust and ion tails and coma are activity
approximations, not measured gas emission.

## Scientific sources and provenance

- JPL Horizons: https://ssd.jpl.nasa.gov/horizons/
- API: https://ssd-api.jpl.nasa.gov/doc/horizons.html
- JPL SBDB: https://ssd.jpl.nasa.gov/sb/orbits.html
- API: https://ssd-api.jpl.nasa.gov/doc/sbdb.html
- Bundled vectors retrieved 2026-12-26, one-day spacing, 2026-01-01 through
  2028-01-01 TDB, solar center, ICRF, geometric, position in m, velocity in m/s.
  Comet identity, frame and units were checked before saving; the actual
  Horizons target/solution is recorded in the compressed data.
- Bundled SBDB response includes original orbit solution, epoch and element
  uncertainties. Outside sampled vector range, two-body propagation is only
  approximate and is explicitly labeled. Refresh using --download-comets.
- NASA comet physics: https://science.nasa.gov/solar-system/comets/facts/
- NASA main belt spacing: https://science.nasa.gov/mission/dawn/faq/
- Halley: NASA/ESA/Giotto Project, PIA17485,
  https://science.nasa.gov/photojournal/comet-halley/
- 67P: European Space Agency – ESA/Rosetta/NAVCAM, original unmodified
  1 December 2014 mosaic, CC BY-SA 3.0 IGO,
  https://www.esa.int/media/comet-on-1-december-2014-navcam
  Licence: https://creativecommons.org/licenses/by-sa/3.0/igo/
- Hartley 2: NASA/JPL-Caltech/UMD, PIA13570,
  https://science.nasa.gov/photojournal/introducing-comet-hartley-2/
- Tempel 1: NASA/JPL-Caltech/UMD, PIA02127,
  https://science.nasa.gov/photojournal/hit-me-with-your-best-shot/
- M42 location and distance: https://science.nasa.gov/universe/stories/quick-reads/discovering-the-universe-through-the-constellation-orion/
- M42 coordinates: https://www.messier-objects.com/messier-42-orion-nebula/
- M42 visible vs deep exposure: https://science.nasa.gov/image-article/apod-2025-april-20-the-orion-nebula-in-visible-and-infrared/

M42 has an approximate 15-light-year radius. Its volumetric emissivity and
extinction are procedural, spatially integrated, intentionally weak and
desaturated in the unaided-eye mode. The volume is not an empirically measured
3D dust map. Foreground stars are not attenuated; background stars crossing
the volume receive approximate optical extinction.

## V6 correction after user flight test

The first linear nebula-output mapping gave near-black pixels even from the
center of M42. A camera-centered ray projection eliminates dependence on
the enclosing mesh's inside/outside face orientation. The emission uses a
nonlinear display transfer, directionally varying but world-anchored
filament and cavity structure. The model remains gray in naked-eye mode.
A local approximate population of 3,000 simulated cluster members reflects
the order of magnitude of the star-forming region described at
https://science.nasa.gov/asset/hubble/orion-nebula-3/. Individual member
positions and photometry are not measured; real catalog stars are separate.

Dark-adapted surface exposure is remapped globally instead of artificially
increasing body sizes or adding light to the unlit hemisphere. Shift+G is a
navigation-only route to the illuminated side of a selected minor body,
with a clearance waypoint when necessary and a final physical standoff.
The nearest-body distance is diagnostic only. The sparse models still
do not represent every real asteroid or icy body; their distribution
does not follow the ship.
