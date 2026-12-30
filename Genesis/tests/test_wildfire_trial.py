import unittest

from genesis.experiment import TREE, FRUIT, TAKE, DROP, INSPECT
from genesis.night_trial import NightHabitat
from genesis.wildfire_trial import WildfireHabitat, WildfireLearner, FOREST_LITTER
from genesis.life_benchmark import BenchmarkPair, live_observation
from genesis.climate_trial import DAY_TICKS


class WildfireTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=36)
        self.env = self.pair.env
        self.env.rain = 0.
        self.env.wind = .3
        self.env.lightning_tick = None

    def test_patch_and_historical_version(self):
        e=self.env
        self.assertIsInstance(e,WildfireHabitat)
        self.assertIsInstance(self.pair.subjects[0].bot,WildfireLearner)
        self.assertIs(type(BenchmarkPair(version=35).env),NightHabitat)
        self.assertEqual(len(e.wildfire_patch),16)
        self.assertTrue(e.wildfire_patch<=e.forest_cells)
        self.assertFalse(e.wildfire_patch & (e.shelter|e.pond_cells|e.boulder_cells))
        self.assertGreaterEqual(len(e.tree_cells&e.wildfire_patch),2)
        self.assertEqual(e.wildfire_patch,WildfireHabitat(10000).wildfire_patch)
        self.assertEqual(sum(o.kind==FOREST_LITTER for o in e.objects.values()),16)

    def test_scheduled_event_and_rain(self):
        e=self.env
        e.ticks=e.wildfire_ignition_tick-1
        e.tick_fire()
        self.assertIsNone(e.wildfire_started)
        e.ticks+=1
        e.rain=.8
        e.tick_fire()
        self.assertIsNone(e.wildfire_started)
        e.rain=0.
        e.ticks+=1
        e.tick_fire()
        self.assertEqual(e.wildfire_started,e.ticks)
        self.assertTrue(any(f.ignition=="forest_test" for f in e.flames.values()))
        start=e.wildfire_started
        e.start_wildfire()
        self.assertEqual(e.wildfire_started,start)

    def test_finite_fire_spread_and_scorched_ground_balance(self):
        e=self.env
        e.ticks=e.wildfire_ignition_tick
        for _ in range(500):
            e.tick_fire()
            e.ticks+=1
        r=e.contact_summary()
        fire=r["wildfire_v36"]
        self.assertGreater(fire["scorched_area_m2"],4)
        self.assertTrue(e.scorched_cells<=e.wildfire_patch)
        self.assertTrue(e.scorched_tree_ids)
        for oid in e.scorched_tree_ids:
            self.assertTrue(e.objects[oid].fractured)
            self.assertFalse(e.objects[oid].climbable)
        self.assertIsNotNone(fire["ended_tick"])
        self.assertFalse(e.flames)
        self.assertTrue(fire["litter_kg"]["conserved"])
        self.assertTrue(r["night_v35"]["fuel"]["conserved"])
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        self.assertEqual(e.smoke_at(next(iter(e.wildfire_patch))),0.)

    def test_smoke_is_local_sensory_cue_and_damage(self):
        e=self.env
        c=next(iter(sorted(e.wildfire_patch)))
        e.ticks=DAY_TICKS//2
        e.ignite(c,"test")
        e.bodies[0].position=c
        e.bodies[0].sleeping=False
        far=max(e.clearing,key=lambda p:e.distance(p,c))
        e.bodies[1].position=far
        self.assertGreater(e.smoke_at(c),e.smoke_at(far))
        self.assertIn("smoke",e.observe(0)[-1])
        self.assertNotIn("smoke",e.observe(1)[-1])
        self.assertGreater(e.smoke_at(c),.2)
        e.update_thermal((6,6))
        self.assertGreater(e.bodies[0].cumulative_damage["smoke"],0.)
        self.assertEqual(e.wildfire_individuals[0]["smoke_exposure_ticks"],1)

    def test_scorched_tree_and_attached_fruit(self):
        e=self.env
        fruit=next((o for o in e.objects.values() if o.kind==FRUIT and o.cell in e.wildfire_patch),None)
        if fruit is None:
            fruit=next(o for o in e.objects.values() if o.kind==FRUIT)
            tree=e.objects[fruit.parent]
            tree.cell=fruit.cell=next(iter(e.wildfire_patch))
        initial=fruit.portions
        e.scorch(fruit.cell)
        self.assertEqual(fruit.portions,0)
        self.assertEqual(e.wildfire_counts["burnt_fruit_portions"],initial)
        self.assertTrue(e.food_regrowth_stats()["conserved"])

    def test_actual_branch_transport_attributed_to_forest_fire(self):
        e=self.env
        cell=min(e.wildfire_patch)
        e.bodies[0].position=cell
        f=e.ignite(cell,"test")
        e.focus[0]=f.id
        e.apply_object_action(0,INSPECT)
        e.apply_object_action(0,TAKE)
        branch=e.held(0)
        self.assertIn(branch.id,e.wildfire_carried_ids)
        e.apply_object_action(0,DROP)
        self.assertIsNone(e.held(0))
        c=e.wildfire_individuals[0]
        self.assertEqual(c["forest_fire_inspections"],1)
        self.assertEqual(c["forest_fire_branch_taken"],1)
        self.assertEqual(c["forest_fire_branch_released"],1)
        self.assertTrue(e.contact_summary()["night_v35"]["fuel"]["conserved"])

    def test_normal_learning_and_report(self):
        p=BenchmarkPair(version=36)
        for _ in range(650):
            if not p.tick():
                break
        r=live_observation(p,"fire-test")
        self.assertEqual(r["schema"],"genesis-live-observation-v36")
        self.assertTrue(r["contacts"]["night_v35"]["fuel"]["conserved"])
        self.assertTrue(r["contacts"]["wildfire_v36"]["litter_kg"]["conserved"])
        self.assertTrue(p.env.food_regrowth_stats()["conserved"])
        self.assertEqual(p.env.water_balance(),p.env.source_initial_ml)
        self.assertTrue(p.env.tissue_stats()["conserved"])


if __name__=="__main__":
    unittest.main()
