# Optical V13 international scientific sources

## Source and integration status

| Origin | Archive or published research | Integration |
|---|---|---|
| USA | [JPL DE440s](https://ssd.jpl.nasa.gov/announcements/an20210412a.html) | Optional verified SPK primary heliocentric/SSB solar system state source; approximate centers for planetary systems. |
| Russia | [IAA RAS EPM2021](https://iaaras.ru/en/dept/ephemeris/epm/2021/) | Original type-20 SPICE kernel; geometric position and velocity comparison against JPL and INPOP. |
| France | [IMCCE INPOP21a](https://ftp.imcce.fr/pub/ephem/planets/inpop21a/) | Original TDB SPICE kernel; same comparison. |
| France | [Exoplanet.eu](https://exoplanet.eu/catalog/) | Unique planet-name matches against the existing NASA archive. Common reported period, semimajor axis and eccentricity shown side-by-side. |
| China | [LAMOST phase-I quasar catalogue](https://nadc.china-vo.org/res/r100036/) | Original FITS; 256 bundled / up to 1,024 locally imported information-only entries. |
| China | [LAMOST J0606+2132](https://doi.org/10.3847/1538-4357/ad9273), [LAMOST HVS1](https://doi.org/10.1088/2041-8205/785/2/L23) | Published object information; candidate companion and uncertain stellar distance, no invented 3D target. |
| China / France | [Tianwen-1 MoRIC](https://doi.org/10.12350/CLPDS.GRAS.TW1.MoRIC-DOM_076_Global.vA), [CDS HiPS](https://alasky.cds.unistra.fr/Planets/CDS_P_Mars_Tianwen1-MoRIC/properties) | Local historical Mars surface mosaic, reprojected from HiPS Allsky; NASA Viking remains fallback. |
| Japan | [Hayabusa2 Ryugu shape archive](https://data.darts.isas.jaxa.jp/pub/hayabusa2/paper/Watanabe_2019/), [Watanabe et al. 2019](https://doi.org/10.1126/science.aav8032) | Original OBJ validated locally; measured mesh extents, vertex/triangle count shown in object information. No current navigable orbit or rendered Ryugu model yet. |
| India / USA | [Chandrayaan-1](https://www.isro.gov.in/Chandrayaan-1_science.html), [M3](https://science.nasa.gov/mission/chandrayaan-1/) | Published spectroscopic lunar mineral hydration result in Moon info, not a visible-light texture. |
| India | [Chandrayaan-2 PDS4 release](https://www.isro.gov.in/CHANDRAAYAN.html), [ISSDC PRADAN](https://pradan.issdc.gov.in/ch2/) | Reference only; DEM and mineralogical images not yet imported. |
| India | [AstroSat UVIT data archive](https://www.issdc.gov.in/AS1_Data_Download.html) | Reference only; UV/X-ray detections must not be added as naked-eye light. |
| Japan / ESA | [AKARI infrared point source catalogue](https://darts.isas.jaxa.jp/en/datasets/darts%3Aakari-irc-catalogue-allsky-pointsource-1.0) | Reference only; no infrared brightness rendered as visible light. |
| Europe / international | [Gaia archive](https://gea.esac.esa.int/archive/), [SIMBAD](https://simbad.cds.unistra.fr/simbad/) | Existing astrometry and object identification sources retained. |
| International | [ALMA science archive](https://almascience.eso.org/aq/) | Reference only; radio/millimeter data require a distinct instrument response. |

## Validation and limitations

Run `python -m universe --download-international` from the repository root.
Downloads are optional, about 244 MB at tested snapshot sizes, with an additional
22 MB extracted INPOP kernel and derived assets/reports. No runtime network
or hosting service is needed. A source receipt records the URL, SHA-256,
byte counts and local retrieval timestamp. This detects subsequent corruption;
it does not certify publication authenticity or independent measurement.
Incomplete/invalid downloads do not replace an existing valid copy.

The three SPK kernels are loaded separately in SPICE; each geometric state
is requested in J2000, solar-system barycentric origin, with TDB computed
from UTC. NAIF IDs are aligned: Sun 10, Earth 399, Moon 301, EMB 3, Mercury
1, Venus 2 and planetary system barycenters 4–9. The difference in the Sun's
position is subtracted for the heliocentric comparison, rather than confusing
different center-of-mass estimates with a body-center offset. No averaging of
models, no claim of independent measurements, and no inferred error ellipse.
At 2026-12-27 12:00 UTC, the maximum pairwise heliocentric position spreads
were about 0.355 km (Earth), 5.453 km (Saturn system barycenter), 9,259.2 km
(Neptune system barycenter). This is a single-epoch model comparison, not
an uncertainty guarantee or a general navigation error. Planet centers and
satellite orbits remain approximate where center ephemerides are unavailable.
DE440s is the optional primary source, not a blend; outside its coverage
or if evaluation fails the existing approximate model is used with provenance.

Exoplanet.eu is not a second list of flight targets. In the tested snapshot,
4,965 of the 6,488 NASA rows matched a unique confirmed Exoplanet.eu name,
and 4,957 had one or more comparable fields. Numeric comparisons use identical
published units; missing quantities are not zero-filled. Radius and mass
are not compared here (catalogue units/definitions differ). Unmatched names
are retained from NASA; similarly named or ambiguous records are not merged
by sky proximity or host. The catalogues can cite the same measurements.

LAMOST source: [dataset DOI 10.12149/100036](https://doi.org/10.12149/100036)
and [NADC download page](https://nadc.china-vo.org/data/article/20190107155838),
CC BY 4.0. Original downloaded catalogue SHA-256:
`6d331d85558972b31100b0b5d8d1e5107f13ea583b9288a7d140566055f60d5a`.
The original has 42,567 rows. Filtering for unflagged positive spectroscopic
redshift, finite coordinates, and positive S/N, then selecting the best S/N
per normalized catalogue designation (with or without J prefix) resulted in 30,218 unique rows. An approximately
sky-distributed 15-degree-cell round-robin sample of 256 (bundled) or
1,024 (after download) is used for the user interface. The full FITS remains
locally accessible. No cosmological redshift is interpreted as an exact
present-day 3D position. This is not a complete quasar catalogue or
cross-identification against all astronomical surveys.

The Tianwen-1 map is derived from the CDS HiPS Allsky level 3 (64 px tiles);
the 2048 x 1024 equirectangular texture does not add actual spatial detail.
A few transparent pixels are filled from their nearest valid pixel, noted
in the receipt. The source credit is preserved: Tianwen-1 MoRIC / CLPDS,
NAOC/GRAS, Chinese Academy of Sciences; Liu et al. (2024),
[doi:10.1016/j.scib.2024.04.045](https://doi.org/10.1016/j.scib.2024.04.045);
CDS HiPS ODbL-1.0. Original and derived texture stay in local ignored data/
rather than being redistributed with the repository.

Ryugu: the 49k polygon model from JAXA DARTS contains 25,350 vertices and
49,152 triangular faces. The derived axis-aligned spans are about
1,018.6 x 1,019.2 x 964.3 m. These are body-fixed mesh measurements, not
a bounding sphere diameter or orbit. Only derived facts are bundled; the
original model remains in local ignored data/. Chandrayaan observations are
a published research reference, not a new local global topography dataset.

Do not turn infrared, ultraviolet, X-ray or false-color survey images into
visible light in the window. Future imports must distinguish measured
quantities, inferred results, modeled appearance and unknowns. The
web version remains out of scope.

One cross-identification was verified against the established 3C 48 entry:
LAMOST J013741.30+330935.0 is approximately 0.13 arcseconds from its
published position and has a compatible redshift (0.36835 vs about 0.3702).
Its observations and source are attached to the existing 3C 48 information
card rather than making a second object. Sample counts refer to
observations before this cross-catalogue merge. A universal cross-match
against all astronomical catalogues has not been performed.


## Windows HTTPS certificate verification (V13.1)

The international downloader uses a scoped Truststore TLS context with the
native system trust store (Windows CryptoAPI on Windows) and certifi's
public CA bundle, as used by modern pip. Certificate and hostname
verification are mandatory, TLS below 1.2 is refused, and HTTPS redirects
cannot downgrade to HTTP. No global SSL configuration or Windows certificate
stores are modified. A verification failure stops only the affected archive.
Run the same download command again after upgrading dependencies; checksum-
verified local archives are reused. If verification still fails, inspect the
system clock, network certificate-chain access and the archive's HTTPS
configuration; never switch off certificate validation.

Sources: [Truststore](https://truststore.readthedocs.io/en/stable/) and
[pip HTTPS certificate verification](https://pip.pypa.io/en/stable/topics/https-certificates/).
