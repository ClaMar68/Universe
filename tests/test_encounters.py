import numpy as np

from universe.navigation.encounters import swept_encounters
from universe.navigation.radar import RADAR_RANGES_M, radar_contacts
from universe.navigation.travel import LIGHT_YEAR_M


def test_sweep_finds_minor_body_that_is_far_away_in_both_bounding_frames():
    bodies = np.array([[0.,100.,0.],[0.,1000.,0.]])
    hit,missed = swept_encounters(bodies,bodies,[-100000.,0.,0.],[100000.,0.,0.],
                                 [10.,10.],.02)
    assert hit.index == 0
    assert hit.distance_m == 100.
    assert hit.surface_clearance_m == 90.
    assert hit.fraction == .5
    np.testing.assert_array_equal(missed,[0])


def test_sweep_uses_moving_object_and_true_three_dimensional_separation():
    previous = np.array([[100.,0.,1000.],[100.,-20.,0.]])
    current = np.array([[100.,0.,1000.],[100.,20.,0.]])
    hit,missed = swept_encounters(previous,current,[0.,0.,0.],[200.,0.,0.],[1.,1.],.01)
    assert hit.index == 1
    assert hit.distance_m == 0.
    assert hit.fraction == .5
    np.testing.assert_array_equal(missed,[1])


def test_sweep_does_not_turn_projected_nearby_contacts_into_flybys():
    bodies = np.array([[0.,0.,25*LIGHT_YEAR_M]])
    hit,missed = swept_encounters(bodies,bodies,[-2*LIGHT_YEAR_M,0.,0.],[2*LIGHT_YEAR_M,0.,0.],
                                [700000000.],.001)
    assert np.isclose(hit.distance_m,25*LIGHT_YEAR_M)
    assert len(missed) == 0


def test_radar_sampling_keeps_nearest_contact_and_counts_all_contacts():
    bodies = np.column_stack((np.linspace(.1,.9,2000),np.zeros((2000,2))))
    bodies[1729] = [.0001,0.,0.]
    shown,total = radar_contacts(bodies,1.,250)
    assert total == 2000
    assert len(shown) == 250
    assert 1729 in shown
    assert RADAR_RANGES_M[2] == LIGHT_YEAR_M
    assert len(radar_contacts(bodies,1.,0)[0]) == 0
