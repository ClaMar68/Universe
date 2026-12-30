import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from genesis.learning import (
    ACTIONS, BOND, OFFSPRING, ORIENT, SIGNAL, Drives, Learner,
    SharedHabitat, TRIAL_STEPS, CUE_NONE, CUE_SEEN, CUE_SMELLED, CUE_REMEMBERED,
)
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, frame_statistics, run_benchmark


class LearningTests(unittest.TestCase):
    def test_independent_memory_and_reproducibility(self):
        pair, replica = BenchmarkPair(experimental=False), BenchmarkPair(experimental=False)
        adam, eva = [s.bot for s in pair.subjects]
        self.assertIsNot(adam.weights, eva.weights)
        self.assertIsNot(pair.env.bodies[0].memory, pair.env.bodies[1].memory)
        self.assertIsNot(adam.visits, eva.visits)
        self.assertIsNot(adam.observations, eva.observations)
        self.assertIsNot(pair.env.bodies[0], pair.env.bodies[1])
        self.assertNotEqual(pair.env.bodies[0].position, pair.env.bodies[1].position)
        self.assertFalse(adam.weights)
        self.assertFalse(pair.env.bodies[0].memory.cells)
        self.assertFalse(eva.weights)
        self.assertFalse(pair.env.bodies[1].memory.cells)
        for _ in range(500):
            pair.tick()
            replica.tick()
        self.assertEqual(adam.snapshot(), replica.subjects[0].bot.snapshot())
        self.assertEqual(eva.snapshot(), replica.subjects[1].bot.snapshot())
        self.assertNotEqual(adam.weights, eva.weights)
        self.assertEqual(pair.env.food, replica.env.food)

    def test_q_learning_updates_from_consequence(self):
        bot = Learner("test", 42, Drives(curiosity=0))
        env = self.adjacent()
        env.water = {env.bodies[0].position}
        state = env.observe(0)
        after = state[:1]+(0,)+state[2:]
        bot.learn(state, 5, .2, after, False)
        self.assertAlmostEqual(bot.value(state, 5), .05)
        self.assertEqual(bot.visits[(state, 5)], 1)
        self.assertEqual(bot.decisions, 1)
        self.assertEqual(bot.action(state, training=False), 5)
        bot.learn(state, 5, -.4, after, True)
        self.assertLess(bot.value(state, 5), 0.)

    def adjacent(self, drives=None):
        habitat = SharedHabitat(123, drives=drives)
        habitat.bodies[0].position, habitat.bodies[1].position = (4, 4), (5, 4)
        habitat.bodies[0].heading, habitat.bodies[1].heading = 1, 3
        return habitat

    def test_shared_food_and_observation(self):
        habitat = self.adjacent()
        habitat.food = {(4, 4): 1}
        self.assertEqual(len(habitat.observe(0)), 20)
        self.assertEqual(habitat.peer_cue(0), 1)
        self.assertEqual(habitat.peer_cue(1), 3)
        self.assertEqual(habitat.observe(1)[5], 3)
        old = habitat.bodies[0].hunger
        habitat.step((ACTIONS.index("eat"), ACTIONS.index("rest")))
        self.assertLess(habitat.bodies[0].hunger, old)
        self.assertEqual(habitat.food[(4, 4)], 0)
        self.assertEqual(habitat.observe(1)[5], 4)
        for _ in range(10):
            habitat.step((6, 6))
            self.assertEqual(habitat.food[(4, 4)], 0)

    def test_simultaneous_collision_and_swap(self):
        env = SharedHabitat(12)
        env.bodies[0].position, env.bodies[1].position = (2, 2), (4, 2)
        env.step((1, 3))
        self.assertEqual([b.position for b in env.bodies], [(2, 2), (4, 2)])
        env.bodies[1].position = (3, 2)
        env.step((1, 3))
        self.assertEqual([b.position for b in env.bodies], [(2, 2), (3, 2)])

    def test_no_reset_at_former_trial_limit_or_death(self):
        pair = BenchmarkPair(experimental=False)
        env = pair.env
        for cell in env.food:
            env.food[cell] = 0
        env.bodies[0].health = 0.
        pair.tick()
        self.assertIs(pair.env, env)
        self.assertEqual(pair.subjects[0].bot.decisions, 0)
        self.assertEqual(pair.subjects[1].bot.decisions, 1)
        env.ticks = TRIAL_STEPS
        self.assertTrue(pair.tick())
        self.assertIs(pair.env, env)
        self.assertEqual(sum(env.food.values()), 0)
        self.assertFalse(env.bodies[0].alive)
        env.bodies[1].health = 0.
        before = pair.ticks
        self.assertFalse(pair.tick())
        self.assertIs(pair.env, env)
        self.assertEqual(pair.ticks, before)
        self.assertEqual(sum(env.food.values()), 0)

    def test_food_is_monotone_in_real_run(self):
        pair = BenchmarkPair(experimental=False)
        env = pair.env
        remaining = sum(env.food.values())
        for _ in range(1000):
            if not pair.tick():
                break
            self.assertIs(pair.env, env)
            current = sum(env.food.values())
            self.assertLessEqual(current, remaining)
            remaining = current
        self.assertLess(remaining, env.initial_food)
        self.assertFalse(env.finished)

    def test_sight_and_hearing_are_directional_and_local(self):
        env = self.adjacent()
        self.assertEqual(env.contact(0), (1, 0, 4))
        env.bodies[1].heading = 1
        self.assertEqual(env.contact(1), (4, 3, 4))
        env.step((SIGNAL, 6))
        self.assertEqual(env.contact(1), (4, 3, 3))
        self.assertEqual(env.contacts[1]["signals_received"], 1)
        env.step((6, ORIENT))
        self.assertEqual(env.bodies[1].heading, 3)
        self.assertEqual(env.contact(1)[0], 3)
        self.assertEqual(env.contacts[1]["oriented_to_peer"], 1)
        env.bodies[0].position, env.bodies[1].position = (0, 0), (8, 8)
        env.step((SIGNAL, 6))
        self.assertEqual(env.contact(1), (4, 3, 4))

    def test_real_signals_are_recorded_in_seeded_run(self):
        pair = BenchmarkPair(experimental=False)
        for _ in range(180):
            if not pair.tick():
                break
        summary = pair.env.contact_summary()
        self.assertGreater(summary["mutual_visible_ticks"], 0)
        for record in summary["individuals"]:
            self.assertGreater(record.get("signals_received", 0), 0)

    def test_third_drive_requires_both_and_affects_learning(self):
        env = self.adjacent()
        before = env.bodies[0].intimacy_need
        env.step((BOND, 6))
        self.assertEqual(env.bond_agreements, 0)
        self.assertEqual(env.last_reproductive_feedback, (0., 0.))
        self.assertGreater(env.bodies[0].intimacy_need, before)
        self.assertEqual(env.observe(1)[13], 1)
        env.step((6, BOND))
        self.assertEqual(env.bond_agreements, 1)
        self.assertEqual(env.bodies[0].intimacy_need, 0.)
        earned = env.last_reproductive_feedback[0]
        self.assertGreater(earned, 0.)
        learner = Learner("no other rewards", 42, Drives(survival=0, curiosity=0))
        state = env.observe(0)
        learner.learn(state, BOND, 0., state, True, reproduction_reward=earned)
        self.assertGreater(learner.value(state, BOND), 0.)
        env.step((OFFSPRING, OFFSPRING))
        self.assertEqual(env.offspring_agreements, 1)
        self.assertEqual(env.bodies[0].offspring_need, 0.)
        self.assertEqual(len(env.bodies), 2)

    def test_zero_reproductive_drive_has_no_motivation_reward(self):
        abstain = Drives(sexual_drive=0., desire_for_children=0., attachment=0.)
        env = self.adjacent([abstain, abstain])
        learner = Learner("low drive", 4, abstain)
        state = env.observe(0)
        self.assertEqual(learner.action_weights(state)[BOND], 1.)
        self.assertGreater(Learner("normal", 4).action_weights(state)[BOND], 1.)
        env.step((BOND, BOND))
        self.assertEqual(env.last_reproductive_feedback, (0., 0.))
        self.assertEqual(env.bodies[0].intimacy_need, 0.)

    def test_evaluation_no_training(self):
        pair = BenchmarkPair(experimental=False)
        for _ in range(150):
            if not pair.tick():
                break
        bots = [s.bot for s in pair.subjects]
        before = [b.snapshot() for b in bots]
        food = pair.env.food.copy()
        result = evaluate_pair(bots, episodes=5)
        self.assertEqual([r["episodes"] for r in result], [5, 5])
        self.assertEqual(before, [b.snapshot() for b in bots])
        self.assertEqual(food, pair.env.food)

    def test_report_and_serialized_models(self):
        with tempfile.TemporaryDirectory() as output:
            with contextlib.redirect_stdout(io.StringIO()):
                from genesis.life_seeds import LifeSeeds
                report = run_benchmark(output, 1000, progress=False, seeds=LifeSeeds.fixed())
            root = Path(output)/"life-test"/"headless"/report["run_id"]
            self.assertEqual(report, json.loads((root/"report.json").read_text()))
            self.assertEqual(report["mode"], "headless")
            self.assertEqual(report["seeds"], LifeSeeds.fixed().snapshot())
            self.assertEqual(json.loads((root/"run.json").read_text())["seeds"], report["seeds"])
            self.assertGreater(report["training_world_ticks"], 0)
            self.assertLessEqual(report["training_world_ticks"], 1000)
            self.assertLessEqual(report["contacts"]["remaining_food"], report["contacts"]["food_regrowth"]["total_food_supplied"])
            self.assertTrue(report["contacts"]["food_regrowth"]["conserved"])
            self.assertEqual(report["actual_total_decisions"], sum(x["decisions"] for x in report["bots"]))
            for item in report["bots"]:
                path = root/(item["name"].lower()+"-model.json")
                saved = json.loads(path.read_text())
                self.assertGreater(item["decisions"], 0)
                self.assertLessEqual(item["decisions"], report["training_world_ticks"])
                self.assertEqual(saved["decisions"], item["decisions"])
                self.assertEqual(item["model_file_bytes"], path.stat().st_size)
                self.assertGreater(len(saved["weights"]), 0)
                self.assertGreater(len(item["spatial_memory"]), 0)

    def test_limited_senses_and_independent_spatial_memory(self):
        env = self.adjacent()
        env.food, env.water = {(8, 8): 2}, {(8, 8)}
        body = env.bodies[0]
        body.position, body.heading = (0, 0), 0
        env.observe(0)
        self.assertEqual(body.resource_cues, ((4, 4, CUE_NONE), (4, 4, CUE_NONE)))
        self.assertNotIn((8, 8), body.memory.cells)
        self.assertFalse(env.bodies[1].memory.cells)
        body.position, body.heading = (8, 5), 2
        env.observe(0)
        self.assertEqual(body.resource_cues, ((2, 2, CUE_SEEN), (2, 2, CUE_SEEN)))
        self.assertIn((8, 8), body.memory.food)
        self.assertIn((8, 8), body.memory.water)
        body.heading = 0
        env.observe(0)
        self.assertEqual(body.resource_cues, ((2, 2, CUE_REMEMBERED), (2, 2, CUE_REMEMBERED)))
        env.food[(8, 8)] = 0
        env.observe(0)
        self.assertIn((8, 8), body.memory.food)
        body.heading = 2
        env.observe(0)
        self.assertNotIn((8, 8), body.memory.food)
        self.assertEqual(body.resource_cues[0], (4, 4, CUE_NONE))
        self.assertFalse(env.bodies[1].memory.cells)

    def test_smell_behind_does_not_supply_exact_coordinates_or_water_map(self):
        env = self.adjacent()
        env.food, env.water = {(4, 6): 1}, {(4, 6)}
        env.bodies[0].heading = 0
        env.observe(0)
        body = env.bodies[0]
        self.assertEqual(body.resource_cues[0], (2, 2, CUE_SMELLED))
        self.assertEqual(body.resource_cues[1], (4, 4, CUE_NONE))
        self.assertNotIn((4, 6), body.memory.cells)

    def test_learned_features_transfer_across_headings_and_unrelated_peer_state(self):
        bot = Learner("test", 42, Drives(curiosity=0))
        env = self.adjacent()
        state = list(env.observe(0))
        state[5:10] = [1, 1, 4, 3, 4]
        state[14:18] = [1, 1, CUE_SEEN, CUE_SEEN]
        state[19] = 0
        state = tuple(state)
        rotated = list(state)
        rotated[5:7] = [2, 2]
        rotated = tuple(rotated)
        self.assertEqual(bot.action_values(state), [0.]*len(ACTIONS))
        bot.learn(state, 1, .2, state, True)
        self.assertGreater(bot.value(rotated, 2), bot.value(rotated, 0))
        self.assertGreater(bot.value(rotated, 2), 0.)
        different_peer = list(rotated)
        different_peer[7:10] = [3, 1, 3]
        self.assertGreater(bot.value(tuple(different_peer), 2), 0.)

    def test_urgent_untrained_bots_still_choose_all_actions(self):
        env = self.adjacent()
        body = env.bodies[0]
        body.hunger = body.thirst = body.fatigue = 1.
        state = env.observe(0)
        bot = Learner("untrained", 42)
        self.assertEqual(bot.action_weights(state), [1.]*len(ACTIONS))
        self.assertEqual({bot.action(state) for _ in range(500)}, set(range(len(ACTIONS))))

    def test_slower_metabolism_and_no_immortality(self):
        env = self.adjacent()
        env.food.clear()
        env.water.clear()
        for _ in range(180):
            env.step((6, 6))
        self.assertTrue(all(b.alive for b in env.bodies))
        previous_health = [b.health for b in env.bodies]
        for _ in range(2000):
            if env.finished:
                break
            env.step(tuple(6 if b.alive else None for b in env.bodies))
        self.assertTrue(env.finished)
        self.assertTrue(all(b.health == 0. for b in env.bodies))
        self.assertTrue(all(h > 0. for h in previous_health))
        self.assertEqual(sum(env.food.values()), 0)

    def test_real_learning_uses_resources_without_refill(self):
        pair = BenchmarkPair(experimental=False)
        for _ in range(1200):
            if not pair.tick():
                break
        env = pair.env
        for i, body in enumerate(env.bodies):
            self.assertTrue(body.alive)
            self.assertGreater(env.contacts[i]["food_eaten"], 3)
            self.assertGreater(env.contacts[i]["water_drunk"], 3)
            self.assertGreater(len(body.memory.cells), 0)
        self.assertEqual(sum(env.food.values())+sum(c["food_eaten"] for c in env.contacts), env.initial_food)

    def test_seeded_long_run_can_exhaust_resources_and_die(self):
        pair = BenchmarkPair(experimental=False)
        for _ in range(12000):
            if not pair.tick():
                break
        env = pair.env
        self.assertTrue(env.finished)
        self.assertEqual(sum(env.food.values()), 0)
        self.assertEqual(sum(c["food_eaten"] for c in env.contacts), env.initial_food)
        self.assertTrue(all(b.cumulative_damage["hunger"] > .9 for b in env.bodies))
        self.assertTrue(all(b.ticks > 1200 for b in env.bodies))
        self.assertFalse(pair.tick())

    def test_frame_measurements(self):
        stats = frame_statistics([.01]*19+[.05])
        self.assertAlmostEqual(stats["mean_fps"], 20/.24)
        self.assertAlmostEqual(stats["p95_frame_ms"], 10.)
        self.assertAlmostEqual(stats["max_frame_ms"], 50.)
        with self.assertRaises(ValueError):
            frame_statistics([])
