import unittest

from genesis.climate_trial import DAY_TICKS
from genesis.experiment import TAKE, DROP, STICK
from genesis.life_benchmark import BenchmarkPair, live_observation
from genesis.wildfire_trial import BurningBranch, LongWildfireHabitat, LongWildfireLearner, WildfireHabitat


class LongWildfireTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair()
        self.env = self.pair.env
        self.env.lightning_tick = None
        self.env.rain = 0.
        self.env.wind = .3

    def test_version_and_finite_fuel(self):
        e=self.env
        self.assertIs(type(e),LongWildfireHabitat)
        self.assertIs(type(self.pair.subjects[0].bot),LongWildfireLearner)
        self.assertIs(type(BenchmarkPair(version=36).env),WildfireHabitat)
        self.assertGreater(e.extra_deadwood_kg,0.)
        self.assertTrue(any(e.objects[i].cell in e.clearing for i in e.edge_branch_ids))
        self.assertTrue(all(e.objects[i].kind==STICK and e.objects[i].portable for i in e.edge_branch_ids))

    def test_multiple_days_staggered_branches_and_finite_end(self):
        e=self.env
        e.ticks=e.wildfire_ignition_tick
        for _ in range(10*DAY_TICKS):
            e.refresh_weather()
            e.tick_fire()
            e.ticks+=1
            if e.wildfire_ended is not None and not e.flames:
                break
        r=e.contact_summary()
        f=r["wildfire_v37"]
        self.assertIsNotNone(e.wildfire_ended)
        self.assertGreaterEqual(f["duration_simulated_days"],3.)
        self.assertFalse(e.flames)
        branch_ticks=[v["tick"] for v in f["edge_branch_ignitions"]]
        self.assertGreaterEqual(len(branch_ticks),3)
        self.assertGreater(max(branch_ticks)-min(branch_ticks),DAY_TICKS)
        self.assertGreater(f["counters"]["edge_branch_pickup_opportunity_ticks"],0)
        self.assertTrue(r["night_v35"]["fuel"]["conserved"])
        self.assertTrue(r["night_v35"]["deadwood"]["conserved"])
        self.assertTrue(r["wildfire_v36"]["litter_kg"]["conserved"])

    def test_actual_stick_is_carried_and_released_without_fuel_duplication(self):
        e=self.env
        oid=min(e.edge_branch_ids)
        obj=e.objects[oid]
        e.edge_branch_exposure[oid]=e.edge_branch_thresholds[oid]
        f=e.ignite(obj.cell,"forest_edge_spread")
        self.assertIsInstance(f,BurningBranch)
        self.assertEqual(f.source_branch_id,oid)
        self.assertNotIn(oid,e.objects)
        e.bodies[0].position=f.cell
        e.focus[0]=f.id
        mass=f.fuel_kg
        e.apply_object_action(0,TAKE)
        self.assertIs(e.held(0),f)
        self.assertEqual(f.fuel_kg,mass)
        self.assertNotIn(f.cell,e.flames)
        self.assertIn(f.id,e.carried_fires)
        self.assertIn(f.id,e.branch_pickups)
        e.tick_fire()
        self.assertLess(f.fuel_kg,mass)
        move=next(c for c in e.clearing if c not in e.flames)
        e.bodies[0].position=move
        e.tick_fire()
        self.assertEqual(f.cell,move)
        e.apply_object_action(0,DROP)
        self.assertIsNone(e.held(0))
        self.assertIs(e.flames[move],f)
        self.assertNotIn(f.id,e.carried_fires)
        self.assertEqual(e.wildfire_individuals[0]["actual_burning_branch_pickups"],1)
        self.assertTrue(e.contact_summary()["night_v35"]["fuel"]["conserved"])

    def test_unheated_branch_does_not_ignite_and_stays_portable(self):
        e=self.env
        oid=min(e.edge_branch_ids)
        obj=e.objects[oid]
        e.tick_fire()
        self.assertIn(oid,e.objects)
        self.assertFalse(e.fuel_object(obj))
        e.bodies[0].position=obj.cell
        e.focus[0]=oid
        e.apply_object_action(0,TAKE)
        self.assertIs(e.held(0),obj)
        self.assertNotIn(oid,e.branch_ignitions)

    def test_report_and_real_learning(self):
        p=self.pair
        for _ in range(700):
            if not p.tick():
                break
        r=live_observation(p,"long-fire-test")
        self.assertEqual(r["schema"],"genesis-live-observation-v37")
        self.assertIn("wildfire_v37",r["contacts"])
        self.assertTrue(r["contacts"]["night_v35"]["fuel"]["conserved"])
        self.assertTrue(p.env.food_regrowth_stats()["conserved"])
        self.assertEqual(p.env.water_balance(),p.env.source_initial_ml)
        self.assertTrue(p.env.tissue_stats()["conserved"])


if __name__=="__main__":
    unittest.main()
