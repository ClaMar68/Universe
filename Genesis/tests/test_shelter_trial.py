import unittest

from genesis.fauna import SHELTER, WATER_CELL
from genesis.life_benchmark import BenchmarkPair
from genesis.planning import PlanningHabitat, PlanningLearner
from genesis.shelter_trial import ShelterFoodHabitat, SHELTER_FOOD_CELL


class ShelterTrialTests(unittest.TestCase):
    def test_only_one_existing_food_site_moves(self):
        for seed in range(10):
            original = PlanningHabitat(seed)
            variant = ShelterFoodHabitat(seed)
            origin = variant.shelter_food_origin
            self.assertNotIn(origin, SHELTER)
            self.assertIn(SHELTER_FOOD_CELL, SHELTER)
            expected = original.food.copy()
            expected[SHELTER_FOOD_CELL] = expected.pop(origin)
            self.assertEqual(variant.food, expected)
            self.assertEqual(len(variant.food), 6)
            self.assertEqual(sum(cell not in SHELTER for cell in variant.food), 5)
            self.assertEqual(variant.food_remaining(), 50)
            self.assertEqual(variant.initial_food, original.initial_food)
            self.assertEqual(variant.water, {WATER_CELL})
            self.assertEqual([o.snapshot() for o in variant.objects.values()],
                             [o.snapshot() for o in original.objects.values()])
            self.assertEqual([b.position for b in variant.bodies],
                             [b.position for b in original.bodies])
            self.assertEqual([a.snapshot() for a in variant.animals],
                             [a.snapshot() for a in original.animals])
            self.assertEqual(variant.animal_rng.getstate(), original.animal_rng.getstate())

    def test_consumption_and_return_after_depletion_are_measured(self):
        env = ShelterFoodHabitat(123)
        env.bodies[0].position, env.bodies[1].position = (2,1), (7,7)
        env.cat.position, env.lion.position = (8,8), (8,7)
        env.step((3, 6))
        self.assertEqual(env.shelter_trial_counters[0]["entries_with_food"], 1)
        env.step((3, 6))
        self.assertEqual(env.bodies[0].position, SHELTER_FOOD_CELL)
        for _ in range(4):
            env.bodies[0].hunger = .8
            env.step((4, 6))
        self.assertEqual(env.shelter_food_remaining, 0)
        self.assertEqual(env.shelter_trial_counters[0]["shelter_food_eaten"], 4)
        self.assertEqual(env.shelter_food_depleted_tick, env.ticks)
        self.assertEqual(env.shelter_trial_counters[0]["entries_after_depletion"], 0)
        env.step((1, 6))
        env.step((1, 6))
        self.assertNotIn(env.bodies[0].position, SHELTER)
        env.step((3, 6))
        self.assertEqual(env.shelter_trial_counters[0]["entries_after_depletion"], 1)
        self.assertEqual(env.shelter_food_remaining, 0)
        summary = env.contact_summary()["shelter_food_trial"]
        self.assertEqual(summary["remaining_portions"], 0)
        self.assertEqual(summary["individuals"][0]["shelter_food_eaten"], 4)

    def test_default_variant_preserves_independent_v8_learning(self):
        variant = BenchmarkPair(version=8)
        original = BenchmarkPair(shelter_food=False)
        self.assertIsInstance(variant.env, ShelterFoodHabitat)
        self.assertIs(type(original.env), PlanningHabitat)
        for left, right in zip(variant.subjects, original.subjects):
            self.assertIs(type(left.bot), PlanningLearner)
            self.assertEqual(left.bot.snapshot(), right.bot.snapshot())
        self.assertIsNot(variant.subjects[0].bot.session, variant.subjects[1].bot.session)


if __name__ == "__main__":
    unittest.main()
