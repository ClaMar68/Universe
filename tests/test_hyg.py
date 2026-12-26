import numpy as np

from universe.astronomy.stellar_catalog import HYG_PATH, HYG_SOURCE, SEED_STARS, StarCatalog, hyg_star, read_hyg
from universe.rendering.optics import EXPOSURE_MODES, WIDE_FIELD_MAGNITUDE


def sample_hyg(**changes):
    row = dict(id="777", hip="12345", proper="Sample", ra="6", dec="4",
               dist="20", pmra="15", pmdec="-13", rv="", mag="6.4",
               ci="0.65", lum="1")
    row.update(changes)
    return row


def test_hyg_units_velocity_and_aliases():
    star, aliases = hyg_star(sample_hyg())
    assert star.ra_deg == 90.
    assert star.parallax_mas == 50.
    assert star.pmra_mas_year == 15.
    assert star.radial_km_s == 0.
    assert star.source == HYG_SOURCE
    assert star.model_radius
    assert "hip 12345" in aliases
    state, velocity = star.state()
    assert np.linalg.norm(velocity) > 0.
    assert hyg_star(sample_hyg(dist="100000")) is None
    assert hyg_star(sample_hyg(mag="9.01")) is None


def test_bundled_data_is_full_sky_not_a_few_tiles():
    records = read_hyg(HYG_PATH)
    assert len(records) == 78163
    ra = np.deg2rad([s.ra_deg for s, _ in records])
    dec = np.sin(np.deg2rad([s.dec_deg for s, _ in records]))
    counts, _, _ = np.histogram2d(ra, dec, bins=(12, 6), range=((0, 2*np.pi), (-1, 1)))
    assert np.min(counts) > 100
    assert EXPOSURE_MODES[1][1] == WIDE_FIELD_MAGNITUDE == 9.


def test_hyg_merge_preserves_seeds_and_preferred_astrometry(tmp_path):
    catalog = StarCatalog(tmp_path/"absent.csv")
    star = SEED_STARS[0]
    duplicate = hyg_star(sample_hyg(proper=star.name, ra=str(star.ra_deg/15),
                                   dec=str(star.dec_deg), dist=str(1000/star.parallax_mas)))
    new = hyg_star(sample_hyg(id="778", hip="12346", proper="Sample other"))
    catalog._merge_hyg([duplicate, new])
    assert len(catalog) == len(SEED_STARS)+1
    assert catalog.stars[0] == star
    assert catalog.find("HIP 12345") == 0
    assert catalog.find("HIP 12346") == len(SEED_STARS)
    assert catalog.hyg_count == 1


def test_gaia_crossmatch_retains_source_identifier(tmp_path):
    import csv
    from universe.astronomy.stellar_catalog import GAIA_COLUMNS

    path = tmp_path/"gaia.csv"
    row = dict(source_id="1234567890", ra="90", dec="4", parallax="50",
               pmra="15", pmdec="-13", radial_velocity="2", phot_g_mean_mag="6.4",
               teff_gspphot="5600", radius_gspphot="1", ref_epoch="2000")
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=GAIA_COLUMNS)
        writer.writeheader()
        writer.writerow(row)
    catalog = StarCatalog(path)
    index = catalog.find("1234567890")
    catalog._merge_hyg([hyg_star(sample_hyg())])
    assert catalog.find("HIP 12345") == index
    assert catalog.find("Sample") == index
    assert catalog.stars[index].name == "Gaia DR3 1234567890"
    assert catalog.hyg_count == 0

