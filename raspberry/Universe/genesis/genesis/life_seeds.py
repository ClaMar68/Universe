from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
from secrets import randbits
from tempfile import mkdtemp


MAX_SEED = 2**64-1
REFERENCE_WORLD = 10000
REFERENCE_ADAM = 1729
REFERENCE_EVA = 2718
SEED_SCHEME = "genesis-v21-sha256-u64-v1"


def validate_seed(seed):
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise ValueError(f"Seed must be an integer from 0 to {MAX_SEED}")
    return seed


def derive_seed(master, stream):
    return int.from_bytes(sha256(f"{SEED_SCHEME}:{master}:{stream}".encode("ascii")).digest()[:8], "big")


@dataclass(frozen=True)
class LifeSeeds:
    mode: str
    master: int | None
    world: int
    adam: int
    eva: int

    @classmethod
    def fixed(cls, world=REFERENCE_WORLD):
        world = validate_seed(world)
        return cls("reference" if world == REFERENCE_WORLD else "custom", None, world, REFERENCE_ADAM, REFERENCE_EVA)

    @classmethod
    def from_master(cls, master=None):
        mode = "development" if master is None else "replay"
        master = randbits(64) if master is None else validate_seed(master)
        return cls(mode, master, *(derive_seed(master, stream) for stream in ("world", "adam", "eva")))

    @property
    def replay_argument(self):
        if self.master is not None:
            return f"--seed {self.master}"
        return "--reference" if self.mode == "reference" else None

    def snapshot(self):
        return {
            "mode": self.mode,
            "algorithm": SEED_SCHEME if self.master is not None else "legacy-fixed",
            "master_seed": str(self.master) if self.master is not None else None,
            "world_seed": str(self.world),
            "adam_seed": str(self.adam),
            "eva_seed": str(self.eva),
            "replay_argument": self.replay_argument,
        }


def select_life_seeds(reference=False, master=None):
    if reference and master is not None:
        raise ValueError("Reference mode and an explicit master seed are mutually exclusive")
    return LifeSeeds.fixed() if reference else LifeSeeds.from_master(master)


def create_run_directory(output, backend, seeds, gravity, *, prophet=False):
    if backend not in ("3d", "headless"):
        raise ValueError("Invalid benchmark backend")
    root = Path(output)/"life-test"/backend
    if prophet:
        root = root/"prophet"
    root.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = Path(mkdtemp(prefix=f"{timestamp}-{seeds.mode}-", dir=root))
    info = {
        "schema": "genesis-life-run-v37",
        "run_id": directory.name,
        "experiment_version": 37,
        "simulation_revision": "37",
        "scenario": "v20-forest-clearing",
        "backend": backend,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "surface_gravity_m_s2": gravity,
        "python": platform.python_version(),
        "seeds": seeds.snapshot(),
    }
    if prophet:
        info["observer_revision"] = "38.1"
        info["prophet_mode"] = True
        info["interventions_require_transcript_for_replay"] = True
    (directory/"run.json").write_text(json.dumps(info, indent=2, allow_nan=False), encoding="utf-8")
    (root/"latest-run.txt").write_text(directory.name+"\n", encoding="utf-8")
    revision = "38.1" if prophet else "37"
    print(f"Genesis V{revision} | {seeds.mode.upper()} | "
          f"world {seeds.world} | Adam {seeds.adam} | Eva {seeds.eva}", flush=True)
    if seeds.replay_argument is not None:
        print(f"Repeat this run: --life-test {seeds.replay_argument}"+(" --prophet (same initial conditions only)" if prophet else ""), flush=True)
    print(f"Run directory: {directory.resolve()}", flush=True)
    return directory
