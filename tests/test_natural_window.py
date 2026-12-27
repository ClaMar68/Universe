import pytest
import numpy as np
from universe.astronomy.comet_ephemerides import interpolate_position, load_ephemerides
from universe.astronomy.known_comets import KNOWN_COMETS, J2000, comet_from_sbdb
from universe.astronomy.minor_population import MinorPopulation
from universe.astronomy.nebulae import ORION, extinction_magnitudes, volume_path_lengths
from universe.navigation.travel import ASTRONOMICAL_UNIT_M as AU
from universe.rendering.optics import (
    EyeAdaptation, EYE_MAGNITUDE, EXPOSURE_MODES, field_illuminance,
    solar_irradiance_relative, display_brightness,
)
from universe.rendering.scene_math import ViewState
from universe.rendering.texture_catalog import asset_path, asset_source, recorded_source, valid_texture


def test_window_has_no_labels_and_no_instrument_exposure_by_default():
    assert not ViewState().labels
    assert EXPOSURE_MODES[0][1] == EYE_MAGNITUDE


def test_solar_irradiance_and_eye_adaptation():
    np.testing.assert_allclose(solar_irradiance_relative(np.array([AU, 2*AU, 10*AU])), [1., .25, .01])
    offsets = np.array([[AU, 0., 0.]])
    front = field_illuminance(offsets, [-26.74], [1.,0.,0.], 30.)
    back = field_illuminance(offsets, [-26.74], [-1.,0.,0.], 30.)
    assert front > 10000 and back == 0.
    eye = EyeAdaptation()
    dark = eye.update(front, 1.)
    assert dark < 0.
    assert display_brightness(np.array([4.]), dark)[0] == 0.
    recovered = eye.update(back, 60.)
    assert dark < recovered < EYE_MAGNITUDE


def test_known_comets_are_named_distinct_and_on_orbits():
    population = MinorPopulation(count_scale=.001, known_comets=KNOWN_COMETS)
    assert len(population.known) == 4
    for index, comet in population.known.items():
        assert population.name(index) == comet.name
        perihelion = population.positions_m(comet.perihelion_jd-J2000)[index]
        np.testing.assert_allclose(np.linalg.norm(perihelion)/AU, comet.a*(1.-comet.e), rtol=1e-8)
        assert asset_source(comet.key, "photo") is not None
    assert population.known[next(iter(population.known))].inc > 90.


def test_sbdb_overrides_historical_elements_and_validates_identity():
    elements = {"q": ".58", "e": ".967", "i": "162", "om": "59", "w": "112", "tp": "2460000.5"}
    fixture = {"object":{"des":"1P"}, "orbit":{"epoch":"2460000.5",
        "elements":[{"name": k, "value": v} for k,v in elements.items()]}}
    comet = comet_from_sbdb(KNOWN_COMETS[0], fixture)
    assert comet.epoch_jd == 2460000.5
    assert comet.estimate.startswith("JPL SBDB")
    with np.testing.assert_raises(ValueError):
        comet_from_sbdb(KNOWN_COMETS[1], fixture)


def test_nebula_extinction_is_spatial_and_does_not_dim_foreground_stars():
    center = ORION.center_m
    direction = center/np.linalg.norm(center)
    radius = ORION.radius_m
    eye = np.zeros(3)
    rays = np.array([center-direction*2*radius, center+direction*2*radius, -center])
    np.testing.assert_allclose(volume_path_lengths(eye, rays), [0.,2.,0.], atol=1e-7)
    np.testing.assert_allclose(extinction_magnitudes(eye, rays), [0.,1.086,0.], atol=1e-7)
    interior = volume_path_lengths(center, np.array([direction*2*radius]))
    np.testing.assert_allclose(interior, [1.])


