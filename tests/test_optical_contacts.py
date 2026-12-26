import numpy as np

from universe.navigation.radar import radar_contact_indices
from universe.navigation.travel import ASTRONOMICAL_UNIT_M as AU
from universe.rendering.optics import CAMERA_MAGNITUDE, EYE_MAGNITUDE, display_brightness, reflected_magnitude


def test_camera_reveals_fainter_sources_without_a_brightness_floor():
    magnitudes = np.array([3., 6., 9., 12., 14., 15., 30.])
    eye = display_brightness(magnitudes, EYE_MAGNITUDE)
    camera = display_brightness(magnitudes, CAMERA_MAGNITUDE)
    assert eye[2] == 0.
    assert camera[2] > camera[3] > camera[4] > 0.
    assert camera[5] == camera[6] == 0.
    assert np.all(np.diff(camera) <= 0.)


def test_reflected_light_fades_with_distance_and_phase():
    illumination = np.array([AU, 0., 0.])
    full = reflected_magnitude(100e3, .1, illumination, [AU, 0., 0.])
    far = reflected_magnitude(100e3, .1, illumination, [10*AU, 0., 0.])
    quarter = reflected_magnitude(100e3, .1, illumination, [0., AU, 0.])
    dark = reflected_magnitude(100e3, .1, illumination, [-AU, 0., 0.])
    np.testing.assert_allclose(far-full, 5.)
    assert dark > quarter > full


def test_local_contacts_use_three_dimensional_range_and_shared_stable_sampling():
    offsets = np.array([[0, 0, 0], [.5, .5, .5], [.8, 0, .8], [0, 0, .99], [0, .95, 0]])
    np.testing.assert_array_equal(radar_contact_indices(offsets, 1.), [0, 1, 4])
    points = np.column_stack((np.linspace(-.9, .9, 1000), np.zeros((1000, 2))))
    indices = radar_contact_indices(points, 1., 250)
    assert len(indices) == len(set(indices)) == 250
    np.testing.assert_array_equal(indices, radar_contact_indices(points, 1., 250))
