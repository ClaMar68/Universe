import unittest

from genesis.discovery import (
    DiscoveryHabitat, DiscoveryLearner, WATCH_PEER, CAT_ALERT_TICKS,
    DANGER_MEMORY_TICKS, RESOURCE_MEMORY_TICKS,
)
from genesis.fauna import SHELTER, DOOR_IN, DOOR_OUT, WATER_CELL
from genesis.learning import Drives
from genesis.life_benchmark import BenchmarkPair, evaluate_pair


class DiscoveryTests(unittest.TestCase):
    def controlled(self):
        env = DiscoveryHabitat(123)
        env.food.clear()
        env.objects.clear()
        env.bodies[0].position, env.bodies[1].position = (3, 4), (4, 4)
        env.bodies[0].heading, env.bodies[1].heading = 1, 3
        env.cat.position, env.lion.position = (7, 7), (8, 8)
        return env

    def test_curiosity_weights_watch_without_forcing_action(self):
        state = self.controlled().observe(0)
        low = DiscoveryLearner("low", 1, Drives(curiosity=0.))
        high = DiscoveryLearner("high", 1, Drives(curiosity=1.))
        self.assertEqual(len(state), 49)
        self.assertEqual(len(high.action_weights(state)), 25)
        self.assertGreater(high.action_weights(state)[WATCH_PEER], low.action_weights(state)[WATCH_PEER])
        self.assertTrue(all(weight > 0 for weight in high.action_weights(state)))
        self.assertFalse(high.weights)

    def test_witness_drinking_and_reproduce_effect(self):
        env = self.controlled()
        observer = DiscoveryLearner("observer", 1)
        env.bodies[1].thirst = .8
        env.step((WATCH_PEER, 5))
        demo = (5, 0, 0, 0, 0, 0, "consumed_water")
        self.assertIn(demo, env.last_demonstrations[0])
        self.assertEqual(env.social_contacts[0]["watch_with_demonstration"], 1)
        self.assertEqual(env.social_contacts[0]["witnessed_water"], 1)
        self.assertIn(WATER_CELL, env.social_sites[0]["water"])
        self.assertFalse(env.social_sites[1]["water"])
        for effect in env.last_demonstrations[0]:
            observer.see_demonstration(effect)
        self.assertEqual(observer.observed_resources[5], 1)
        self.assertFalse(observer.weights)
        env.bodies[0].thirst = .8
        state = env.observe(0)
        feedback = env.step((5, 6))
        observer.learn_experiment(state, 5, feedback[0], env.observe(0), False, 0., env.last_effects[0])
        self.assertEqual(observer.reproduced_demonstrations[demo], 1)
        self.assertEqual(observer.outcome_successes[observer.outcome_key(state, 5)], 1)

    def test_food_witness_behind_wall_not_transmitted(self):
        env = self.controlled()
        env.bodies[0].position = (1, 0)
        env.bodies[1].position = (2, 0)
        env.food[(2, 0)] = 2
        env.step((WATCH_PEER, 4))
        self.assertEqual(env.contacts[1]["food_eaten"], 1)
        self.assertEqual(env.food_remaining(), 1)
        self.assertFalse(env.last_demonstrations[0])
        self.assertFalse(env.social_sites[0]["food"])
        self.assertEqual(env.social_contacts[0]["watch_successes"], 0)

    def test_passive_sight_witnesses_visible_eating_without_transfer(self):
        env = self.controlled()
        env.food[(4, 4)] = 2
        env.step((6, 4))
        self.assertEqual(env.social_contacts[0]["witnessed_food"], 1)
        self.assertIn((4, 4), env.social_sites[0]["food"])
        self.assertEqual(env.contacts[0]["food_eaten"], 0)
        self.assertEqual(env.food_remaining(), 1)
        self.assertFalse(env.social_sites[1]["food"])
        env.ticks += RESOURCE_MEMORY_TICKS
        self.assertEqual(env.resource_cue(0, "food"), (4, 4))

    def test_repeated_failure_lowers_preference_but_not_forbidden(self):
        env = self.controlled()
        env.bodies[0].position = (7, 0)
        bot = DiscoveryLearner("a", 9)
        state = env.observe(0)
        before = bot.action_weights(state)[5]
        for _ in range(8):
            bot.learn_experiment(state, 5, -.01, state, False, 0., [])
        self.assertEqual(bot.failure_streak[bot.outcome_key(state, 5)], 8)
        self.assertGreater(bot.action_weights(state)[5], 0.)
        self.assertLess(bot.action_weights(state)[5], before)
        env.bodies[0].position = (3, 4)
        valid = env.observe(0)
        self.assertNotEqual(bot.outcome_key(state, 5), bot.outcome_key(valid, 5))
        self.assertEqual(bot.failure_streak[bot.outcome_key(valid, 5)], 0)

    def test_danger_only_from_real_attack_and_local_witness(self):
        env = self.controlled()
        env.bodies[0].position = (4, 3)
        env.bodies[1].position = (5, 3)
        env.lion.position = (5, 3)
        env.lion.hunger = .9
        self.assertFalse(env.danger_memory[0])
        self.assertFalse(env.danger_memory[1])
        env.step((WATCH_PEER, 6))
        self.assertEqual(env.fauna_contacts[1]["lion_attacks"], 1)
        self.assertEqual(env.danger_memory[1][(5, 3)][0], 2)
        self.assertEqual(env.danger_memory[0][(5, 3)][0], 1)
        self.assertEqual(env.social_contacts[0]["witnessed_attack"], 1)
        env.lion.position = (8, 8)
        self.assertEqual(env.observe(0)[-1], 1)
        env.ticks += DANGER_MEMORY_TICKS
        self.assertEqual(env.danger_cue(0), (4, 4, 0))
        self.assertEqual(env.observe(0)[-1], 1)
        self.assertEqual(env.observe(1)[-1], 2)

    def test_cat_stays_after_flight_instead_of_oscillating(self):
        env = self.controlled()
        env.cat.position = env.lion.position = DOOR_OUT
        env.cat.memory_shelter = True
        env.tick_animal(env.cat, [0., 0.])
        self.assertEqual(env.cat.position, DOOR_IN)
        for _ in range(50):
            env.ticks += 1
            env.tick_animal(env.cat, [0., 0.])
            self.assertIn(env.cat.position, SHELTER)
        self.assertEqual(env.cat.counters["shelter_entries"], 1)
        self.assertEqual(env.cat.behavior, "sheltering")
        env.lion.position = (8, 8)
        for _ in range(CAT_ALERT_TICKS+1):
            env.ticks += 1
            env.tick_animal(env.cat, [0., 0.])
        self.assertLessEqual(env.cat_alert_until, env.ticks)

    def test_long_run_and_frozen_evaluation(self):
        pair = BenchmarkPair(version=7)
        for _ in range(1600):
            if not pair.tick():
                break
        env = pair.env
        bots = [subject.bot for subject in pair.subjects]
        self.assertTrue(all(isinstance(bot, DiscoveryLearner) for bot in bots))
        self.assertEqual(env.food_remaining()+sum(c["food_eaten"] for c in env.contacts)+env.animal_rations_eaten, 50)
        self.assertEqual(env.water, {WATER_CELL})
        self.assertNotIn(env.lion.position, SHELTER)
        self.assertGreater(sum(c["watch_successes"] for c in env.social_contacts), 0)
        self.assertGreater(sum(sum(b.observed_resources.values()) for b in bots), 0)
        self.assertIsNot(bots[0].outcome_attempts, bots[1].outcome_attempts)
        snapshots = [bot.snapshot() for bot in bots]
        self.assertTrue(all(s["schema"] == "genesis-feature-q-v7-discovery" for s in snapshots))
        evaluate_pair(bots, episodes=1)
        self.assertEqual([bot.snapshot() for bot in bots], snapshots)


if __name__ == "__main__":
    unittest.main()
