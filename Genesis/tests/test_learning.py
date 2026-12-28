import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from genesis.learning import ACTIONS, Drives, Learner, SharedHabitat, TRIAL_STEPS
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, frame_statistics, run_benchmark


class LearningTests(unittest.TestCase):
    def test_independent_memory_and_reproducibility(self):
        pair, replica = BenchmarkPair(), BenchmarkPair()
        adam, eva = [s.bot for s in pair.subjects]
        self.assertIsNot(adam.q, eva.q)
        self.assertIsNot(adam.visits, eva.visits)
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
        state = (0, 1, 2, 0, 1, 4, 4, 3)
        after = (0, 0, 2, 0, 1, 4, 4, 3)
        bot.learn(state, 5, .2, after, False)
        self.assertAlmostEqual(bot.q[state][5], .04)
        self.assertEqual(bot.visits[(state, 5)], 1)
        self.assertEqual(bot.decisions, 1)
        self.assertEqual(bot.action(state, training=False), 5)
        bot.learn(state, 5, -.4, after, True)
        self.assertLess(bot.q[state][5], 0.)

    def test_shared_food_and_observation(self):
        habitat = SharedHabitat(123)
        habitat.bodies[0].position = (4, 4)
        habitat.bodies[1].position = (5, 4)
        habitat.food = {(4, 4): 1}
        self.assertEqual(len(habitat.observe(0)), 8)
        self.assertEqual(habitat.observe(0)[-1], 1)
        self.assertEqual(habitat.observe(1)[-1], 3)
        self.assertEqual(habitat.observe(1)[5], 3)
        old = habitat.bodies[0].hunger
        habitat.step((ACTIONS.index("eat"), ACTIONS.index("rest")))
        self.assertLess(habitat.bodies[0].hunger, old)
        self.assertEqual(habitat.food[(4, 4)], 0)
        self.assertEqual(habitat.observe(1)[5], 4)
        habitat.step((0, 3))
        habitat.step((0, 3))
        habitat.bodies[0].health = 0.
        habitat.step((None, 6))
        self.assertFalse(habitat.bodies[0].alive)
        self.assertGreater(habitat.bodies[1].health, 0)
        habitat.bodies[1].health = 0.
        with self.assertRaises(RuntimeError):
            habitat.step((None, None))

    def test_simultaneous_collision_and_swap(self):
        env = SharedHabitat(12)
        env.bodies[0].position, env.bodies[1].position = (2, 2), (4, 2)
        env.step((1, 3))
        self.assertEqual([b.position for b in env.bodies], [(2, 2), (4, 2)])
        env.bodies[1].position = (3, 2)
        env.step((1, 3))
        self.assertEqual([b.position for b in env.bodies], [(2, 2), (3, 2)])

    def test_episode_reset_only_when_shared_scenario_ends(self):
        pair = BenchmarkPair()
        env = pair.env
        env.bodies[0].health = 0.
        pair.tick()
        self.assertIs(pair.env, env)
        self.assertEqual(pair.subjects[0].bot.decisions, 0)
        self.assertEqual(pair.subjects[1].bot.decisions, 1)
        env.ticks = TRIAL_STEPS
        pair.tick()
        self.assertIsNot(pair.env, env)
        self.assertEqual(pair.episodes, 1)
        self.assertEqual(pair.subjects[0].deaths, 1)
        self.assertTrue(all(b.alive for b in pair.env.bodies))

    def test_evaluation_no_training(self):
        pair = BenchmarkPair()
        for _ in range(1500):
            pair.tick()
        bots = [s.bot for s in pair.subjects]
        before = [b.snapshot() for b in bots]
        result = evaluate_pair(bots, episodes=5)
        self.assertEqual([r["episodes"] for r in result], [5, 5])
        self.assertEqual(before, [b.snapshot() for b in bots])

    def test_report_and_serialized_models(self):
        with tempfile.TemporaryDirectory() as output:
            with contextlib.redirect_stdout(io.StringIO()):
                report = run_benchmark(output, 1000, progress=False)
            root = Path(output)/"life-test"/"headless"
            self.assertEqual(report, json.loads((root/"report.json").read_text()))
            self.assertEqual(report["mode"], "headless")
            self.assertEqual(report["training_world_ticks"], 1000)
            self.assertEqual(report["actual_total_decisions"], sum(x["decisions"] for x in report["bots"]))
            for item in report["bots"]:
                path = root/(item["name"].lower()+"-model.json")
                saved = json.loads(path.read_text())
                self.assertGreater(item["decisions"], 0)
                self.assertLessEqual(item["decisions"], 1000)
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

    def test_both_agents_improve_on_shared_held_out_scenarios(self):
        baseline = evaluate_pair([Learner("ref Adam", 123), Learner("ref Eva", 124)])
        pair = BenchmarkPair()
        for _ in range(50000):
            pair.tick()
        trained = evaluate_pair([s.bot for s in pair.subjects])
        for before, after in zip(baseline, trained):
            self.assertGreater(after["survived"], before["survived"])
            self.assertGreater(after["mean_final_health"], before["mean_final_health"])
