from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest

from genesis.background_jobs import ReportWorker
from genesis.life_benchmark import BenchmarkPair, finish_graphical_report, memory_bytes


class ReportWorkerTests(unittest.TestCase):
    def test_worker_has_separate_process(self):
        worker = ReportWorker()
        try:
            self.assertNotEqual(worker.submit(os.getpid).result(10),os.getpid())
        finally:
            worker.close()

    def test_full_report_from_frozen_measurement_while_live_world_continues(self):
        pair = BenchmarkPair()
        for _ in range(20):
            self.assertTrue(pair.tick())
        measured = deepcopy(pair)
        frozen = [subject.bot.snapshot() for subject in measured.subjects]
        rss, peak = memory_bytes()
        with tempfile.TemporaryDirectory() as output:
            worker = ReportWorker()
            try:
                future = worker.submit(finish_graphical_report, Path(output), measured, 20, 1., .1,
                                       rss, peak, rss, rss, peak, {"mean_fps":60., "p95_frame_ms":20.,
                                       "renderer":"test", "report_execution":"separate_process_snapshot"}, episodes=1)
                for _ in range(20):
                    self.assertTrue(pair.tick())
                self.assertEqual(pair.ticks,40)
                self.assertEqual(measured.ticks,20)
                report = future.result(timeout=120)
                self.assertEqual(report["training_world_ticks"],20)
                self.assertEqual(report["untrained_evaluation"][0]["episodes"],1)
                self.assertEqual(report["bots"][0]["evaluation"]["episodes"],1)
                self.assertEqual(report,json.loads((Path(output)/"report.json").read_text()))
                self.assertFalse((Path(output)/"report.json.tmp").exists())
                for i, subject in enumerate(measured.subjects):
                    saved = json.loads((Path(output)/(subject.bot.name.lower()+"-model.json")).read_text())
                    self.assertEqual(saved, json.loads(json.dumps(frozen[i],allow_nan=False)))
            finally:
                worker.close()
