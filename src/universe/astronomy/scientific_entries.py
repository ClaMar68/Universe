from dataclasses import dataclass


@dataclass(frozen=True)
class ScientificEntry:
    name: str
    category: str
    status: str
    description: str
    facts: tuple[str, ...]
    sources: tuple[str, ...]
    aliases: tuple[str, ...] = ()


SCIENTIFIC_ENTRIES = (
    ScientificEntry("3C 273", "Quasars", "OBSERVED | COSMOLOGICAL",
        "Active galactic nucleus powered by accretion onto a supermassive black hole.",
        ("ICRS (J2000): 12h 29m 06.7s / +02d 03m 09s",
         "Observed redshift: z ~ 0.158",
         "Extragalactic: no current 3D position in the local model."),
        ("https://science.nasa.gov/asset/hubble/quasar-3c-273-2/",
         "https://simbad.cds.unistra.fr/simbad/sim-id?Ident=3C+273"), ("3C273",)),
    ScientificEntry("3C 48", "Quasars", "OBSERVED | COSMOLOGICAL",
        "Radio-bright quasar; its spectrum reveals cosmological redshift.",
        ("ICRS (J2000): 01h 37m 41.3s / +33d 09m 35s",
         "Observed redshift: z = 0.3702 +/- 0.0004",
         "Extragalactic: no current 3D position in the local model."),
        ("https://simbad.cds.unistra.fr/simbad/sim-basic?Ident=3C+48",), ("3C48",)),
    ScientificEntry("Planet Nine", "Candidates", "HYPOTHESIS | UNCONFIRMED",
        "Proposed explanation for orbital clustering of distant trans-Neptunian objects. Selection effects and other explanations remain possible.",
        ("Possible region: distant outer Solar System beyond Neptune",
         "Brown & Batygin (2021) model: a = 380 (+140/-80) AU",
         "Hypothetical mass: 6.2 (+2.2/-1.3) Earth masses",
         "No confirmed object or current position; no marker."),
        ("https://arxiv.org/abs/2108.09868",
         "https://science.nasa.gov/solar-system/planet-x/"), ("Planet X", "P9")),
    ScientificEntry("LAMOST J0606+2132", "Candidates", "OBSERVED BINARY | COMPANION CANDIDATE",
        "Chinese LAMOST observations indicate an unseen compact companion. It may be a massive white dwarf or a neutron star.",
        ("Gaia DR3 source: 3423365496448406272",
         "Sky designation: approximately RA 06h06m / Dec +21d32m",
         "Reported distance: 1589 (+44/-39) pc | period: 2.77 d",
         "Companion mass estimate: 1.34 (+0.35/-0.40) solar masses",
         "No separate companion position or verified orbit in the simulator."),
        ("https://doi.org/10.3847/1538-4357/ad9273",), ("J0606+2132",)),
    ScientificEntry("LAMOST HVS1", "Other observations", "OBSERVED | DISTANCE ESTIMATE",
        "High-velocity star discovered in the Chinese LAMOST spectroscopic survey; the original spectroscopic distance is uncertain.",
        ("Published J2000 RA/Dec: 138.027199 / +9.272725 deg",
         "Discovery estimate: 13.4 +/- 2.2 kpc",
         "Heliocentric radial velocity: 620 +/- 10 km/s",
         "Information only; no precise reconstructed 3D trajectory."),
        ("https://doi.org/10.1088/2041-8205/785/2/L23",
         "https://doi.org/10.3847/1538-4357/ab05c8"), ("HVS1",)),
)
