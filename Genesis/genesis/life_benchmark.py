from collections import Counter
import json
import os
from pathlib import Path
import platform
from random import Random
import sys
import time
from .learning import ACTIONS, Learner, TestHabitat, TRIAL_STEPS

DECISIONS_PER_BOT = 50000
EVAL_EPISODES = 30


def memory_bytes():
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = (
            wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return int(counters.WorkingSetSize), int(counters.PeakWorkingSetSize)
        return None, None
    if sys.platform.startswith("linux"):
        try:
            values = {}
            for line in Path("/proc/self/status").read_text().splitlines():
                if line.startswith(("VmRSS:", "VmHWM:")):
                    name, amount, unit = line.split()
                    values[name] = int(amount)*1024 if unit == "kB" else None
            return values.get("VmRSS:"), values.get("VmHWM:")
        except (OSError, ValueError):
            return None, None
    return None, None


def mib(value):
    return "n/a" if value is None else f"{value/1048576:.2f} MiB"


def evaluate(bot, episodes=EVAL_EPISODES):
    health, ticks, reward = 0., 0, 0.
    completed = 0
    actions = Counter()
    rng = Random(74915)
    for index in range(episodes):
        env = TestHabitat(900000+index)
        state = env.observe()
        while not env.finished:
            action = bot.action(state, training=False, rng=rng)
            actions[ACTIONS[action]] += 1
            state, feedback, _ = env.step(action)
            reward += feedback
        ticks += env.ticks
        health += env.health
        completed += int(env.health > 0 and env.ticks == TRIAL_STEPS)
    return {
        "episodes": episodes,
        "mean_steps_alive": ticks/episodes,
        "mean_final_health": health/episodes,
        "survived": completed,
        "mean_survival_reward": reward/max(1, ticks),
        "actions": dict(actions),
    }


class BenchmarkSubject:
    def __init__(self, name, seed):
        self.bot = Learner(name, seed)
        self.episodes = 0
        self.deaths = 0
        self.cpu_seconds = 0.
        self.env = TestHabitat(10000)
        self.state = self.env.observe()
        self.actions = Counter()

    def tick(self):
        start = time.thread_time()
        if self.env.finished:
            self.episodes += 1
            self.deaths += int(self.env.health <= 0)
            self.env = TestHabitat(10000+self.episodes)
            self.state = self.env.observe()
        action = self.bot.action(self.state)
        self.actions[ACTIONS[action]] += 1
        state, reward, terminal = self.env.step(action)
        self.bot.learn(self.state, action, reward, state, terminal)
        self.state = state
        self.cpu_seconds += time.thread_time()-start

    def stats(self):
        ended = self.env.finished
        return {
            "name": self.bot.name,
            "decisions": self.bot.decisions,
            "cpu_seconds": self.cpu_seconds,
            "cpu_scope": "main thread in agent and test habitat step",
            "microseconds_per_decision": self.cpu_seconds*1e6/max(1, self.bot.decisions),
            "learned_states": len(self.bot.q),
            "learned_state_actions": len(self.bot.visits),
            "completed_training_episodes": self.episodes+int(ended),
            "training_deaths": self.deaths+int(ended and self.env.health <= 0),
            "actions": dict(self.actions),
        }


def finish_benchmark(output, subjects, decisions, baseline, elapsed, cpu,
                     rss_before, peak_before, rss_start, rss_after, peak_after,
                     graphics=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    stats = []
    for subject in subjects:
        bot = subject.bot
        file = output/(bot.name.lower()+"-model.json")
        encoded = json.dumps(bot.snapshot(), separators=(",", ":"), allow_nan=False).encode("utf-8")
        file.write_bytes(encoded)
        item = subject.stats()
        item["model_file_bytes"] = len(encoded)
        item["evaluation"] = evaluate(bot)
        stats.append(item)
    report = {
        "schema": "genesis-life-benchmark-v1",
        "mode": "3d" if graphics is not None else "headless",
        "graphics": graphics,
        "platform": platform.platform(),
        "processor": platform.processor() or None,
        "python": platform.python_version(),
        "logical_cpu_count": os.cpu_count(),
        "decisions_per_bot": decisions,
        "training_wall_seconds": elapsed,
        "training_process_cpu_seconds": cpu,
        "training_cpu_percent_one_core": 100*cpu/max(elapsed, 1e-9),
        "training_decisions_per_second": 2*decisions/max(elapsed, 1e-9),
        "rss_before_bytes": rss_before,
        "rss_training_start_bytes": rss_start,
        "rss_training_end_bytes": rss_after,
        "process_peak_before_bytes": peak_before,
        "process_peak_through_training_bytes": peak_after,
        "untrained_evaluation": baseline,
        "bots": stats,
    }
    (output/"report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(f"\nGenesis | Adam & Eva | independent Q-learning")
    print(f"Training: {decisions*2:,} decisions in {elapsed:.3f} s | "
          f"CPU {cpu:.3f} s | {report['training_cpu_percent_one_core']:.1f}% of one core")
    print(f"Rate: {report['training_decisions_per_second']:,.0f} decisions/s")
    if graphics is not None:
        print(f"3D: {graphics['mean_fps']:.1f} FPS | "
              f"p95 frame {graphics['p95_frame_ms']:.2f} ms | "
              f"{graphics['renderer'] or 'unknown renderer'}")
    print(f"Process RAM before models: {mib(rss_before)} | training start: {mib(rss_start)} | "
          f"end: {mib(rss_after)} | peak through training: {mib(peak_after)}")
    if rss_start is not None and rss_after is not None:
        print(f"Process resident RAM change during training: {(rss_after-rss_start)/1048576:+.2f} MiB")
    print(f"Untrained reference: mean {baseline['mean_steps_alive']:.1f}/{TRIAL_STEPS} steps alive | "
          f"{baseline['survived']}/{EVAL_EPISODES} trials completed alive")
    for item in stats:
        ev = item["evaluation"]
        print(f"{item['name']}: {item['cpu_seconds']:.3f} s main-thread CPU | "
              f"{item['microseconds_per_decision']:.2f} us/decision | "
              f"{item['learned_states']:,} states | {item['learned_state_actions']:,} learned state-actions | "
              f"model {item['model_file_bytes']/1024:.1f} KiB on disk")
        print(f"  Held-out trials: mean {ev['mean_steps_alive']:.1f}/{TRIAL_STEPS} steps alive | "
              f"{ev['survived']}/{EVAL_EPISODES} completed alive | final health {ev['mean_final_health']:.3f}")
    print(f"Results: {output.resolve()}")
    return report


def run_benchmark(output, decisions=DECISIONS_PER_BOT, *, progress=True):
    if type(decisions) is not int or decisions < 1:
        raise ValueError("The benchmark requires a positive decision count")
    output = Path(output)/"life-test"/"headless"
    rss_before, peak_before = memory_bytes()
    subjects = [BenchmarkSubject("Adam", 1729), BenchmarkSubject("Eva", 2718)]
    baseline = evaluate(Learner("Untrained reference", 123))
    rss_start, _ = memory_bytes()
    start, cpu_start = time.perf_counter(), time.process_time()
    interval = max(1, decisions//5)
    for step in range(decisions):
        for subject in subjects:
            subject.tick()
        if progress and ((step+1) % interval == 0 or step+1 == decisions):
            elapsed = max(time.perf_counter()-start, 1e-9)
            print(f"{step+1:>7,}/{decisions:,} decisions per bot | "
                  f"{(step+1)*2/elapsed:,.0f} decisions/s total | "
                  f"RAM {mib(memory_bytes()[0])}", flush=True)
    elapsed, cpu = time.perf_counter()-start, time.process_time()-cpu_start
    rss_after, peak_after = memory_bytes()
    return finish_benchmark(output, subjects, decisions, baseline, elapsed, cpu,
                            rss_before, peak_before, rss_start, rss_after, peak_after)


def frame_statistics(intervals):
    if not intervals or any(dt <= 0 for dt in intervals):
        raise ValueError("Positive frame intervals are required")
    ordered = sorted(intervals)
    from math import ceil
    return {
        "frames": len(ordered),
        "mean_fps": len(ordered)/sum(ordered),
        "mean_frame_ms": 1000*sum(ordered)/len(ordered),
        "p95_frame_ms": 1000*ordered[ceil(.95*len(ordered))-1],
        "max_frame_ms": 1000*ordered[-1],
    }
