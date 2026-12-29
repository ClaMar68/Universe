import unittest
from math import isclose

from genesis.comfort_trial import ComfortHabitat, ComfortLearner, MaterialObject, TABLE_HEIGHT
from genesis.community_trial import GATHER
from genesis.experiment import STICK, TABLE, DROP, TAKE, STRIKE
from genesis.fauna import SHELTER
from genesis.life_benchmark import BenchmarkPair, live_observation, evaluate_pair
from genesis.life_seeds import LifeSeeds
from genesis.rest_trial import REST
from genesis.state_trial import object_cue
from genesis.water_trial import Vessel


class ComfortTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=26,seeds=LifeSeeds.fixed())
        self.env = self.pair.env
        self.env.lion.health = self.env.cat.health = 0.

    def test_furniture_and_unchanged_resources(self):
        e = self.env
        old = BenchmarkPair(version=25,seeds=LifeSeeds.fixed()).env
        self.assertIs(type(e),ComfortHabitat)
        self.assertIs(type(self.pair.subjects[0].bot),ComfortLearner)
        self.assertEqual(len(e.bodies),2)
        self.assertEqual(len(e.beds),2)
        self.assertEqual(len(e.chairs),2)
        self.assertEqual(len({o.cell for o in e.beds+e.chairs}),4)
        self.assertTrue(all(o.cell in SHELTER and not o.portable for o in (*e.beds,*e.chairs,e.table)))
        self.assertEqual(e.table.kind,TABLE)
        self.assertEqual(e.food,old.food)
        self.assertEqual(e.food_remaining(),old.food_remaining())
        self.assertEqual(e.water_balance(),old.water_balance())
        self.assertEqual(e.tree_cells,old.tree_cells)
        self.assertEqual(live_observation(self.pair,"test")["experiment_version"],26)
        self.assertFalse(any(isinstance(o,MaterialObject) for o in old.objects.values()))
        self.assertEqual(len(old.beds),1)
        self.assertEqual(len(old.chairs),1)

    def test_both_can_rest_on_independent_furniture(self):
        e = self.env
        for i,b in enumerate(e.bodies):
            b.position = e.beds[i].cell
            b.fatigue = .8
        self.assertEqual([e.surface(i) for i in range(2)],["bed","bed"])
        e.step((REST,REST))
        self.assertTrue(all(b.sleeping for b in e.bodies))
        self.assertEqual([c["sleep_ticks_on_bed"] for c in e.rest_counters],[1,1])
        self.assertEqual([e.comfort_counters[i][f"bed_{e.beds[i].id}_sleep_ticks"] for i in range(2)],[1,1])
        for i,b in enumerate(e.bodies):
            b.sleeping = False
            b.fatigue = .4
            b.position = e.chairs[i].cell
        self.assertEqual([e.surface(i) for i in range(2)],["chair","chair"])
        e.step((REST,REST))
        self.assertEqual([c["awake_rest_ticks_on_chair"] for c in e.rest_counters],[1,1])

    def test_loose_food_can_be_put_on_table_and_retrieved_from_other_seat(self):
        e = self.env
        start = e.food_remaining()
        source = next(cell for cell,n in e.food.items() if n)
        e.bodies[0].position = source
        e.apply_object_action(0,GATHER)
        self.assertIsNotNone(e.held(0))
        e.bodies[0].position = e.chairs[0].cell
        e.focus[0] = e.table.id
        e.apply_object_action(0,DROP)
        stored, = e.table_items()
        self.assertEqual(stored.portions,1)
        self.assertEqual(stored.height,TABLE_HEIGHT)
        self.assertEqual(e.food_remaining(),start)
        self.assertGreaterEqual(e.shelter_stock(),1)
        self.assertEqual(e.comfort_counters[0]["table_placements"],1)
        e.bodies[1].position = e.chairs[1].cell
        e.focus[1] = stored.id
        self.assertTrue(e.reachable(1,stored))
        e.apply_object_action(1,TAKE)
        self.assertIs(e.held(1),stored)
        self.assertIsNone(stored.supported_by)
        self.assertFalse(e.table_items())
        self.assertEqual(e.food_remaining(),start)

    def test_water_can_be_placed_without_spilling(self):
        e = self.env
        vessel = next(o for o in e.objects.values() if isinstance(o,Vessel))
        vessel.cell = e.chairs[1].cell
        e.bodies[0].position = e.chairs[1].cell
        e.focus[0] = vessel.id
        e.apply_object_action(0,TAKE)
        amount = e.take_source(500)
        vessel.change_water(amount)
        e.focus[0] = e.table.id
        e.apply_object_action(0,DROP)
        self.assertIn(vessel,e.table_items())
        self.assertEqual(vessel.water_ml,500)
        e.bodies[1].position = e.chairs[0].cell
        e.focus[1] = vessel.id
        self.assertGreater(e.drink_water(1),0.)
        self.assertEqual(vessel.water_ml,0)
        self.assertEqual(e.water_balance(),e.source_initial_ml)

    def test_material_appearance_and_mass_conserving_fracture(self):
        e = self.env
        long = next(o for o in e.objects.values() if isinstance(o,MaterialObject) and o.kind == STICK and o.length_m >= 1.2)
        short = next(o for o in e.objects.values() if isinstance(o,MaterialObject) and o.kind == STICK and o.length_m < .6)
        self.assertNotEqual(object_cue(long),object_cue(short))
        old_mass, old_length = long.mass,long.length_m
        original = set(e.objects)
        e._impact(0,STRIKE,long,2*long.fracture_energy)
        self.assertTrue(long.fractured)
        fragment, = [e.objects[i] for i in set(e.objects)-original]
        self.assertTrue(isclose(long.mass+fragment.mass,old_mass))
        self.assertTrue(isclose(long.length_m+fragment.length_m,old_length))
        self.assertTrue(e.contact_summary()["comfort_trial"]["material_mass_conserved"])
        self.assertEqual(e.comfort_counters[0]["material_fragments"],1)

    def test_long_objects_do_not_fit_on_table(self):
        e = self.env
        branch = next(o for o in e.objects.values() if isinstance(o,MaterialObject) and o.kind == STICK and o.length_m >= 1.2)
        branch.cell = e.chairs[0].cell
        e.bodies[0].position = branch.cell
        e.focus[0] = branch.id
        e.apply_object_action(0,TAKE)
        self.assertIs(e.held(0),branch)
        e.focus[0] = e.table.id
        e.apply_object_action(0,DROP)
        self.assertIsNone(branch.supported_by)
        self.assertEqual(branch.height,0.)

    def test_matching_version_evaluation_does_not_change_models(self):
        for _ in range(25):
            self.pair.tick()
        bots = [s.bot for s in self.pair.subjects]
        before = [b.snapshot() for b in bots]
        result = evaluate_pair(bots,episodes=1)
        self.assertEqual(len(result),2)
        self.assertEqual([b.snapshot() for b in bots],before)
