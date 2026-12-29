import contextlib
import io
import json
import tempfile
import unittest
from unittest.mock import patch

from genesis.__main__ import main
from genesis.forest_trial import ForestHabitat, ForestLearner
from genesis.life_benchmark import BenchmarkPair, live_observation
from genesis.life_seeds import LifeSeeds, MAX_SEED, create_run_directory, select_life_seeds


def scientific_result(pair):
    return {
        "contacts": pair.env.contact_summary(),
        "models": [s.bot.snapshot() for s in pair.subjects],
        "bodies": [s.stats(pair,i)["body"] for i,s in enumerate(pair.subjects)],
    }


class LifeSeedTests(unittest.TestCase):
    def test_reference_preserves_original_seeds(self):
        plan = select_life_seeds(reference=True)
        pair = BenchmarkPair(seeds=plan, version=21)
        old = BenchmarkPair(version=20)
        self.assertEqual((plan.world,plan.adam,plan.eva),(10000,1729,2718))
        self.assertEqual(plan.replay_argument,"--reference")
        self.assertIs(type(pair.env),ForestHabitat)
        self.assertIs(type(pair.subjects[0].bot),ForestLearner)
        for _ in range(250):
            self.assertEqual(pair.tick(),old.tick())
        self.assertEqual(scientific_result(pair),scientific_result(old))

    def test_random_seed_replay_and_independent_streams(self):
        with patch("genesis.life_seeds.randbits", side_effect=[123456789,987654321]) as random_bits:
            a = select_life_seeds()
            b = select_life_seeds()
        self.assertEqual(random_bits.call_count,2)
        replay = select_life_seeds(master=a.master)
        self.assertEqual((a.world,a.adam,a.eva),(replay.world,replay.adam,replay.eva))
        self.assertEqual(len({a.world,a.adam,a.eva,b.world,b.adam,b.eva}),6)
        self.assertEqual(a.mode,"development")
        self.assertEqual(replay.mode,"replay")
        pa,pb,pr = [BenchmarkPair(seeds=plan) for plan in (a,b,replay)]
        self.assertEqual([s.bot.seed for s in pa.subjects],[a.adam,a.eva])
        self.assertNotEqual(pa.env.tree_cells,pb.env.tree_cells)
        self.assertEqual(pa.env.tree_cells,pr.env.tree_cells)
        for _ in range(300):
            pa.tick()
            pb.tick()
            pr.tick()
        self.assertEqual(scientific_result(pa),scientific_result(pr))
        self.assertNotEqual(scientific_result(pa),scientific_result(pb))
        self.assertTrue(all(x.env.food_regrowth_stats()["conserved"] for x in (pa,pb,pr)))
        self.assertTrue(all(x.env.water_balance()==8000000 for x in (pa,pb,pr)))
        obs=live_observation(pa,"example")
        self.assertEqual(obs["schema"],"genesis-live-observation-v27")
        self.assertEqual(obs["seeds"],a.snapshot())
        self.assertEqual(obs["run_id"],"example")

    def test_seed_boundaries_and_conflicts(self):
        for seed in (0,MAX_SEED):
            plan=select_life_seeds(master=seed)
            self.assertEqual(plan.snapshot()["master_seed"],str(seed))
            self.assertEqual(plan.replay_argument,f"--seed {seed}")
        for seed in (-1,MAX_SEED+1,True,"12"):
            with self.assertRaises(ValueError):
                select_life_seeds(master=seed)
        with self.assertRaises(ValueError):
            select_life_seeds(True,123)
        with self.assertRaises(ValueError):
            BenchmarkPair(10000,seeds=LifeSeeds.fixed())

    def test_run_directories_never_overwrite(self):
        plan=select_life_seeds(master=MAX_SEED)
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(io.StringIO()):
            a=create_run_directory(output,"3d",plan,9.81)
            b=create_run_directory(output,"3d",plan,9.81)
            c=create_run_directory(output,"headless",plan,9.81)
            self.assertNotEqual(a,b)
            self.assertNotEqual(a,c)
            self.assertTrue((a/"run.json").is_file())
            self.assertEqual((b.parent/"latest-run.txt").read_text().strip(),b.name)
            for directory in (a,b,c):
                data=json.loads((directory/"run.json").read_text())
                self.assertEqual(data["seeds"],plan.snapshot())
                self.assertEqual(data["run_id"],directory.name)
                self.assertEqual(data["surface_gravity_m_s2"],9.81)

    def test_cli_selects_appropriate_mode(self):
        for args,mode,master in [
            ([], "development", None),
            (["--reference"],"reference",None),
            (["--seed","0"],"replay",0),
        ]:
            with patch("sys.argv",["genesis","--life-test","--no-open",*args]), patch("genesis.life_benchmark.run_benchmark") as run:
                main()
            seeds=run.call_args.kwargs["seeds"]
            self.assertEqual(seeds.mode,mode)
            if master is not None:
                self.assertEqual(seeds.master,master)
        for args in (["--seed","1"],["--reference","--world"],["--life-test","--reference","--seed","1"],["--life-test","--seed","-1"]):
            with patch("sys.argv",["genesis",*args]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                main()
            self.assertEqual(caught.exception.code,2)


if __name__=="__main__":
    unittest.main()
