import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.local_weather import SUMMER_START
from genesis.population import Population, next_living_index
from types import SimpleNamespace


class PopulationProgressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world,calendar_offset_days=SUMMER_START))

    def test_compact_report_and_partial_day(self):
        p=self.create()
        p.advance(600.)
        p._death(p.people[0],"test")
        with TemporaryDirectory() as output:
            path=p.save(output,1.25)
            report=json.loads(path.read_text())
            self.assertEqual({f.name for f in Path(output).iterdir()},{path.name,"research_report.json"})
            self.assertEqual(report["development"]["alive"],1)
            self.assertEqual(report["development"]["dead"],1)
            self.assertEqual(report["development"]["deaths_by_cause"],{"test":1})
            self.assertEqual(report["local_second"],600.)
            self.assertEqual(len(report["history"]),2)
            self.assertEqual(report["history"][0]["development"]["alive"],2)
            self.assertEqual(report["history"][-1]["development"],report["development"])
            self.assertEqual(report["elapsed_wall_seconds"],1.25)
            self.assertNotIn("people",report)
            self.assertNotIn("individuals",report)
            self.assertNotIn("materials",report)
            self.assertNotIn("ledger",report)

    def test_successful_ignitions_not_sparks_or_natural_fire(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        cell=a.body.position
        flint=m._add("flint",.6,cell,wet=.05)
        pyrite=m._add("pyrite",.6,cell,wet=.05)
        for item in (flint,pyrite):
            m._remove_from_ground(item)
            item.owner=a.name
            a.hands.append(item.identity)
        m.interact(a,"strike_material")
        self.assertEqual(m.stats["sparks"],1)
        self.assertEqual(p.progress()["fire"]["successful_ignitions"],0)
        fuel=m._add("grass",.20,cell,wet=.05,area=.25)
        with patch.object(m.rng,"random",return_value=0.):
            m.interact(a,"strike_material")
        self.assertTrue(fuel.human_lit)
        self.assertEqual(p.progress()["fire"],{"successful_ignitions":1,"spark_ignitions":1,"fire_transfer_ignitions":0})
        natural=m._add("grass",.20,cell,wet=.05,area=.25)
        self.assertTrue(m._ignite(natural))
        self.assertFalse(natural.human_lit)
        self.assertEqual(p.progress()["fire"]["successful_ignitions"],1)
        m.advance(30.,30.,p.people)
        self.assertIn(fuel.identity,[x[0] for x in m.human_ground_fires])
        self.assertNotIn(natural.identity,[x[0] for x in m.human_ground_fires])

    def test_manufactured_tools_count_only_successful_use(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        cell=a.body.position
        stone=m._add("stone",.7,cell,wet=.05)
        flint=m._add("flint",.8,cell,wet=.05)
        for item in (stone,flint):
            m._remove_from_ground(item)
            item.owner=a.name
            a.hands.append(item.identity)
        with patch.object(m.rng,"random",return_value=0.):
            m.interact(a,"strike_material")
        flake=next(v for v in m.ground_items(cell) if v.manufactured)
        self.assertEqual(p.progress()["tools"]["sharp_flakes_produced"],1)
        self.assertEqual(p.progress()["tools"]["distinct_manufactured_tools_used"],0)
        m.release(a)
        m._remove_from_ground(flake)
        flake.owner=a.name
        a.hands.append(flake.identity)
        wood=m._add("wood",.6,cell,wet=.05)
        m._remove_from_ground(wood)
        wood.owner=a.name
        a.hands.append(wood.identity)
        m.interact(a,"scrape_material")
        m.interact(a,"scrape_material")
        tools=p.progress()["tools"]
        self.assertEqual(tools["distinct_manufactured_tools_used"],1)
        self.assertEqual(tools["successful_tool_uses"],2)

    def test_usable_warmth_excludes_carried_fire_and_unneeded_cover(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        cell=a.body.position
        x,y=p.nav.xy(cell)
        garment=m._add("hide",.6,cell,wet=.05,area=.8)
        m._remove_from_ground(garment)
        garment.owner=a.name
        garment.wrapped=True
        a.wrap=garment.identity
        a.insulation=m.insulation(a)
        a.felt=25.
        p._record_useful_warmth(a,garment,30.)
        self.assertEqual(p.progress()["warmth"]["clothing"]["effective_items"],0)
        a.felt=5.
        p._record_useful_warmth(a,garment,30.)
        p._record_useful_warmth(a,garment,30.)
        self.assertEqual(p.progress()["warmth"]["clothing"]["effective_items"],1)
        self.assertEqual(p.progress()["warmth"]["clothing"]["people_warmed"],1)
        self.assertAlmostEqual(p.progress()["warmth"]["clothing"]["person_hours"],.017)
        a.fire_heat=5.
        p._record_useful_warmth(a,None,30.)
        self.assertEqual(p.progress()["warmth"]["ground_fire"]["effective_sources"],0)
        m.human_ground_fires=((123,x,y,.3),)
        p._record_useful_warmth(a,None,30.)
        p._record_useful_warmth(a,None,30.)
        self.assertEqual(p.progress()["warmth"]["ground_fire"],{"effective_sources":1,"people_warmed":1,"person_hours":.017})

    def test_contacts_are_not_double_counted_and_reencounters_are_counted(self):
        p=self.create()
        p.social_pairs.clear()
        p.active_social_pairs.clear()
        p.ledger["social_encounters"]=0
        p.ledger["social_pair_seconds"]=0.
        contact=[(0,0,4),(1,0,4)]
        p._record_social_contacts(contact,[1,0],30.)
        p._record_social_contacts(contact,[1,0],30.)
        self.assertEqual(p.progress()["community"]["distinct_contact_pairs"],1)
        self.assertEqual(p.progress()["community"]["contact_encounters"],1)
        self.assertEqual(p.ledger["social_pair_seconds"],60.)
        p._record_social_contacts([(4,3,4),(4,3,4)],[None,None],30.)
        p._record_social_contacts(contact,[1,0],30.)
        self.assertEqual(p.progress()["community"]["contact_encounters"],2)

    def test_next_living_resident_wraps_and_skips_deceased(self):
        frames=tuple(SimpleNamespace(alive=i in (2,7,20,21)) for i in range(22))
        self.assertEqual(next_living_index(frames,0),2)
        self.assertEqual(next_living_index(frames,2),7)
        self.assertEqual(next_living_index(frames,7),20)
        self.assertEqual(next_living_index(frames,20),21)
        self.assertEqual(next_living_index(frames,21),2)
        self.assertEqual(next_living_index((SimpleNamespace(alive=True),),0),0)
        self.assertIsNone(next_living_index((SimpleNamespace(alive=False),),0))
        self.assertIsNone(next_living_index((),0))
