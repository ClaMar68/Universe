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
)
