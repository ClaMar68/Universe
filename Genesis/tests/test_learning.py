import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from genesis.learning import ACTIONS, Drives, Learner, TestHabitat
from genesis.life_benchmark import BenchmarkSubject, evaluate, frame_statistics, run_benchmark


class LearningTests(unittest.TestCase):
    def test_independent_memory_and_reproducibility(self):
        adam = BenchmarkSubject("Adam", 1729)
        eva = BenchmarkSubject("Eva", 2718)
        replica = BenchmarkSubject("Adam", 1729)
        self.assertIsNot(adam.bot.q, eva.bot.q)
        self.assertIsNot(adam.bot.visits, eva.bot.visits)
        self.assertIsNot(adam.env.food, eva.env.food)
        self.assertEqual(adam.env.position, eva.env.position)
        self.assertFalse(adam.bot.q)
        for _ in range(500):
            adam.tick()
            replica.tick()
        self.assertEqual(adam.bot.snapshot(), replica.bot.snapshot())
        self.assertFalse(eva.bot.q)
        self.assertEqual(eva.bot.decisions, 0)
        for _ in range(500):
            eva.tick()
        self.assertNotEqual(adam.bot.q, eva.bot.q)

    def test_q_learning_updates_from_consequence(self):
        bot = Learner("test", 42, Drives(curiosity=0))
        state = (0, 1, 2, 0, 1, 4, 4)
        after = (0, 0, 2, 0, 1, 4, 4)
        bot.learn(state, 5, .2, after, False)
        self.assertAlmostEqual(bot.q[state][5], .04)
        self.assertEqual(bot.visits[(state, 5)], 1)
        self.assertEqual(bot.decisions, 1)
        self.assertEqual(bot.action(state, training=False), 5)
        bot.learn(state, 5, -.4, after, True)
        self.assertLess(bot.q[state][5], 0.)

    def test_observations_and_habitat(self):
        habitat = TestHabitat(123)
        view = habitat.observe()
        self.assertEqual(len(view), 7)
        self.assertTrue(all(isinstance(v, int) for v in view))
        habitat.position = next(iter(habitat.food))
        old = habitat.hunger
        habitat.step(ACTIONS.index("eat"))
        self.assertLess(habitat.hunger, old)
        habitat.health = 0.
        with self.assertRaises(RuntimeError):
            habitat.step(0)

    def test_evaluation_no_training(self):
        subject = BenchmarkSubject("Adam", 1729)
        for _ in range(1500):
            subject.tick()
        before = subject.bot.snapshot()
        result = evaluate(subject.bot, episodes=5)
        self.assertEqual(result["episodes"], 5)
        self.assertEqual(before, subject.bot.snapshot())

    def test_report_and_serialized_models(self):
        with tempfile.TemporaryDirectory() as output:
            with contextlib.redirect_stdout(io.StringIO()):
                report = run_benchmark(output, 1000, progress=False)
            root = Path(output)/"life-test"/"headless"
            self.assertEqual(report, json.loads((root/"report.json").read_text()))
            self.assertEqual(report["mode"], "headless")
            for item in report["bots"]:
                path = root/(item["name"].lower()+"-model.json")
                saved = json.loads(path.read_text())
                self.assertEqual(item["decisions"], 1000)
                self.assertEqual(saved["decisions"], 1000)
                self.assertEqual(item["model_file_bytes"], path.stat().st_size)
                self.assertGreater(len(saved["q"]), 0)

    def test_frame_measurements(self):
        stats = frame_statistics([.01]*19+[.05])
        self.assertAlmostEqual(stats["mean_fps"], 20/.24)
        self.assertAlmostEqual(stats["p95_frame_ms"], 10.)
        self.assertAlmostEqual(stats["max_frame_ms"], 50.)
        with self.assertRaises(ValueError):
            frame_statistics([])

    def test_both_agents_improve_on_held_out_scenarios(self):
        baseline = evaluate(Learner("reference", 123))
        for name, seed in (("Adam", 1729), ("Eva", 2718)):
            subject = BenchmarkSubject(name, seed)
            for _ in range(50000):
                subject.tick()
            result = evaluate(subject.bot)
            self.assertGreater(result["survived"], baseline["survived"])
            self.assertGreater(result["mean_final_health"], baseline["mean_final_health"])


if __name__ == "__main__":
    unittest.main()
