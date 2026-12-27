# Optical V9 data provenance

## NASA Exoplanet Archive

Snapshot retrieved 2026-12-27 UTC from the NASA Exoplanet Archive TAP service:
https://exoplanetarchive.ipac.caltech.edu/TAP/sync

Table pscomppars; ADQL below, format=csv. Exact response is bundled as
exoplanets_nasa.csv.gz (uncompressed SHA-256:
d056f0e605c18f96e33692310653cd760c283fa98b1c46bf1296687b92a16fea).
6,488 rows, one row per archive planet name. Original values and missing fields
are retained. The archive explicitly warns that composite parameter sets
may combine different sources and calculated values:

- https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html
- https://exoplanetarchive.ipac.caltech.edu/docs/pscp_about.html

    select pl_name,hostname,ra,dec,sy_dist,sy_disterr1,sy_pmra,sy_pmdec,st_radv,st_teff,st_rad,st_mass,sy_vmag,gaia_dr3_id,pl_orbsmax,pl_orbper,pl_orbpererr1,pl_orbeccen,pl_orbincl,pl_orblper,pl_tranmid,pl_orbtper,pl_rade,pl_bmasse,pl_eqt,disc_year,discoverymethod from pscomppars order by pl_name

Luhman 16 AB: the archive lists its brown-dwarf B component but supplied
no distance in the snapshot. Bedin et al. (2017), Table 6, provides the
barycentric astrometry, proper motion, parallax and mass ratio:
https://www.media.inaf.it/wp-content/uploads/2017/06/preprint_MEDIA-INAF.pdf
and https://exoplanetarchive.ipac.caltech.edu/overview/Luhman%2016 supplies
binary parameters. The barycentric radial velocity is not supplied by
this source and is omitted.

## Selected additional catalog objects

Coordinates are approximate ICRS/J2000 where available. Positions are
not exact current ephemerides. Model assumptions and missing values are
explicit in the source code and HUD. These are curated examples.

| Object | Astrometric / physical references |
| --- | --- |
| Sagittarius A* | [SIMBAD](https://simbad.u-strasbg.fr/simbad/sim-id?Ident=NAME+Sgr+A%2A), [NASA](https://science.nasa.gov/image-article/apod-2012-november-2-the-black-hole-in-the-milky-way/) |
| Cygnus X-1 | [SIMBAD system](https://simbad.u-strasbg.fr/simbad/sim-id?Ident=Cyg+X-1), [Miller-Jones et al.](https://doi.org/10.1126/science.abb3363) |
| RX J1856.5-3754 | [SIMBAD](https://simbad.harvard.edu/simbad/sim-id?Ident=RX+J1856.5-3754), [distance and timing](https://iopscience.iop.org/article/10.3847/1538-4357/ad452b) |
| Crab Pulsar | [ATNF timing values in Pitkin thesis, table 2.1](https://theses.gla.ac.uk/3558/1/2006pitkinphd.pdf#page=62), [NASA](https://science.nasa.gov/missions/hubble/the-crab-nebula/) |
| Vela Pulsar | [SIMBAD](https://simbad.harvard.edu/simbad/sim-id?Ident=PSR+J0835-4510), [VLBI distance and motions](https://inspirehep.net/files/aefed8f3cea8db4c31263f41f209ee09#page=3) |
| Sirius B | [Bond et al. binary period and orbit](https://doi.org/10.3847/1538-4357/aa6af8), [radius and temperature](https://doi.org/10.1086/305489) |
| Van Maanen 2 | [SIMBAD](https://simbad.harvard.edu/simbad/sim-id?Ident=Wolf+28), [compiled astrometry](https://en.wikipedia.org/wiki/Van_Maanen_2) |
| Alpha Centauri B | [binary orbital elements](https://doi.org/10.3847/1538-3881/aaa197) |
| WISE 0855-0714 | [SIMBAD](https://simbad.u-strasbg.fr/simbad/sim-id?Ident=WISEA+J085510.74-071442.5), [NASA](https://science.nasa.gov/universe/exoplanets/astronomers-find-water-clouds-in-cold-jupiter-like-object/) |
| Pleiades | [SIMBAD](https://simbad.cfa.harvard.edu/simbad/sim-id?Ident=M45), [NASA](https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-45/), [angular extent](https://messier.lamost.org/seds/seds.org/messier/en/m/m045.html) |
| M13 | [SIMBAD](https://simbad.u-strasbg.fr/simbad/sim-id?Ident=M+13), [NASA](https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-13/) |
| Crab Nebula | [SIMBAD](https://simbad.u-strasbg.fr/simbad/sim-id?Ident=M1), [NASA](https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-1/) |
| Cassiopeia A | [SIMBAD](https://simbad.u-strasbg.fr/simbad/sim-basic?Ident=Cas+A), [NASA](https://science.nasa.gov/asset/webb/cassiopeia-a-miri-image/) |
| HL Tau | [NASA JPL Circumstellar Disks](https://webdisks.jpl.nasa.gov/show.php?id=80&name=HL+Tau) |
| PDS 70 | [NASA JPL Circumstellar Disks](https://webdisks.jpl.nasa.gov/show.php?id=144), host distance from Exoplanet Archive |

All shaders, illustrative surfaces and supplemental populations are generated
locally by the simulator. No catalogue photographs are represented as
measured 3D densities or resolved exoplanet surfaces.


## Optical V9.1 cluster population model

- M13: [NASA Hubble, Glittering Metropolis](https://science.nasa.gov/missions/hubble/glittering-metropolis/)
  describes hundreds of thousands of stars in a cluster about 150 light-years
  across. [NASA M13](https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-13/)
  supplies 25,000 ly and apparent visual magnitude 5.8. The 300,000-star
  population, 70 ly truncation radius, 12 ly Plummer scale and population
  mixture are model choices. The scale is informed by the approximate
  projected half-light radius (1.69 arcmin in the [Harris catalogue](https://physics.mcmaster.ca/~harris/Databases.html)).
  The model's summed V magnitude is normalized to the NASA apparent
  magnitude at the adopted distance (approximately -8.62 absolute).
- M45: [Probing the Nature of Rotation in the Pleiades, Alpha Persei, and
  Hyades Clusters](https://doi.org/10.3847/1538-4357/ad2459) reports more
  than 1,000 member stars. Our illustrative 1,000-star population is
  normalized to the adopted integrated visual magnitude; it is not a
  membership cross-match with HYG or Gaia. Its modeled extent represents
  the central concentration, not the whole tidal region.

No individual modeled cluster star is claimed as a measured position.
