import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np

from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.inquiry import Study
from genesis.local_weather import SUMMER_START
from genesis.population import Population, STRIKE_MATERIAL, PICK_MATERIAL, TASTE_MATERIAL


class Population112Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world,20334247,calendar_offset_days=SUMMER_START))

    def test_distance_time_heat_and_food_mass(self):
        p=self.create()
        m=p.materials
        cell=p.people[0].body.position
        fresh=m._add("meat",.3,cell)
        raw=m._add("meat",.3,cell)
        burned=m._add("fruit",.2,cell)
        m.stats["initial_total_kg"]+=.8
        m.weather.material_fires=((0.,0.,1.),)
        near=m.food_heat_at(2.5,0.)
        direct=m.food_heat_at(0.,0.)
        far=m.food_heat_at(20.,0.)
        self.assertGreater(direct,near)
        self.assertGreater(near,far)
        for _ in range(100):
            m._heat_food(fresh,near,30.)
            m._heat_food(raw,far,30.)
            if burned.identity in m.items:
                m._heat_food(burned,direct,30.)
        self.assertTrue(fresh.cooked)
        self.assertFalse(fresh.charred)
        self.assertFalse(raw.cooked)
        self.assertNotIn(burned.identity,m.items)
        self.assertEqual(m.stats["food_burned_items"],1)
        self.assertAlmostEqual(m.report()["material_balance_error_kg"],0.,places=6)

    def test_unattended_ground_food_cooks_then_can_burn(self):
        p=self.create()
        m=p.materials
        cell=p.people[0].body.position
        item=m._add("carcass",.3,cell,parts={"meat":.2,"bone":.1})
        x,y=p.nav.xy(cell)
        place=m.ground_places[item.identity]
        x+=place.x
        y+=place.y
        p.weather.material_fires=((x+2.5,y,1.),)
        for _ in range(100):
            m._food_cycle(30.,p.people)
        self.assertTrue(item.cooked)
        self.assertAlmostEqual(item.edible_mass,.2)
        p.weather.material_fires=((x,y,1.),)
        for _ in range(100):
            m._food_cycle(30.,p.people)
        self.assertTrue(item.charred)
        self.assertEqual(item.edible_mass,0.)
        self.assertAlmostEqual(item.mass,.1)

    def test_cooked_meat_is_easier_to_eat_and_distinct(self):
        p=self.create()
        m=p.materials
        a=p.people[0]
        a.body.hunger=.9
        raw=m._add("meat",.3,a.body.position)
        raw_amount=m._taste_food(a,raw)
        raw_relief=.9-a.body.hunger
        a.body.hunger=.9
        cooked=m._add("meat",.3,a.body.position,cooked=True)
        cooked_amount=m._taste_food(a,cooked)
        self.assertEqual(raw_amount,"tasted_raw_meat")
        self.assertEqual(cooked_amount,"tasted_cooked_meat")
        self.assertGreater(.9-a.body.hunger,raw_relief)

    def test_fruit_debits_plants_and_absorbs_real_water(self):
        p=self.create()
        m=p.materials
        a=p.people[0]
        a.body.position=next(c for c in p.nav.plants if m.available_fruit(c) and not m.ground_items(c))
        j,f=m.available_fruit(a.body.position)
        stock=p.wildlife.food_budget[0]
        before=stock[j,f]
        p._sense(a,45.,())
        self.assertGreater(a.bot.action_weights(a.state)[PICK_MATERIAL],0.)
        m.interact(a,"pick_material")
        self.assertEqual(a.last_material_result,"picked_fruit")
        item=m.hands(a)[0]
        self.assertAlmostEqual(before-stock[j,f],item.mass)
        self.assertAlmostEqual(m.report()["material_balance_error_kg"],0.,places=6)
        a.body.position=next(c for c in p.nav.plants if p.nav.drinkable(c)) if any(p.nav.drinkable(c) for c in p.nav.plants) else next((x,y) for x in range(-100,101) for y in range(-100,101) if p.nav.drinkable((x,y)))
        for _ in range(3):
            m.interact(a,"dip_material")
        self.assertEqual(item.food_state,2)
        self.assertEqual(m.stats["fruit_softened"],1)
        self.assertAlmostEqual(m.water_report(p.people)["balance_error_l"],0.,places=7)
        a.body.hunger=.9
        a.body.thirst=0.
        m.interact(a,"taste_material")
        self.assertEqual(a.last_material_result,"tasted_softened_fruit")

    def test_fire_can_kill_animal_and_create_finite_carcass(self):
        p=self.create()
        w=p.wildlife
        a=next(v for v in w.agents if v["g"]==4)
        cell=p.people[0].body.position
        pos=np.asarray(p.nav.xy(cell))
        a["pos"]=pos.copy()
        a["health"]=.01
        w.agents=[a]
        p.weather.material_fires=((float(pos[0]),float(pos[1]),1.),)
        w.fire_positions=(tuple(pos),)
        w.time=0.
        w.end=900.
        w.plan=(np.array([pos]),np.array([pos]),np.array([0.]),["rest"],np.array([-1]),np.array([-1]),900.)
        w._complete()
        self.assertFalse(w.agents)
        self.assertEqual(p.model.deaths["fire"][4],1)
        remains=next(v for v in p.materials.ground_items(cell) if v.kind=="carcass")
        self.assertGreater(remains.edible_mass,0.)

    def test_research_report_counts_people_and_reproductions(self):
        p=self.create()
        for a in p.people:
            q=a.inquiry
            q.record(STRIKE_MATERIAL,(1,),"spark",(0,0),1,verify_novel=True,materials=("flint","pyrite"))
            q.record(STRIKE_MATERIAL,(1,),"spark",(0,0),2,study=Study("test",STRIKE_MATERIAL,STRIKE_MATERIAL),materials=("flint","pyrite"))
        with TemporaryDirectory() as d:
            p.save(d)
            result=json.loads((Path(d)/"research_report.json").read_text())
        self.assertEqual(result["distinct_reproduced_signatures"],1)
        row=result["findings"][0]
        self.assertEqual(row["reproductions"],2)
        self.assertEqual(row["observing_people"],["Adam","Eva"])
        self.assertEqual(row["reproducing_people"],["Adam","Eva"])

    def test_dangerous_thirst_interrupts_sleep_and_death_report(self):
        p=self.create()
        a=p.people[0]
        a.body.thirst=.93
        a.body.fatigue=.6
        s=p._sense(a,45.,())
        a.sleep_ticks=10
        p._choose(a,s)
        self.assertEqual(a.sleep_ticks,0)
        self.assertEqual(a.counters["critical_need_wakeups"],1)
        a.body.cumulative_damage.update({"cold":.7,"thirst":.3})
        p._death(a,"thirst")
        report=p.progress_report()["death_diagnostics"][0]
        self.assertEqual(report["cumulative_damage"],{"cold":.7,"thirst":.3})


if __name__=="__main__":
    unittest.main()