def test_bundled_horizons_coordinates_used_with_actual_epoch(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    model = MinorPopulation(count_scale=.001)
    assert len(model.ephemerides) == 4
    for index, comet in model.known.items():
        table = model.ephemerides[comet.key]
        t = table[len(table)//2,0]
        np.testing.assert_allclose(model.positions_m(t)[index], table[len(table)//2,1:4], atol=1e-3)
        assert model.orbit_detail(index,t).startswith("JPL Horizons")
        assert "approximation" in model.orbit_detail(index,table[-1,0]+1)
        src = asset_source(comet.key, "photo")
        path = asset_path(src)
        assert valid_texture(path, photo=True)
        assert recorded_source(src,path)


def test_hermite_interpolation_respects_position_and_velocity():
    rows = np.array([[0.,0.,0.,0.,1.,0.,0.], [1.,86400.,0.,0.,1.,0.,0.]])
    np.testing.assert_allclose(interpolate_position(rows,.5), [43200.,0.,0.])
    assert interpolate_position(rows,-1.) is None


def test_orion_cluster_is_local_deterministic_and_explicitly_simulated():
    from universe.astronomy.galaxy import GalaxyModel, ORION_CLUSTER_COUNT
    model = GalaxyModel()
    mask = model.group == 3
    assert mask.sum() == ORION_CLUSTER_COUNT
    positions = model.positions_m(0)[mask]
    assert np.max(np.linalg.norm(positions-ORION.center_m,axis=1)) < ORION.radius_m
    assert "simulated cluster member" in model.name(int(np.flatnonzero(mask)[0]))
    assert np.count_nonzero(model.temperature_k[mask] >= 13000) > 0
    np.testing.assert_array_equal(positions, GalaxyModel().positions_m(0)[mask])


def test_sunlit_inspection_routes_around_dark_side():
    from universe.navigation.inspection import segment_clearance, sunlit_inspection_offsets
    radius = 1500.
    body = np.array([4.e11,0.,0.])
    observer = np.array([20.*radius,0.,0.])
    route = sunlit_inspection_offsets(observer,body,radius)
    assert len(route) == 2
    for end in route:
        assert segment_clearance(observer,end) > 1.5*radius
        observer = np.asarray(end)
    np.testing.assert_allclose(route[-1], [-4.2*radius,0.,0.])
    bright_side = sunlit_inspection_offsets([-20.*radius,0.,0.],body,radius)
    assert len(bright_side) == 1


def test_surface_exposure_increases_in_darkness_without_artificial_night_light():
    eye = EyeAdaptation()
    dark = eye.surface_gain
    assert dark >= 1000
    eye.update(100000.,2.)
    assert eye.surface_gain < dark*.02


def test_surface_meter_preserves_resolved_bodies_and_distant_dark_scene():
    from universe.rendering.optics import resolved_surface_peak, metered_surface_gain
    from universe.navigation.travel import ASTRONOMICAL_UNIT_M
    radius = 1737400.
    offset = np.array([4.2*radius,0.,0.])
    sun = np.array([-ASTRONOMICAL_UNIT_M,0.,0.])
    forward = (1.,0.,0.)
    peak = resolved_surface_peak(offset,radius,sun,forward,30.)
    assert peak == pytest.approx(1.)
    assert metered_surface_gain(12000.,peak) == pytest.approx(1.8)
    assert resolved_surface_peak(offset,radius,-sun,forward,30.) == 0.
    assert resolved_surface_peak(offset,radius,sun,(-1.,0.,0.),30.) == 0.
    assert resolved_surface_peak(offset*10000,radius,sun,forward,30.) == 0.
    assert metered_surface_gain(1800.,0.) == 1800.
    outer_peak = resolved_surface_peak(offset,radius,sun*10,forward,30.)
    assert metered_surface_gain(1800.,outer_peak) == pytest.approx(180.)


def test_bundled_lunar_and_saturn_maps_have_traceable_provenance(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ("moon","saturn"):
        src = asset_source(key)
        path = asset_path(src)
        assert valid_texture(path)
        assert recorded_source(src,path)
    assert asset_source("saturn").bundled_only
    assert asset_source("saturn").provenance.quality.value == "inferred"
