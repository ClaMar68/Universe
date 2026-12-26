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
photometric reconstruction; color and brightness are illustrative. In ship
view the synthetic stars use a bolometric luminosity proxy from radius and
temperature and inverse-square distance, compressed for display with a
fade to zero at limiting magnitude 9.0 (wide field), 14.5 (deep camera)
or 6.5 (approximate naked-eye exposure), cycled with Z.
The default wide-field mode matches the bundled HYG bright-star coverage.
HYG adds catalogued J2000 positions, distances and available proper motions
from its Hipparcos/Yale/Gliese compilation. Missing velocities and estimated
stellar properties are not measurements. Approximate angular and distance
cross-matches preserve the original Gaia and seed astrometry.
The nearest optically visible catalogue stars can be labelled with their
true distance. The galaxy overview retains illustrative brightness.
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

The primary Gaia DR3 ingestion route reads spatial HATS Parquet
partitions from the public STScI/MAST S3 collection, with anonymous
read-only access. It projects only needed columns, filters measured
astrometry, and samples up to 36 partitions distributed across the
twelve base HEALPix faces. The local sample is at most 45,000 rows per
run but may be smaller. No TAP service is needed unless the file
collection is unavailable.

TAP fallback uses disjoint source-ID sky regions and smaller limits,
without a global sort. The official main Gaia source table includes
effective temperature but not `radius_gspphot`, which is in the
astrophysical parameters table. Radius is left blank if unavailable.
All paths require measured finite six-dimensional astrometry and
positive high-SNR parallax. The CSV cache is atomically updated after
each valid partition or successful query; exact source IDs are preserved.
Missing radius and temperature are model estimates, not measured data.
A GitHub Actions workflow can do the projected Parquet reads and
publish a ZIP containing the final or partial local CSV.

- NASA Milky Way dimensions and solar location:
  https://imagine.gsfc.nasa.gov/science/featured_science/milkyway/
- GAVO Gaia DR3 lite: https://dc.g-vo.org/tableinfo/gaia.dr3lite
- NOIRLab Gaia DR3: https://datalab.noirlab.edu/data-explorer?showTable=gaia_dr3.gaia_source
- STScI/MAST Gaia DR3 HATS: https://registry.opendata.aws/mast-gaia-dr3/
- Gaia DR3 astrophysical parameters: https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_astrophysical_parameter_tables/ssec_dm_astrophysical_parameters.html
- ARI Heidelberg Gaia DR3 TAP: https://gaia.ari.uni-heidelberg.de/dr3_tap.html
- CDS VizieR Gaia DR3 catalogue: https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=I/355
- ESA Gaia archive: https://gea.esac.esa.int/archive/
- Gaia DR3 data model (ICRS, reference epoch and proper motion):
  https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html
- SIMBAD astronomical database: https://simbad.cds.unistra.fr/simbad/
