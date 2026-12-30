import unittest
from dataclasses import replace
from math import isclose

from genesis.climate_trial import ClimateConfig, ClimateHabitat, ClimateLearner, ClimateSession, DAY_TICKS, Flame
from genesis.experiment import STICK, FOCUS
from genesis.innovation_trial import WORK
from genesis.life_benchmark import BenchmarkPair, live_observation, evaluate_pair
from genesis.hud_layout import fit_panel
from genesis.water_trial import Vessel, POUR
from genesis.rest_trial import REST


class ClimateTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=34)
        self.env = self.pair.env
        self.env.rain = 0.
        self.env.wind = .1

    def test_calendar_continuity_and_cycle(self):
        c = ClimateConfig()
        for day,season in ((0,"spring"),(7,"summer"),(14,"autumn"),(21,"winter"),(28,"spring")):
            state = c.snapshot(day*DAY_TICKS)
            self.assertEqual(state["season"],season)
            self.assertEqual(state["season_day"],1)
            if day:
                self.assertLess(abs(state["temperature_c"]-c.snapshot(day*DAY_TICKS-1)["temperature_c"]),.2)
        self.assertEqual(c.snapshot(28*DAY_TICKS)["year"],2)
        self.assertEqual(c.snapshot(2*DAY_TICKS+DAY_TICKS//2)["hour"],12)
        self.assertEqual(c.snapshot(0)["daylight"],0.)
        self.assertGreater(c.snapshot(7*DAY_TICKS+DAY_TICKS//2)["daylight"],.9)
        self.assertGreater(c.snapshot(7*DAY_TICKS)["sunset"],c.snapshot(21*DAY_TICKS)["sunset"])
        self.assertEqual(ClimateConfig(2).snapshot(8*DAY_TICKS)["year"],2)

    def test_seasonal_food_and_grass_balance(self):
        e=self.env
        for c,n in e.natural_food.items():
            e.food[c]=e.food.get(c,0)-n
            e.contacts[0]["food_eaten"] += n
            e.natural_food[c]=0
        e.ticks=7*DAY_TICKS
        e.regrow_food()
        self.assertTrue(all(e.food[c]>0 for c in e.summer_sites))
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        e.ticks=14*DAY_TICKS
        e.regrow_food()
        e.regrow_grass()
        for c in e.grass:
            e.grazed_grass_g+=e.grass[c]
            e.grass[c]=0
        total=e.regrown_food
        e.ticks=27*DAY_TICKS
        e.regrow_food()
        e.regrow_grass()
        self.assertEqual(e.regrown_food,total)
        self.assertEqual(sum(e.grass.values()),0)
        e.ticks=28*DAY_TICKS
        e.regrow_food()
        e.regrow_grass()
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        self.assertGreater(sum(e.grass.values()),0)
        self.assertTrue(e.contact_summary()["food_chain_v33"]["grass"]["conserved"])

    def test_stored_food_spoils_without_creating_food(self):
        e=self.env
        c=next(iter(e.natural_food))
        n=e.natural_food[c]
        e.natural_food[c]=0
        e.stored_ages[("cell",c)]=[5*DAY_TICKS]*n
        e.age_plant_stores()
        self.assertEqual(e.food[c],0)
        self.assertEqual(e.plant_spoiled,n)
        self.assertTrue(e.food_regrowth_stats()["conserved"])

    def stick(self):
        return next(o for o in self.env.objects.values() if o.kind==STICK and self.env.fuel_object(o) and o.cell not in self.env.shelter)

    def test_combustion_mass_and_finiteness(self):
        e=self.env
        o=self.stick()
        cell=o.cell
        mass=e.solid_material_mass()
        f=e.ignite(cell,"test")
        self.assertIsInstance(f,Flame)
        self.assertNotIn(o.id,e.objects)
        self.assertGreater(e.local_temperature(cell),e.conditions()["temperature_c"])
        self.assertAlmostEqual(e.solid_material_mass(),mass)
        for _ in range(200):
            e.ticks+=1
            e.tick_fire()
        self.assertNotIn(cell,e.flames)
        self.assertNotIn(f.id,e.objects)
        self.assertTrue(e.contact_summary()["climate_v34"]["fuel"]["conserved"])

    def test_water_extinguishes_and_conserves_water(self):
        e=self.env
        o=self.stick()
        f=e.ignite(o.cell,"test")
        v=next(x for x in e.objects.values() if isinstance(x,Vessel) and x.capacity_ml>=350)
        e.bodies[0].position=f.cell
        v.holder=0
        e.hands[0]=v.id
        e.focus[0]=f.id
        amount=min(v.capacity_ml,e.source_ml)
        v.change_water(amount)
        e.source_ml-=amount
        e.apply_object_action(0,POUR)
        self.assertEqual(v.water_ml,0)
        self.assertEqual(e.water_balance(),e.source_initial_ml)
        self.assertGreater(e.fire_counts["water_quench_ml"],0)
        self.assertTrue(e.contact_summary()["climate_v34"]["fuel"]["conserved"])

    def test_friction_requires_repeated_physical_action(self):
        e=self.env
        target=self.stick()
        held=next(o for o in e.objects.values() if o.kind==STICK and o.id!=target.id and o.portable)
        held.holder=0
        e.hands[0]=held.id
        e.bodies[0].position=target.cell
        e.focus[0]=target.id
        for _ in range(3):
            e.apply_object_action(0,WORK)
            e.ticks+=1
        self.assertFalse(e.flames)
        e.apply_object_action(0,WORK)
        self.assertTrue(e.flames)
        self.assertEqual(e.fire_counts["ignitions_friction"],1)

    def test_lightning_requires_real_fuel(self):
        e=self.env
        e.ticks=150
        e.lightning_tick=e.ticks
        e.tick_fire()
        self.assertEqual(e.fire_counts["lightning"],1)
        self.assertEqual(e.fire_counts["ignitions_lightning"],1)
        self.assertTrue(e.flames)

    def test_night_limits_actual_sight_and_core_temperature(self):
        e=self.env
        cell=next(c for c in sorted(e.clearing) if c not in e.shelter and c not in e.pond_cells)
        e.ticks=DAY_TICKS//2
        day=e.visible_cells(cell,1)[0]
        e.ticks=0
        night=e.visible_cells(cell,1)[0]
        self.assertLess(len(night),len(day))
        e.ticks=21*DAY_TICKS
        e.bodies[0].position=cell
        e.bodies[1].position=next(iter(e.shelter))
        for _ in range(140):
            e.update_thermal((REST,REST))
        self.assertLess(e.core_temperatures[0],e.core_temperatures[1])
        self.assertLess(e.core_temperatures[0],37.)

    def test_lion_heat_avoidance_and_attack_energy(self):
        e=self.env
        o=self.stick()
        f=e.ignite(o.cell,"test")
        f.fuel_kg=.3
        b=e.bodies[0]
        b.position=o.cell
        e.lion.position=o.cell
        e.lion.cooldown=0
        before=b.health
        e.lion_attack(b,0,[0.,0.])
        self.assertEqual(b.health,before)
        e.extinguish(f)
        old=e.lion.fatigue
        e.lion_attack(b,0,[0.,0.])
        self.assertGreater(e.lion.fatigue,old)

    def test_default_and_replay_reporting(self):
        self.assertIsInstance(self.env,ClimateHabitat)
        self.assertIsInstance(self.pair.subjects[0].bot,ClimateLearner)
        self.assertIsInstance(self.pair.subjects[0].bot.session,ClimateSession)
        self.assertFalse(self.pair.subjects[0].bot.session.local_heat)
        for _ in range(100):
            self.pair.tick()
        result=live_observation(self.pair,"test")
        self.assertEqual(result["schema"],"genesis-live-observation-v34")
        self.assertIn("climate_v34",result["contacts"])
        self.assertIn("climate_v34",result["individuals"][0])
        self.assertEqual(len(evaluate_pair([s.bot for s in self.pair.subjects],episodes=1)),2)

    def test_hud_fits_multiple_aspects_and_long_lines(self):
        data="\n".join(["a "*110]*27)
        for aspect in (.75,1.33,1.60,1.78,2.4):
            text,scale=fit_panel(data,aspect)
            lines=text.splitlines()
            self.assertLessEqual(len(lines)*1.22*scale,2-.62-.10+1e-9)
            self.assertLessEqual(max(map(len,lines))*.72*scale,aspect-.16+1e-9)
            self.assertGreater(scale,0)


if __name__=="__main__":
    unittest.main()
