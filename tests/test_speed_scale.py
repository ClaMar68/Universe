import numpy as np
import pytest

from universe.astronomy.galaxy import GalaxyModel
from universe.astronomy.minor_population import MinorPopulation
from universe.navigation.flight import FlightState
from universe.navigation.manual import motion_speeds, parse_speed
from universe.navigation.speed_scale import (MAX_WARP_C, drive_speed, physical_speed,
    slider_multiple, warp_multiple, warp_slider_step)


def test_all_integer_warp_steps_and_presets():
    for step in range(1, 31):
        assert slider_multiple(step) == step ** 3
        assert warp_slider_step(step ** 3) == step
    assert slider_multiple(0) == .1
    assert warp_slider_step(.3) == 0
    assert warp_slider_step(1e12) == 30
    assert MAX_WARP_C == 27000
    assert drive_speed(1000) == "Warp 10 | 1,000 c"
    assert drive_speed(MAX_WARP_C) == "Warp 30 | 27,000 c"
    assert drive_speed(1e12).startswith("Extended")
    assert drive_speed(.1).startswith("Impulse 10% c")
    assert drive_speed(0) == "Impulse 0 km/s"


def test_speed_controls_and_precision_input():
    flight = FlightState((0., 0., 0.))
    flight.set_speed(8.)
    flight.change_speed(True)
    assert flight.speed.light_speed_multiple == 27.
    flight.set_speed(MAX_WARP_C)
    flight.change_speed(True)
    assert flight.speed.light_speed_multiple == MAX_WARP_C
    flight.set_speed(1e10)
    flight.change_speed(False)
    assert flight.speed.light_speed_multiple == MAX_WARP_C
    assert parse_speed("Warp 30") == MAX_WARP_C
    assert parse_speed("warp 2,5") == 15.625
    assert parse_speed("Impulse 10% c") == .1
    assert parse_speed("Impulse 0.1c") == .1
    assert parse_speed("1e12 c") == 1e12
    for invalid in ("warp 0", "warp 31", "warp nan", "impulse 100%", "impulse -1"):
        with pytest.raises(ValueError):
            parse_speed(invalid)


def test_three_speeds_and_vector_difference():
    stopped = motion_speeds((0., 0., 0.), (5100., 133., 0.))
    assert stopped.ship_m_s == 0
    assert stopped.target_m_s == pytest.approx(np.hypot(5100., 133.))
    assert stopped.relative_m_s == stopped.target_m_s
    matched = motion_speeds((5100., 133., 0.), (5100., 133., 0.))
    assert matched.target_m_s == matched.ship_m_s
    assert matched.relative_m_s == 0
    opposing = motion_speeds((100., 0., 0.), (-100., 0., 0.))
    assert opposing.relative_m_s == 200.
    perpendicular = motion_speeds((3., 0., 0.), (0., 4., 0.))
    assert perpendicular.relative_m_s == 5.
    missing = motion_speeds((1., 0., 0.))
    assert missing.target_m_s is None and missing.relative_m_s is None
    assert physical_speed(25.) == "25 m/s"


def test_modeled_minor_and_galaxy_velocity_agree_with_position_derivative():
    minor = MinorPopulation(count_scale=.01, known_comets=())
    epoch = 9000.
    h = 1. / 86400.
    index = 2
    derivative = (minor.positions_m(epoch+h)[index] - minor.positions_m(epoch-h)[index])/2.
    np.testing.assert_allclose(minor.velocity_m_s(index, epoch), derivative, rtol=2e-5, atol=.2)
    galaxy = GalaxyModel(count_scale=.001)
    h = 10000. / 86400.
    derivative = (galaxy.positions_m(epoch+h)[index] - galaxy.positions_m(epoch-h)[index])/20000.
    np.testing.assert_allclose(galaxy.velocity_m_s(index, epoch), derivative, rtol=1e-3, atol=10.)


def test_horizons_hermite_velocity():
    from universe.astronomy.comet_ephemerides import interpolate_position, interpolate_velocity
    table = np.array([[0., 0., 0., 0., 1., 2., 3.],
                      [1., 86400., 172800., 259200., 1., 2., 3.]])
    for epoch in (0., .1, .5, .99, 1.):
        np.testing.assert_allclose(interpolate_velocity(table, epoch), [1., 2., 3.])
        np.testing.assert_allclose(interpolate_position(table, epoch), epoch*table[1,1:4])
    assert interpolate_velocity(table, 2.) is None


def test_external_orbital_velocity_matches_position_change():
    from universe.astronomy.extras import ExtraCatalog
    from universe.astronomy.stellar_catalog import StarCatalog
    from pathlib import Path
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        stars = StarCatalog(Path(tmp)/"missing.csv")
    extra = ExtraCatalog(stars)
    epoch = 9000.
    h = 10. / 86400.
    before = extra.positions_m(epoch-h, stars.positions_m(epoch-h))
    after = extra.positions_m(epoch+h, stars.positions_m(epoch+h))
    for name in ("Proxima Centauri b", "TRAPPIST-1 e", "Sirius B", "Luhman 16 b"):
        index = extra.matches(name)[0]
        np.testing.assert_allclose(extra.velocity_m_s(index, epoch, stars.velocity_m_s),
                                   (after[index]-before[index])/20., rtol=2e-4, atol=100.)
