import numpy as np
import pytest

from universe.astronomy.extras import CATEGORIES, ExtraCatalog, AU, LY, make_orbit, direction_basis
from universe.astronomy.stellar_catalog import StarCatalog


@pytest.fixture(scope="module")
def extras(tmp_path_factory):
    catalog=StarCatalog(tmp_path_factory.mktemp("stars")/"missing.csv")
    return ExtraCatalog(catalog)


def test_archive_and_all_requested_object_types(extras):
    assert extras.n_exoplanets==6488
    assert len({r["pl_name"] for r in extras.rows})==6488
    assert all(extras.matches(category=category) for category in CATEGORIES)
    assert len(extras.matches("TRAPPIST-1",category="Exoplanets"))==7
    assert len(extras.matches("Proxima Centauri b"))==1
    assert len(extras.matches(category="Brown dwarfs"))>=3
    assert len(extras.matches(category="Binary systems"))>=4


def test_catalogue_states_move_about_actual_hosts(extras):
    a=extras.positions_m(9000.,extras.stars.positions_m(9000.))
    b=extras.positions_m(9002.,extras.stars.positions_m(9002.))
    for name in ("Proxima Centauri b","TRAPPIST-1 e","PDS 70 b"):
        i=extras.matches(name)[0]
        t=extras.targets[i]
        host=extras.stars.positions_m(9000.)[t.host]
        distance=np.linalg.norm(a[i]-host)
        assert t.available
        assert t.orbit.a_m*(1-t.orbit.eccentricity)-1e4<=distance<=t.orbit.a_m*(1+t.orbit.eccentricity)+1e4
        assert np.linalg.norm(b[i]-a[i])>1.e6
        assert np.isfinite(a[i]).all()
    proxima=extras.targets[extras.matches("Proxima Centauri b")[0]]
    assert proxima.host==extras.stars.find("Proxima Centauri")
    assert "assumed" in proxima.orbit.phase_source
    assert "illustrative" in proxima.detail


def test_missing_orbit_or_distance_are_not_invented(extras):
    assert make_orbit({"pl_name":"unknown","hostname":"unknown"}) is None
    missing=[i for i,t in enumerate(extras.targets) if not t.available]
    assert missing
    assert not extras.renderable[missing].any()
    assert any(t.available and t.mode=="waypoint" for t in extras.targets)


def test_kepler_model_period_and_transit_phase():
    row={"pl_name":"test b","hostname":"test","pl_orbsmax":"1",
         "pl_orbper":"365","pl_orbeccen":"0.4","pl_orbincl":"90",
         "pl_orblper":"30","pl_tranmid":"2459000"}
    orbit=make_orbit(row)
    sight,east,north=direction_basis(10.,20.)
    p=orbit.offset(orbit.epoch_days,sight,east,north)
    assert p@sight<0
    np.testing.assert_allclose(p,orbit.offset(orbit.epoch_days+365,sight,east,north),rtol=1e-10)
    assert np.linalg.norm(p)>0.6*AU


def test_binary_components_use_separation_and_compact_standoff(extras):
    pos=extras.positions_m(9000.,extras.stars.positions_m(9000.))
    a=extras.matches("Luhman 16 A")[0]
    b=extras.matches("Luhman 16 b")[0]
    assert 2*AU < np.linalg.norm(pos[a]-pos[b]) < 5*AU
    assert 6*LY < np.linalg.norm(pos[a]) < 7*LY
    for name in ("Crab Pulsar","Sagittarius A*","Cygnus X-1"):
        i=extras.matches(name)[0]
        t=extras.targets[i]
        assert extras.stop_radius(i,pos[i])>=4.2*t.radius_m
