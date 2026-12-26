# Universe: phase 2 — solar system viewer and physical properties

## Physical vs visual representation

The solar-system provider now populates mean radius (metres) and mass (kg)
for the Sun, eight planets and the Moon. The Earth-Moon barycenter has
neither a physical radius nor a surface and is not drawn as a planet.

The renderer subtracts the target's barycentric position before converting
the displacement to Panda3D's scene scale. The scale changes with the camera
distance, not with astronomical distance to different bodies; the camera
remains at 10 scene units from the target. Ephemeris samples are recalculated
each second from UTC and linearly propagated with the supplied velocity
between samples. Markers at small angular sizes can be toggled off. Their
size is a visual aid and never changes the object's underlying physical radius.
Spheres use mean radii, not oblate ellipsoids. There is no collision physics.
The user can orbit/zoom and jump the camera to a named body, not yet fly freely.

The orientation model uses the secular terms (pole RA/Dec, meridian W
and angular rate) from the NASA NAIF text planetary constants kernel
pck00011.tpc, evaluated in TDB days/centuries from J2000. Periodic
terms, libration, precise Earth rotation/EOP and differential rotation
of gases are omitted. The phase and axis are therefore approximate; gas
giant surface patterns and historical maps are not current measurements.
The shader provides a simple light direction from the Sun and an
illustrative atmospheric rim, not physical scattering or shadows.
The Saturn ring bands are stylized geometry, not an observed map.

## Data and imagery sources

- Planet mean radii and masses: https://ssd.jpl.nasa.gov/planets/phys_par.html
- Sun: https://nssdc.gsfc.nasa.gov/planetary/factsheet/sunfact.html
- Moon: https://nssdc.gsfc.nasa.gov/planetary/factsheet/moonfact.html
- Rotational constants: https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00011.tpc
- Earth Blue Marble: https://science.nasa.gov/svs/blue-marble-a-seamless-image-mosaic-of-the-earth-wms/
  Credit: NASA/Goddard Space Flight Center Scientific Visualization Studio,
  Reto Stockli/NASA Earth Observatory. Historical observation composite.
- LRO Moon color map: https://science.nasa.gov/svs/cgi-moon-kit/
  Credit: NASA/Goddard Space Flight Center Scientific Visualization Studio,
  Ernie Wright and the Lunar Reconnaissance Orbiter camera team.
- Mercury MESSENGER enhanced-color mosaic (PIA17386):
  https://science.nasa.gov/photojournal/enhanced-color-mercury-map/
  Credit: NASA/Johns Hopkins University Applied Physics Laboratory/Carnegie Institution of Washington.
  False/enhanced color; 180° E central meridian, simple cylindrical projection.
  Projection metadata: https://pds-rings.seti.org/press_releases/pages/PIA17xxx/PIA17386.html
- Mars Viking global mosaic: https://space.jpl.nasa.gov/tmaps/mars.html
  Credit: Caltech/JPL/USGS; processed Viking observational images.
- Jupiter Hubble OPAL 2015: https://science.nasa.gov/svs/hubble-maps-jupiter-in-4k-ultra-hd/
  Credit: NASA/ESA/Hubble OPAL team; NASA Goddard Space Flight Center Scientific Visualization Studio.
  Stationary historical cloud patterns, color composite, not live weather.
- Venus radar map: https://space.jpl.nasa.gov/tmaps/venus.html
  Credit: JPL/Caltech (McAuley). Magellan radar with gaps filled by Pioneer
  and Venera images. Not a visible-light view; the V key switches to it.
- Venus reference photograph: https://science.nasa.gov/image-detail/venus-single/
  Credit: NASA/JPL-Caltech; Mariner 10.
- Saturn reference photograph: https://esahubble.org/images/heic2312a/
  Credit: NASA, ESA, STScI, A. Simon (NASA-GSFC); 22 October 2023.
- Uranus reference photograph: https://esahubble.org/images/heic2113d/
  Credit: NASA, ESA, A. Simon (GSFC), M.H. Wong (UC Berkeley) and OPAL team; 25 October 2021.
- Neptune reference photograph: https://esahubble.org/images/heic2113e/
  Credit: NASA, ESA, A. Simon (GSFC), M.H. Wong (UC Berkeley) and OPAL team; 7 September 2021.
- ESA/Hubble imagery usage: https://esahubble.org/copyright/
- NASA imagery usage: https://science.nasa.gov/svs/svs-faq/
- Panda3D geometry and shader APIs: https://docs.panda3d.org/1.10/python/programming/internal-structures/procedural-generation/
  and https://docs.panda3d.org/1.10/python/programming/shaders/

The P key opens the cached original map or the separate reference photograph,
including the source credit. The outer planet photos are filter composites and
must not be treated as full 360-degree maps. Saturn, Uranus and Neptune have
scientific projected imagery in the Hubble OPAL archive
(https://archive.stsci.edu/hlsp/opal, DOI: 10.17909/T9G593); their direct
global-map import and handling of coverage gaps are not implemented yet.
Body texture placement uses an approximate longitude alignment. Mercury's
documented 180° E map center is corrected by half a texture width. Other
map projections and planetary longitude conventions are not yet calibrated
for scientific surface navigation.

Textures and photographs are optional downloads from the official files above. Local files
without a matching source record are explicitly marked as unverified, not
classified as NASA material. No unobserved surface is mislabeled as real
data. Procedural textures are deterministic and illustrative. The user
may still run the viewer without an internet connection.
