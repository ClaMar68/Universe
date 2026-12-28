from types import SimpleNamespace

import numpy as np
import pytest

from universe.astronomy.extras import ExtraCatalog
from universe.astronomy.minor_population import MinorPopulation
from universe.astronomy.object_info import object_info
from universe.astronomy.stellar_catalog import StarCatalog
from universe.astronomy.galaxy import GalaxyModel
from universe.navigation.travel import LIGHT_SPEED_M_S as C
from universe.physics.relativity import SublightClock, doppler_ratio, proper_time_rate
from universe.rendering.object_picking import pick_objects


@pytest.fixture(scope="module")
def view(tmp_path_factory):
    stars = StarCatalog(tmp_path_factory.mktemp("stars")/"missing.csv")
    return SimpleNamespace(star_catalog=stars, extras=ExtraCatalog(stars),
        galaxy_model=GalaxyModel(), minor_population=MinorPopulation(count_scale=.001),
        galaxy_epoch=9000.)


def test_scientific_entries_do_not_have_navigation_coordinates(view):
    for name,status in (("3C 273","OBSERVED"),("3C 48","OBSERVED"),("Planet Nine","HYPOTHESIS")):
        i = view.extras.matches(name)[0]
        record = object_info(view,"external-object",i)
        assert status in record.status and record.sources
        assert not view.extras.available[i]
        assert not view.extras.renderable[i]
        with pytest.raises(ValueError):
            view.extras.stop_radius(i,np.zeros(3))


def test_information_for_each_object_family(view):
    comet = next(i for i,c in view.minor_population.known.items() if c.key=="halley")
    cases = (("major","moon","OBSERVED"),("major","saturn","OBSERVED"),
        ("major","io","OBSERVED"),("minor-object",comet,"OBSERVED"),
        ("minor-object",0,"SIMULATED"),("catalog-star",0,"OBSERVED"),
        ("model-star",0,"SIMULATED"),("nebula","orion-nebula","OBSERVED"))
    for kind,key,status in cases:
        info = object_info(view,kind,key)
        assert status in info.status and info.facts
        if status=="OBSERVED":
            assert info.sources
    for name in ("Proxima Centauri b","M13","Sagittarius A*","Crab Pulsar","HL Tauri disk"):
        i = view.extras.matches(name)[0]
        assert object_info(view,"external-object",i).sources


def test_sublight_clock_and_ftl():
    assert proper_time_rate(.6*C)==pytest.approx(.8)
    assert proper_time_rate(.8*C)==pytest.approx(.6)
    assert proper_time_rate(C) is None
    clock = SublightClock()
    clock.advance(10,(.6*C,0,0))
    clock.advance(4,(2*C,0,0))
    clock.advance(3,(.1*C,0,0),fictional_segment=True)
    clock.advance(2,(0,0,0))
    assert clock.proper_seconds == pytest.approx(10)
    assert clock.excluded_seconds == 7


def test_relativistic_doppler():
    assert doppler_ratio((.6*C,0,0),(0,0,0),(1,0,0))==pytest.approx(2)
    assert doppler_ratio((-.6*C,0,0),(0,0,0),(1,0,0))==pytest.approx(.5)
    assert doppler_ratio((0,0,0),(.6*C,0,0),(1,0,0))==pytest.approx(.5)
    assert doppler_ratio((0,.6*C,0),(0,0,0),(1,0,0))==pytest.approx(1.25)
    assert doppler_ratio((2*C,0,0),(0,0,0),(1,0,0)) is None
    assert doppler_ratio((0,0,0),None,(1,0,0)) is None


def test_picking_prefers_nearest_disk_and_does_not_pick_behind():
    groups = [("major",["far","near","behind"],[(10,0,0),(3,0,0),(-1,0,0)],
                [2,.5,.5],False),
              ("catalog-star",[42],[(100,0,0)],[0.01],False)]
    assert pick_objects((1,0,0),np.zeros(3),groups,.01)==("major","near")
    assert pick_objects((0,1,0),np.zeros(3),groups,.01) is None
    assert pick_objects((0.99,.1,0),np.zeros(3),groups,.01)==("major","near")


def test_picking_points_and_diffuse_objects():
    groups = [("catalog-star",[42],[(100,.1,0)],[.01],False),
              ("nebula",["m42"],[(100,0,0)],[30.],True)]
    assert pick_objects((1,0,0),np.zeros(3),groups,.002)==("catalog-star",42)
    assert pick_objects((1,0,0),np.zeros(3),groups,.0001)==("nebula","m42")


@pytest.mark.parametrize("empty_positions", [[], np.empty((0,3))])
def test_picking_skips_empty_groups_without_losing_visible_objects(empty_positions):
    eye = np.array([10.,20.,30.])
    empty_major = ("major",[],empty_positions,[],False)
    empty_nebula = ("nebula",[],empty_positions,[],True)
    star = ("catalog-star",[42],[(110.,20.,30.)],[.01],False)
    assert pick_objects((1,0,0),eye,[empty_major,empty_nebula],.01) is None
    assert pick_objects((1,0,0),eye,[empty_major,star,empty_nebula],.01)==("catalog-star",42)
    assert pick_objects((0,1,0),eye,[empty_major,star,empty_nebula],.01) is None
