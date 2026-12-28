import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from genesis.learning import (
    ACTIONS, BOND, OFFSPRING, ORIENT, SIGNAL, Drives, Learner,
    SharedHabitat, TRIAL_STEPS,
)
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, frame_statistics, run_benchmark


class LearningTests(unittest.TestCase):
    def test_independent_memory_and_reproducibility(self):
        pair, replica = BenchmarkPair(), BenchmarkPair()
        adam, eva = [s.bot for s in pair.subjects]
        self.assertIsNot(adam.q, eva.q)
        self.assertIsNot(adam.visits, eva.visits)
        self.assertIsNot(adam.observations, eva.observations)
        self.assertIsNot(pair.env.bodies[0], pair.env.bodies[1])
        self.assertNotEqual(pair.env.bodies[0].position, pair.env.bodies[1].position)
        self.assertFalse(adam.q)
        self.assertFalse(eva.q)
        for _ in range(500):
            pair.tick()
            replica.tick()
        self.assertEqual(adam.snapshot(), replica.subjects[0].bot.snapshot())
        self.assertEqual(eva.snapshot(), replica.subjects[1].bot.snapshot())
        self.assertNotEqual(adam.q, eva.q)
        self.assertEqual(pair.env.food, replica.env.food)

    def test_q_learning_updates_from_consequence(self):
        bot = Learner("test", 42, Drives(curiosity=0))
        state = (0, 1, 2, 0, 1, 4, 4, 3, 0, 4, 0, 0, 0, 0)
        after = (0, 0, 2, 0, 1, 4, 4, 3, 0, 4, 0, 0, 0, 0)
        bot.learn(state, 5, .2, after, False)
        self.assertAlmostEqual(bot.q[state][5], .04)
        self.assertEqual(bot.visits[(state, 5)], 1)
        self.assertEqual(bot.decisions, 1)
        self.assertEqual(bot.action(state, training=False), 5)
        bot.learn(state, 5, -.4, after, True)
        self.assertLess(bot.q[state][5], 0.)

    def adjacent(self, drives=None):
        habitat = SharedHabitat(123, drives=drives)
        habitat.bodies[0].position, habitat.bodies[1].position = (4, 4), (5, 4)
        habitat.bodies[0].heading, habitat.bodies[1].heading = 1, 3
        return habitat

    def test_shared_food_and_observation(self):
        habitat = self.adjacent()
        habitat.food = {(4, 4): 1}
        self.assertEqual(len(habitat.observe(0)), 14)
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
        pair = BenchmarkPair()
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
        pair = BenchmarkPair()
        env = pair.env
        remaining = sum(env.food.values())
        for _ in range(1000):
            if not pair.tick():
                break
            self.assertIs(pair.env, env)
            current = sum(env.food.values())
            self.assertLessEqual(current, remaining)
            remaining = current
        self.assertTrue(env.finished)
        self.assertLess(remaining, env.initial_food)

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
        pair = BenchmarkPair()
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
        self.assertEqual(env.observe(1)[-1], 1)
        env.step((6, BOND))
        self.assertEqual(env.bond_agreements, 1)
        self.assertEqual(env.bodies[0].intimacy_need, 0.)
        earned = env.last_reproductive_feedback[0]
        self.assertGreater(earned, 0.)
        learner = Learner("no other rewards", 42, Drives(survival=0, curiosity=0))
        state = env.observe(0)
        learner.learn(state, BOND, 0., state, True, reproduction_reward=earned)
        self.assertGreater(learner.q[state][BOND], 0.)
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
        pair = BenchmarkPair()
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
                report = run_benchmark(output, 1000, progress=False)
            root = Path(output)/"life-test"/"headless"
            self.assertEqual(report, json.loads((root/"report.json").read_text()))
            self.assertEqual(report["mode"], "headless")
            self.assertGreater(report["training_world_ticks"], 0)
            self.assertLessEqual(report["training_world_ticks"], 1000)
            self.assertLessEqual(report["contacts"]["remaining_food"], report["contacts"]["initial_food"])
            self.assertEqual(report["actual_total_decisions"], sum(x["decisions"] for x in report["bots"]))
            for item in report["bots"]:
                path = root/(item["name"].lower()+"-model.json")
                saved = json.loads(path.read_text())
                self.assertGreater(item["decisions"], 0)
                self.assertLessEqual(item["decisions"], report["training_world_ticks"])
                self.assertEqual(saved["decisions"], item["decisions"])
                self.assertEqual(item["model_file_bytes"], path.stat().st_size)
                self.assertGreater(len(saved["q"]), 0)

    def test_frame_measurements(self):
        stats = frame_statistics([.01]*19+[.05])
        self.assertAlmostEqual(stats["mean_fps"], 20/.24)
        self.assertAlmostEqual(stats["p95_frame_ms"], 10.)
        self.assertAlmostEqual(stats["max_frame_ms"], 50.)
        with self.assertRaises(ValueError):
            frame_statistics([])
