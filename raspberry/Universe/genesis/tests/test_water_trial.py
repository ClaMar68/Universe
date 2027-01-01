import json
import unittest
from dataclasses import replace
from random import Random

from genesis.causal_trial import CausalHabitat
from genesis.experiment import TAKE, DROP, THROW, STRIKE
from genesis.fauna import WATER_CELL, SHELTER
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.water_trial import WaterHabitat, WaterLearner, WaterSession, Vessel, DIP, POUR, SOURCE_ML, CAPACITY_ML, DRY_MASS


class WaterTests(unittest.TestCase):
    def setUp(self):
        self.env = WaterHabitat(123)
        self.env.cat.health = self.env.lion.health = 0.
        self.env.bodies[0].position = WATER_CELL
        self.env.bodies[1].position = (8, 8)
        self.shells = [o for o in self.env.objects.values() if isinstance(o, Vessel)]
        self.first, self.second = self.shells[:2]

    def balance(self):
        self.assertEqual(self.env.water_balance(), SOURCE_ML)

    def take(self, i, obj):
        self.env.bodies[i].position = obj.cell
        self.env.focus[i] = obj.id
        self.env.apply_object_action(i, TAKE)
        self.assertIs(self.env.held(i), obj)

    def fill(self):
        self.take(0, self.first)
        self.env.apply_object_action(0, DIP)
        self.assertEqual(self.first.water_ml, CAPACITY_ML)
        self.balance()

    def test_world_and_no_preinstalled_knowledge(self):
        base = CausalHabitat(123)
        self.assertEqual(self.env.food, base.food)
        self.assertEqual(self.env.food_remaining(), 50)
        self.assertEqual(len(self.shells), 6)
        self.assertTrue(all(o.water_ml == 0 for o in self.shells))
        self.assertEqual(self.env.source_initial_ml, SOURCE_ML)
        self.assertIsInstance(BenchmarkPair(version=13).env, WaterHabitat)
        bot = WaterLearner("Adam", 1)
        state = self.env.observe(0)
        view = self.env.planning_perception(0, state)
        bot.session.perceive(view)
        self.assertIsNone(bot.water_choice(state, view, bot.session))
        self.balance()

    def test_fill_mass_and_capacity(self):
        self.fill()
        self.assertAlmostEqual(self.first.mass, DRY_MASS+CAPACITY_ML/1000)
        self.env.apply_object_action(0, DIP)
        self.assertEqual(self.first.water_ml, CAPACITY_ML)
        self.assertEqual(self.env.source_ml, SOURCE_ML-CAPACITY_ML)
        for _ in range(10):
            self.env.can_drink(0)
            self.env.observe(0)
        self.balance()

    def test_transport_shared_water_and_deposit(self):
        self.fill()
        cell = min(SHELTER)
        self.env.bodies[0].position = cell
        self.env.apply_object_action(0, DROP)
        self.assertIsNone(self.env.held(0))
        self.assertEqual(self.env.shelter_water(), CAPACITY_ML)
        self.assertEqual(self.env.water_individuals[0]["water_deposited_in_shelter_ml"], CAPACITY_ML)
        self.env.bodies[0].position = (8, 8)
        self.env.bodies[1].position = cell
        self.env.focus[1] = self.first.id
        self.assertTrue(self.env.can_drink(1))
        self.assertAlmostEqual(self.env.drink_water(1), .46)
        self.assertEqual(self.env.shelter_water(), 0)
        self.assertEqual(self.env.water_individuals[1]["vessel_drunk_ml"], CAPACITY_ML)
        self.balance()

    def test_pour_and_overflow_not_created(self):
        self.fill()
        self.env.focus[0] = self.second.id
        self.env.apply_object_action(0, POUR)
        self.assertEqual(self.first.water_ml, 0)
        self.assertEqual(self.second.water_ml, CAPACITY_ML)
        self.env.apply_object_action(0, DIP)
        self.env.focus[0] = self.second.id
        self.env.apply_object_action(0, POUR)
        self.assertEqual(self.first.water_ml, CAPACITY_ML)
        self.assertEqual(self.second.water_ml, CAPACITY_ML)
        self.balance()

    def test_throw_and_fracture(self):
        self.fill()
        self.env.apply_object_action(0, THROW)
        self.assertEqual(self.first.water_ml, 0)
        self.assertEqual(self.env.water_totals["spilled_ml"], CAPACITY_ML)
        self.take(0, self.second)
        self.env.apply_object_action(0, DIP)
        self.env._impact(0, STRIKE, self.second, 8.)
        self.assertTrue(self.second.fractured)
        self.assertEqual(self.second.water_ml, 0)
        self.env.apply_object_action(0, DIP)
        self.assertEqual(self.second.water_ml, 0)
        self.balance()

    def test_animals_and_finite_source(self):
        self.assertAlmostEqual(self.env.drink_animal(self.env.cat), .46)
        self.assertAlmostEqual(self.env.drink_animal(self.env.lion), .46)
        self.assertEqual(self.env.source_ml, SOURCE_ML-1100)
        self.env.water_totals["animal_drunk_ml"] += self.env.take_source(SOURCE_ML)
        self.assertFalse(self.env.can_drink(0))
        self.assertEqual(self.env.drink_water(0), 0)
        self.assertEqual(self.env.drink_animal(self.env.cat), 0)
        self.assertNotIn(WATER_CELL, self.env.water)
        self.balance()

    def test_evidence_gates_transport_planning(self):
        bot = WaterLearner("Adam", 1)
        self.fill()
        state = self.env.observe(0)
        view = self.env.planning_perception(0, state)
        self.assertIsNone(bot.water_choice(state, view, bot.session))
        for effect in self.env.last_effects[0]:
            bot.see_demonstration(effect)
        self.assertTrue(bot.knows("vessel_filled"))
        bot.session.perceive(view)
        choice = bot.water_choice(state, view, bot.session)
        self.assertIsNotNone(choice)
        self.assertEqual(choice[0].cue, "liquid_probe")
        self.env.bodies[0].position = (8, 8)
        self.env.bodies[0].thirst = .5
        state = self.env.observe(0)
        view = self.env.planning_perception(0, state)
        self.assertEqual(bot.water_choice(state, view, bot.session)[0].action, 5)
        self.assertFalse(bot.knows("vessel_water_drunk"))
        self.env.drink_water(0)
        self.assertTrue(any(e[-1] == "vessel_water_drunk" for e in self.env.last_effects[0]))
        self.balance()

    def test_continuous_world_and_report(self):
        pair = BenchmarkPair(version=13)
        for _ in range(550):
            if not pair.tick():
                break
            self.assertEqual(pair.env.water_balance(), SOURCE_ML)
            self.assertEqual(pair.env.food_remaining()+sum(c["food_eaten"] for c in pair.env.contacts)
                             +pair.env.animal_rations_eaten, 50)
        report = json.loads(json.dumps(pair.env.contact_summary(), allow_nan=False))
        self.assertTrue(report["water_trial"]["conserved"])
        self.assertEqual(report["water_trial"]["initial_ml"], SOURCE_ML)

    def test_frozen_evaluation(self):
        bots = [WaterLearner("Adam", 1), WaterLearner("Eva", 2)]
        before = [bot.snapshot() for bot in bots]
        result = evaluate_pair(bots, episodes=1)
        self.assertEqual([bot.snapshot() for bot in bots], before)
        self.assertEqual(len(result), 2)


if __name__ == "__main__":
    unittest.main()
