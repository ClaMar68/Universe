from pathlib import Path
from tempfile import TemporaryDirectory
from io import BytesIO, StringIO
from urllib.error import HTTPError
from urllib.parse import parse_qs
import ssl
from astropy.table import Table
from unittest import TestCase
from unittest.mock import patch
import csv

import numpy as np

from universe.astronomy.galaxy import (
    GalaxyModel, GALAXY_RADIUS_LY, SUN_RADIUS_LY, ICRS_TO_GALACTIC,
)
from universe.astronomy.stellar_catalog import (
    StarCatalog, SEED_STARS, GAIA_COLUMNS, GAIA_BATCHES, GAIA_SERVICES,
    gaia_star, download_gaia, gaia_query, _gaia_request, _gaia_ssl_context,
    _download_tap, _hats_file_records, _select_hats_partitions, _hats_partitions, _read_gaia_cache,
)
from universe.navigation.travel import LIGHT_YEAR_M


class GalaxyModelTests(TestCase):
    def test_scale_and_coordinates(self):
        model = GalaxyModel(count_scale=.05)
        np.testing.assert_allclose(ICRS_TO_GALACTIC @ ICRS_TO_GALACTIC.T, np.eye(3), atol=1e-9)
        self.assertAlmostEqual(np.linalg.norm(model.waypoint_m("galactic-center", 0))/LIGHT_YEAR_M,
                               SUN_RADIUS_LY, places=4)
        self.assertAlmostEqual(np.linalg.norm(model.waypoint_m("far-side-disk", 0))/LIGHT_YEAR_M,
                               SUN_RADIUS_LY+40000, places=4)
        self.assertLessEqual(np.linalg.norm(model.xyz_m/LIGHT_YEAR_M, axis=1).max(), GALAXY_RADIUS_LY+1e-6)

    def test_stellar_projection_changes_with_observer_position(self):
        from universe.rendering.galaxy_field import GalaxyField

        positions = np.array(((100., 100., 0.), (100., 0., 0.)))
        before, _, d_before = GalaxyField._project(positions, np.zeros(3), np.zeros(3), 1.)
        after, _, d_after = GalaxyField._project(positions, np.array((50., 0., 0.)), np.zeros(3), 1.)
        self.assertGreater(before[0, 0]/before[0, 1], after[0, 0]/after[0, 1])
        self.assertTrue(np.all(d_after < d_before))

    def test_model_star_brightness_changes_with_distance(self):
        from universe.rendering.galaxy_field import stellar_brightness, model_absolute_magnitude
        from universe.astronomy.stellar_catalog import PARSEC_M, SOLAR_RADIUS_M

        mag = model_absolute_magnitude(np.array((SOLAR_RADIUS_M,)), np.array((5772.,)))
        np.testing.assert_allclose(mag, (4.74,))
        values = stellar_brightness(mag, np.array((5., 10., 20., 100.))*PARSEC_M)
        self.assertGreater(values[0], values[1])
        self.assertGreater(values[1], values[2])
        self.assertGreater(values[2], values[3])
        self.assertEqual(values[3], 0.)

    def test_model_deterministic_and_moving_without_flight_speed(self):
        model = GalaxyModel(count_scale=.05)
        start = model.positions_m(9000)
        np.testing.assert_array_equal(start, GalaxyModel(count_scale=.05).positions_m(9000))
        after = model.positions_m(9000+1/86400)
        self.assertTrue(np.all(np.isfinite(after)))
        self.assertGreater(np.linalg.norm(after-start,axis=1).max(), 1000)
        self.assertLess(np.linalg.norm(after-start,axis=1).max(), 1e6)
        self.assertEqual(model.nearest(start[10],start),10)
        self.assertIn("simulated",model.name(10))
        self.assertEqual(len(GalaxyModel()),45000)


def sample_row(source_id="1234567890123456789"):
    return dict(source_id=source_id, ra="45", dec="12", parallax="10",
                pmra="13", pmdec="-15", radial_velocity="25",
                phot_g_mean_mag="8", teff_gspphot="5200", radius_gspphot="0.9", ref_epoch="2016")


