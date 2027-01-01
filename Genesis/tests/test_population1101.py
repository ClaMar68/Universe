import unittest
from itertools import combinations
from types import SimpleNamespace
from unittest.mock import patch

from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.local_weather import SUMMER_START
from genesis.population import Population, offset
from genesis.physical_space import material_size, place_ground, settle_ground, overlaps, boxes_clear, lying_extent, separate_bodies


class PhysicalSpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world,20334247,calendar_offset_days=SUMMER_START))

    def test_material_placement_and_settling(self):
        p=self.create()
        cell=p.people[0].body.position
        created=[p.materials._add(kind,mass,cell) for kind,mass in (("stone",1.2),("grass",.2),("bark",.3),("wood",.8))*5]
        positions=p.materials.ground_places
        for a,b in combinations([positions[v.identity] for v in created],2):
            if overlaps(a,b):
                self.assertTrue(a.z+a.height<=b.z+1e-8 or b.z+b.height<=a.z+1e-8)
        frames={v.identity:v for v in p.materials.frame()}
        x,y=p.nav.xy(cell)
        for item in created:
            ground=positions[item.identity]
            f=frames[item.identity]
            self.assertEqual((f.x,f.y,f.stack_z),(x+ground.x,y+ground.y,ground.z))
        removed=created[0]
        unchanged={i:(v.x,v.y) for i,v in positions.items() if i!=removed.identity}
        p.materials._remove_from_ground(removed)
        removed.owner="test"
        self.assertNotIn(removed.identity,positions)
        for item in created[1:]:
            self.assertEqual((positions[item.identity].x,positions[item.identity].y),unchanged[item.identity])
        for a,b in combinations([positions[v.identity] for v in created[1:]],2):
            if overlaps(a,b):
                self.assertTrue(a.z+a.height<=b.z+1e-8 or b.z+b.height<=a.z+1e-8)

    def test_rest_location_avoids_ground_objects(self):
        p=self.create()
        a=p.people[0]
        cell=a.body.position
        self.assertTrue(p.materials.rest_clear(cell,0))
        stone=p.materials._add("stone",10.,cell)
        self.assertFalse(p.materials.rest_clear(cell,0))
        self.assertFalse(p.materials.rest_clear(cell,1))
        p.materials._remove_from_ground(stone)
        stone.owner="test"
        self.assertTrue(p.materials.rest_clear(cell,0))

    def test_shared_cell_not_shared_sleeping_space(self):
        p=self.create()
        a,b=p.people
        cell=next(c for c in a.known_cells if p.nav.sheltered(c) and p._sleep_heading(a,c) is not None and sum(p.nav.edge(c,i) and p.nav.sheltered(offset(c,i)) and p._sleep_heading(a,offset(c,i)) is not None for i in range(4))>=2)
        a.body.position=b.body.position=cell
        for person in (a,b):
            person.body.fatigue=.8
            person.rest_ticks=1
        with patch.object(p,"_choose",return_value=(6,1)):
            p._begin()
            self.assertNotEqual(p.plan[0][3],p.plan[1][3])
            self.assertTrue(all(person.sleep_ticks==0 for person in p.people))
            for i in range(4):
                p._complete()
                p._begin()
            self.assertTrue(all(person.sleep_ticks>0 for person in p.people))
            self.assertNotEqual(a.body.position,b.body.position)
        self.assertGreater(a.counters["sleep_space_blocked"]+b.counters["sleep_space_blocked"],0)

    def test_no_permanent_barrier_from_sleeping_person(self):
        p=self.create()
        a,b=p.people
        cell=next(c for c in a.known_cells if p.nav.sheltered(c) and p.nav.edge(c,0))
        a.body.position=cell
        b.body.position=offset(cell,0)
        b.sleep_ticks=30
        with patch.object(p,"_choose",side_effect=[(0,1),(6,1)]):
            a.route=()
            p._begin()
            self.assertEqual(p.plan[0][3],cell)
            self.assertNotIn((cell,b.body.position),a.blocked)
            self.assertNotIn((b.body.position,cell),a.blocked)
        b.sleep_ticks=0
        with patch.object(p,"_choose",side_effect=[(0,1),(6,1)]):
            a.route=()
            p._begin()
            self.assertEqual(p.plan[0][3],b.body.position)

    def test_render_separation_preserves_in_place_sleepers(self):
        frames=[SimpleNamespace(x=0.,y=0.,heading=0.,sleeping=True,alive=True,child=False),
                SimpleNamespace(x=0.,y=0.,heading=90.,sleeping=True,alive=True,child=False),
                SimpleNamespace(x=0.,y=0.,heading=0.,sleeping=False,alive=True,child=False)]
        offsets=separate_bodies(frames,lambda x,y:True)
        self.assertEqual(offsets[0],(0.,0.))
        boxes=[]
        for i,f in enumerate(frames):
            hx,hy=lying_extent(int(-f.heading/90),False) if f.sleeping else (.4,.4)
            boxes.append((f.x+offsets[i][0],f.y+offsets[i][1],hx,hy))
        self.assertTrue(all(boxes_clear(a,b) for a,b in combinations(boxes,2)))


if __name__=="__main__":
    unittest.main()
