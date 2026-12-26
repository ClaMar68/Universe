# Universe: phase 4 — interstellar and galactic navigation

## Reference frames and epochs

The vehicle remains in the existing barycentric ICRS-aligned frame, in SI
metres. A source at given right ascension and declination, positive
parallax, proper motion components (including cos(dec) in pmra) and
radial velocity is converted to a Cartesian reference position and
velocity. Linear motion is applied from the source reference epoch to
the current TDB epoch. The catalog positions are relative to the Solar
System barycentric frame; real-time ship speed is independent of them.
The linear model does not reconstruct stellar binary orbits, perspective
light travel time, or long-term Galactic accelerations.

The illustrative galaxy model has a Galactocentric origin with a disk
radius of 50,000 ly and a solar distance of 26,000 ly. It uses the IAU
ICRS/Galactic orientation, a flat approximate rotation velocity of
220 km/s outside an inner regularization radius, and differential
rotation of the generated sample and solar reference position. Samples
have a reproducible seed, radially declining density, approximate spiral
overdensities, an elongated bulge/bar and a sparse halo. This is
illustrative geometry, not a fit to measured stellar densities.
The model is stored independently of the observed catalogue.

## Rendering and navigation

Resolved stellar photospheres use illustrative colored textures on
spheres at approximate stellar radii. Distant stars are point-rendered
in separate catalogue and synthetic buffers. The latter is not a
photometric reconstruction; color and brightness are illustrative.
The coordinate origin continues to be locally rebased for numerical
precision, and render depth limits do not modify physical positions.

Y opens an orbital inspection of the galaxy around the Galactic center
without moving or stopping the ship. Its camera zoom and orientation
are independent of the normal camera. J selects named or Gaia-identified
catalogue targets; K and I select nearest observed and model stars.
U and the far-side disk selection are approximate waypoints. The
autopilot travels toward the current position of a selected source;
it never changes the astronomical clock. The local radar remains
heading-relative and the larger map switches to the Galactic projection
when its range exceeds the Oort cloud scale.

## Data

The eight seed astrometry records are sourced individually, largely
from the SIMBAD astronomical database (CDS). The precise source
URLs are in the seed records. Photosphere parameters are representative
and the seed motions are approximations.

The Gaia DR3 downloader queries public TAP services (GAVO, NOIRLab,
ARI Heidelberg, CDS VizieR, and ESA) in five smaller distance/brightness batches, trying
another service on request or data failure. It only admits sources with
finite six-dimensional astrometric input and positive high-SNR parallax.
The CSV cache is atomically updated after each successful batch and
merged by exact source ID. If every service fails, the importer stops
and retains earlier results; it reports an incomplete download via
exit status 1. TAP VOTable responses preserve integer source identifiers,
provide server diagnostic messages, and are retrieved with verified TLS.
GAVO and VizieR have equivalent core astrometry at epoch 2016.0;
their imports leave unavailable physical values blank. The optional GitHub Actions catalog workflow provides a downloadable CSV
artifact for users whose local network cannot reach the sources. No missing radial
or transverse velocities are fabricated. Missing radius and temperature
are illustrative defaults; all close views are approximate.

- NASA Milky Way dimensions and solar location:
  https://imagine.gsfc.nasa.gov/science/featured_science/milkyway/
- GAVO Gaia DR3 lite: https://dc.g-vo.org/tableinfo/gaia.dr3lite
- NOIRLab Gaia DR3: https://datalab.noirlab.edu/data-explorer?showTable=gaia_dr3.gaia_source
- ARI Heidelberg Gaia DR3 TAP: https://gaia.ari.uni-heidelberg.de/dr3_tap.html
- CDS VizieR Gaia DR3 catalogue: https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=I/355
- ESA Gaia archive: https://gea.esac.esa.int/archive/
- Gaia DR3 data model (ICRS, reference epoch and proper motion):
  https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html
- SIMBAD astronomical database: https://simbad.cds.unistra.fr/simbad/