class StarCatalogTests(TestCase):
    def test_seed_distance_and_velocity(self):
        with TemporaryDirectory() as tmp:
            catalog = StarCatalog(Path(tmp)/"absent.csv")
        self.assertEqual(len(catalog), len(SEED_STARS))
        i = catalog.find("Proxima")
        distance = np.linalg.norm(catalog.positions_m(9000)[i])/LIGHT_YEAR_M
        self.assertAlmostEqual(distance,4.24,places=1)
        p0 = catalog.positions_m(9000)[i]
        p1 = catalog.positions_m(9000+1/86400)[i]
        np.testing.assert_allclose(p1-p0,catalog.velocity_m_s[i],rtol=.0005,atol=15)
        self.assertEqual(catalog.nearest(p0,catalog.positions_m(9000)),i)

    def test_gaia_epoch_and_optional_estimates(self):
        row = sample_row()
        star = gaia_star(row)
        self.assertEqual(star.name,"Gaia DR3 1234567890123456789")
        self.assertFalse(star.model_radius)
        row["radius_gspphot"] = ""
        row["teff_gspphot"] = ""
        star = gaia_star(row)
        self.assertTrue(star.model_radius)
        self.assertEqual(star.radius_solar,1)
        row["parallax"] = "-1"
        self.assertIsNone(gaia_star(row))

    def test_cache_name_id_precision_and_epoch(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"gaia.csv"
            with path.open("w",newline="",encoding="utf-8") as file:
                writer = csv.DictWriter(file,fieldnames=GAIA_COLUMNS)
                writer.writeheader()
                writer.writerow(sample_row())
                writer.writerow(sample_row())
            catalog = StarCatalog(path)
            index = catalog.find("1234567890123456789")
            self.assertEqual(len(catalog),len(SEED_STARS)+1)
            self.assertIsNotNone(index)
            np.testing.assert_allclose(catalog.positions_m(16*365.25)[index],
                                        catalog.reference_m[index],rtol=1e-13)

    def test_download_filters_deduplicates_and_preserves_old_cache_on_failure(self):
        row = sample_row()
        invalid = dict(sample_row("3"), radial_velocity="")
        def response(request, timeout, context):
            self.assertEqual(timeout, 90)
            parameters = parse_qs(request.data.decode("ascii"))
            self.assertEqual(parameters["FORMAT"], ["votable"])
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)
            self.assertIn("parallax_over_error >= 10", parameters["QUERY"][0])
            return csv_response([row, row, invalid])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"catalog.csv"
            with patch("universe.astronomy.stellar_catalog.urlopen", side_effect=response):
                self.assertEqual(_download_tap(path, _read_gaia_cache(path)), 0)
            original = path.read_bytes()
            self.assertEqual(len(StarCatalog(path)), len(SEED_STARS)+1)
            with patch("universe.astronomy.stellar_catalog.urlopen", side_effect=TimeoutError("offline")) as call:
                self.assertEqual(_download_tap(path, _read_gaia_cache(path)), 1)
            self.assertEqual(call.call_count, len(GAIA_SERVICES))
            self.assertEqual(path.read_bytes(), original)

    def test_http_500_uses_vizier_mirror_and_keeps_source_id_exact(self):
        row = sample_row()
        del row["ref_epoch"]
        del row["radius_gspphot"]
        attempted = []
        def response(request, timeout, context):
            attempted.append(request.full_url)
            if request.full_url == GAIA_SERVICES[0][1]:
                raise HTTPError(request.full_url, 500, "Internal Server Error", None, None)
            query = parse_qs(request.data.decode("ascii"))["QUERY"][0]
            self.assertIn('FROM "I/355/gaiadr3"', query)
            self.assertIn('"Plx" >= 10 * "e_Plx"', query)
            self.assertIn('"RV" IS NOT NULL', query)
            return csv_response([row])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"catalog.csv"
            with patch("universe.astronomy.stellar_catalog.GAIA_SERVICES", (GAIA_SERVICES[0], GAIA_SERVICES[4])), \
                 patch("universe.astronomy.stellar_catalog.urlopen", side_effect=response):
                self.assertEqual(_download_tap(path, _read_gaia_cache(path)), 0)
            self.assertEqual(attempted, [GAIA_SERVICES[0][1]] + [GAIA_SERVICES[4][1]]*len(GAIA_BATCHES))
            catalog = StarCatalog(path)
            star = catalog.stars[catalog.find(row["source_id"])]
            self.assertEqual(star.epoch, 2016)
            self.assertTrue(star.model_radius)
            self.assertEqual(star.temperature_k, 5200)

    def test_partial_download_is_saved_and_later_merge_retains_previous_measurements(self):
        original = sample_row()
        extra = sample_row("1234567890123456790")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"catalog.csv"
            with patch("universe.astronomy.stellar_catalog.urlopen",
                       side_effect=[csv_response([original])]+[TimeoutError("offline")]*len(GAIA_SERVICES)):
                self.assertEqual(_download_tap(path, _read_gaia_cache(path)), 1)
            self.assertEqual(len(StarCatalog(path)), len(SEED_STARS)+1)
            newer = dict(original, radius_gspphot="", teff_gspphot="")
            with patch("universe.astronomy.stellar_catalog.urlopen",
                       side_effect=lambda *a, **k: csv_response([newer, extra])):
                self.assertEqual(_download_tap(path, _read_gaia_cache(path)), 0)
            catalog = StarCatalog(path)
            self.assertEqual(len(catalog), len(SEED_STARS)+2)
            star = catalog.stars[catalog.find(original["source_id"])]
            self.assertEqual(star.radius_solar, .9)
            self.assertEqual(star.temperature_k, 5200)

    def test_html_or_error_payload_is_not_saved(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"catalog.csv"
            with patch("universe.astronomy.stellar_catalog.urlopen",
                       side_effect=lambda *a, **k: BytesIO(b"<html>error</html>")):
                self.assertEqual(_download_tap(path, _read_gaia_cache(path)), 1)
            self.assertFalse(path.exists())

    def test_queries_are_limited_and_use_quality_conditions(self):
        self.assertEqual(sum(batch[0] for batch in GAIA_BATCHES), 45000)
        for batch in GAIA_BATCHES:
            self.assertLessEqual(batch[0], 2500)
            self.assertNotIn("radius_gspphot", gaia_query(batch))
            self.assertNotIn("ORDER BY", gaia_query(batch))
            self.assertIn(f"source_id >= {batch[2] * 2**59}", gaia_query(batch))
            self.assertIn("parallax_over_error >= 10", gaia_query(batch))
            self.assertIn('"e_Plx" > 0', gaia_query(batch, "vizier"))

    def test_gavo_votable_preserves_64_bit_ids_and_epoch(self):
        row = sample_row()
        for key in ("teff_gspphot", "radius_gspphot", "ref_epoch"):
            del row[key]
        table = Table({k: [int(v) if k == "source_id" else float(v)] for k, v in row.items()})
        buffer = BytesIO()
        table.write(buffer, format="votable")
        with patch("universe.astronomy.stellar_catalog.urlopen", return_value=BytesIO(buffer.getvalue())):
            records = _gaia_request(GAIA_SERVICES[1], GAIA_BATCHES[0])
        self.assertIn(row["source_id"], records)
        self.assertEqual(records[row["source_id"]]["ref_epoch"], "2016.0")
        self.assertEqual(records[row["source_id"]]["radius_gspphot"], "")
        self.assertIn("FROM gaia.dr3lite", gaia_query(GAIA_BATCHES[0], "gavo"))
        self.assertIn("FROM gaia_dr3.gaia_source", gaia_query(GAIA_BATCHES[0], "noirlab"))

    def test_http_400_carries_server_diagnostic(self):
        payload = b'<VOTABLE><RESOURCE><INFO name="QUERY_STATUS" value="ERROR">Unknown column</INFO></RESOURCE></VOTABLE>'
        error = HTTPError(GAIA_SERVICES[0][1], 400, "Bad Request", None, BytesIO(payload))
        with patch("universe.astronomy.stellar_catalog.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 400 Bad Request: Unknown column"):
                _gaia_request(GAIA_SERVICES[0], GAIA_BATCHES[0])

    def test_ssl_verification_remains_enabled(self):
        context = _gaia_ssl_context()
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)

    def test_hats_parquet_reads_measured_rows_and_retains_exact_id(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        from pyarrow.fs import LocalFileSystem
        def observed(sid, parallax, gmag, radial, snr):
            return dict(source_id=sid, ra=45., dec=12., parallax=parallax,
                        pmra=13., pmdec=-15., radial_velocity=radial,
                        phot_g_mean_mag=gmag, parallax_over_error=snr, teff_gspphot=5200.)
        rows = [
            observed(1234567890123456789, 10., 8., 25., 100.),
            observed(1234567890123456790, 1., 8., 15., 30.),
            observed(1234567890123456791, 10., 8., None, 100.),
            observed(1234567890123456792, 10., 8., 25., 5.),
            observed(1234567890123456793, 1., 12., 25., 100.),
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.parquet"
            pq.write_table(pa.Table.from_pylist(rows), path)
            results = _hats_file_records(LocalFileSystem(), str(path))
        self.assertEqual(set(results), {"1234567890123456789", "1234567890123456790"})
        self.assertEqual(results["1234567890123456789"]["ref_epoch"], "2016.0")
        self.assertEqual(results["1234567890123456789"]["radius_gspphot"], "")

    def test_hats_selects_across_all_sky_faces(self):
        partitions = [(2, pixel) for pixel in range(192)]
        chosen = _select_hats_partitions(partitions)
        self.assertEqual(len(chosen), 36)
        self.assertEqual(len(set(chosen)), 36)
        self.assertEqual({pixel//16 for _, pixel in chosen}, set(range(12)))
        self.assertEqual({pixel//16 for _, pixel in chosen[:12]}, set(range(12)))

    def test_hats_path_first_and_tap_only_on_no_result(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"catalog.csv"
            with patch("universe.astronomy.stellar_catalog._download_hats", return_value=0) as hats, \
                 patch("universe.astronomy.stellar_catalog._download_tap") as tap:
                self.assertEqual(download_gaia(path), 0)
                hats.assert_called_once()
                tap.assert_not_called()
            with patch("universe.astronomy.stellar_catalog._download_hats", return_value=None), \
                 patch("universe.astronomy.stellar_catalog._download_tap", return_value=1) as tap:
                self.assertEqual(download_gaia(path), 1)
                tap.assert_called_once()

    def test_cli_reports_incomplete_download(self):
        from universe.__main__ import main
        with patch("universe.astronomy.stellar_catalog.download_gaia", return_value=1):
            with self.assertRaises(SystemExit) as error:
                main(["--download-stars"])
            self.assertEqual(error.exception.code, 1)


def csv_response(rows):
    data = StringIO()
    writer = csv.DictWriter(data, fieldnames=tuple(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return BytesIO(data.getvalue().encode("utf-8"))

