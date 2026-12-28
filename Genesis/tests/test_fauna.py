import unittest

from genesis.fauna import (
    FaunaHabitat, FaunaLearner, MEAT, WATER_CELL, SHELTER,
    DOOR_IN, DOOR_OUT, TOUCH_ANIMAL, OFFER_FOOD, clear_line,
)
from genesis.life_benchmark import BenchmarkPair


class FaunaTests(unittest.TestCase):
    def controlled(self):
        env = FaunaHabitat(123)
        env.food.clear()
        env.objects.clear()
        env.bodies[0].position, env.bodies[1].position = (4, 4), (5, 4)
        env.cat.position, env.lion.position = (7, 7), (8, 8)
        return env

    def test_exact_finite_food_and_single_water(self):
        for seed in range(10):
            env = FaunaHabitat(seed)
            self.assertEqual(env.food_remaining(), 50)
            self.assertEqual(env.water, {WATER_CELL})
            self.assertEqual(env.contact_summary()["food_breakdown"], {
                "loose_portions": 24, "sealed_portions": 10, "attached_portions": 8,
                "other_object_portions": 0, "meat_portions": 8,
            })
            self.assertEqual(len(env.animals), 2)
            self.assertTrue(all(b.position not in SHELTER for b in env.bodies))
            self.assertTrue(all(env.can_drink(i) for i in range(2)))

    def test_drinking_from_central_pool_bank(self):
        env = self.controlled()
        env.bodies[0].position = (3, 4)
        self.assertEqual(env.observe(0)[4], 1)
        env.bodies[0].thirst = .8
        env.step((5, 6))
        self.assertEqual(env.contacts[0]["water_drunk"], 1)
        self.assertLess(env.bodies[0].thirst, .5)
        env.bodies[0].position = (0, 0)
        self.assertEqual(env.observe(0)[4], 0)
        env.step((5, 6))
        self.assertEqual(env.contacts[0]["water_drunk"], 1)

    def test_shelter_walls_entrance_and_predator_exclusion(self):
        env = self.controlled()
        self.assertEqual(env.neighbor((1, 0), 1), (1, 0))
        self.assertEqual(env.neighbor((0, 1), 2), (0, 1))
        self.assertEqual(env.neighbor(DOOR_OUT, 3), DOOR_IN)
        self.assertFalse(clear_line((2, 0), (1, 0)))
        self.assertTrue(clear_line(DOOR_OUT, DOOR_IN))
        env.bodies[0].position = DOOR_OUT
        env.lion.position = DOOR_OUT
        env.lion.hunger = .8
        env.step((3, 6))
        self.assertEqual(env.bodies[0].position, DOOR_IN)
        self.assertEqual(env.fauna_contacts[0]["shelter_entries"], 1)
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"], 0)
        self.assertFalse(env.lion.position in SHELTER)
        env.move_animal(env.lion, DOOR_IN)
        self.assertNotIn(env.lion.position, SHELTER)
        env.cat.position = DOOR_OUT
        env.move_animal(env.cat, DOOR_IN)
        self.assertIn(env.cat.position, SHELTER)

    def test_cat_contact_and_shared_food_conservation(self):
        env = self.controlled()
        env.cat.position = env.bodies[0].position
        env.cat.hunger = .8
        meat = env.add(MEAT, env.cat.position, .65, .15, portions=4)
        meat.holder = 0
        env.hands[0] = meat.id
        env.step((TOUCH_ANIMAL, 6))
        self.assertEqual(env.fauna_contacts[0]["cat_touched"], 1)
        self.assertGreater(env.cat.trust[0], env.cat.trust[1])
        env.cat.position = env.bodies[0].position
        env.step((OFFER_FOOD, 6))
        self.assertEqual(env.food_remaining(), 3)
        self.assertEqual(env.animal_rations_eaten, 1)
        self.assertEqual(env.fauna_contacts[0]["cat_fed"], 1)
        env.bodies[0].hunger = .8
        env.step((4, 6))
        self.assertEqual(env.food_remaining(), 2)
        self.assertEqual(env.contacts[0]["food_eaten"], 1)

    def test_predator_attack_affects_health_and_learning_feedback(self):
        env = self.controlled()
        env.lion.position = env.bodies[0].position
        env.lion.hunger = .8
        feedback = env.step((6, 6))
        self.assertLess(env.bodies[0].health, .8)
        self.assertLess(feedback[0], -.3)
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"], 1)
        self.assertEqual(env.lion.counters["attacks"], 1)
        self.assertEqual(env.bodies[1].health, 1.)

    def test_local_perception_and_action_dimensions(self):
        env = self.controlled()
        env.bodies[0].position = (8, 0)
        env.bodies[0].heading = 1
        env.cat.position = (0, 0)
        env.lion.position = (0, 1)
        state = env.observe(0)
        self.assertEqual(state[33:39], (4, 4, 4, 4, 4, 4))
        learner = FaunaLearner("Adam", 1)
        self.assertEqual(len(state), 41)
        self.assertEqual(len(learner.action_weights(state)), 24)
        self.assertTrue(all(w > 0 for w in learner.action_weights(state)))
        self.assertEqual(len(learner.action_values(state)), 24)

    def test_long_live_run_conserves_resources_and_preserves_deaths(self):
        pair = BenchmarkPair(version=6)
        for _ in range(1800):
            if not pair.tick():
                break
        env = pair.env
        consumed = sum(c["food_eaten"] for c in env.contacts)+env.animal_rations_eaten
        self.assertEqual(env.food_remaining()+consumed, 50)
        self.assertNotIn(env.lion.position, SHELTER)
        self.assertEqual(env.water, {WATER_CELL})
        self.assertTrue(all(0 <= a.health <= 1 for a in env.animals))
        self.assertTrue(all(s.bot.decisions > 0 for s in pair.subjects))
        self.assertEqual(pair.subjects[0].bot.snapshot()["schema"], "genesis-feature-q-v6-fauna")


if __name__ == "__main__":
    unittest.main()
