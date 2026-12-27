import numpy as np
import pytest

from universe.navigation.flight import FlightState
from universe.navigation.manual import acquire_minor_index, nearby_minor_indices, parse_speed, target_solution
from universe.navigation.radar import RadarFrame
from universe.navigation.travel import LIGHT_SPEED_M_S


def test_inertial_turn_does_not_change_travel_direction():
    ship=FlightState((0.,0.,0.))
    ship.set_speed(parse_speed("40 m/s"))
    ship.set_inertial(True)
    ship.advance(2.,(1000.,0.,0.),0.,ship.manual_direction(1.,0.,0.))
    assert ship.velocity_m_s==pytest.approx((20.,0.,0.))
    assert ship.position_m==pytest.approx((20.,0.,0.))
    ship.steer(90.,0.)
    ship.roll(45.)
    ship.advance(3.,(1000.,0.,0.),0.)
    assert ship.position_m==pytest.approx((80.,0.,0.))
    assert ship.velocity_m_s==pytest.approx((20.,0.,0.))
    assert ship.direction==pytest.approx((0.,1.,0.))
    ship.stop()
    ship.advance(1.,(1000.,0.,0.),0.)
    assert ship.position_m==pytest.approx((80.,0.,0.))
    assert not ship.autopilot


def test_six_axis_orientation_and_radar_match():
    ship=FlightState((0.,0.,0.))
    ship.roll(90.)
    assert ship.manual_direction(0.,1.,0.)==pytest.approx((0.,0.,1.))
    assert ship.manual_direction(0.,0.,1.)==pytest.approx((0.,1.,0.))
    frame=RadarFrame.at(ship.position_m,ship.direction,100.,ship.manual_direction(0.,0.,1.))
    assert frame.coordinates((0.,0.,50.))==pytest.approx((.5,0.,0.))
    assert target_solution(ship,(100.,0.,100.)).bearing_deg==pytest.approx(45.)


def test_relative_assist_uses_reference_motion_without_autopilot_or_aiming():
    ship=FlightState((0.,0.,0.))
    ship.set_speed(parse_speed("25 m/s"))
    ship.orient((1.,0.,0.))
    ship.advance(2.,(1000.,5000.,0.),0.,ship.manual_direction(1.,0.,0.),reference_displacement=(0.,5000.,0.))
    assert ship.position_m==pytest.approx((50.,5000.,0.))
    assert ship.velocity_m_s==pytest.approx((25.,2500.,0.))
    solution=target_solution(ship,(1000.,5000.,0.),(0.,2500.,0.))
    assert solution.distance_m==pytest.approx(950.)
    assert solution.closing_m_s==pytest.approx(25.)
    assert solution.transverse_m_s==pytest.approx(0.)
    assert not ship.autopilot
    assert not ship.arrived
    ship.advance(1.,(1000.,7500.,0.),0.,reference_displacement=(0.,2500.,0.))
    assert ship.position_m==pytest.approx((50.,7500.,0.))


def test_sensor_selection_uses_actual_positions_range_and_bearing():
    positions=np.array([[1000.,0.,0.],[500.,50.,0.],[-100.,0.,0.],[10000.,0.,0.]])
    assert nearby_minor_indices(positions,(0.,0.,0.),2000.).tolist()==[2,1,0]
    assert acquire_minor_index(positions,(0.,0.,0.),(1.,0.,0.),2000.)==0
    assert acquire_minor_index(positions,(0.,0.,0.),(-1.,0.,0.),2000.)==2
    assert acquire_minor_index(positions,(0.,0.,0.),(0.,1.,0.),2000.) is None


@pytest.mark.parametrize("text,expected",[("25 m/s",25.),("1,5 km/s",1500.),("0.001c",.001*LIGHT_SPEED_M_S),("1e8",1e8*LIGHT_SPEED_M_S)])
def test_speed_units(text,expected):
    assert parse_speed(text)*LIGHT_SPEED_M_S==pytest.approx(expected)
