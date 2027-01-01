from collections import Counter
import json
import os
from pathlib import Path
import platform
from random import Random
import sys
import time
from .learning import Learner, SharedHabitat, TRIAL_STEPS, METABOLIC_MINUTES_PER_TICK
from .experiment import ExperimentHabitat, ExperimentLearner, G
from .fauna import FaunaHabitat, FaunaLearner
from .discovery import DiscoveryHabitat, DiscoveryLearner
from .planning import PlanningHabitat, PlanningLearner, Session
from .shelter_trial import ShelterFoodHabitat
from .rest_trial import RestHabitat
from .fear_trial import FearHabitat, FearLearner
from .community_trial import CommunityHabitat, CommunityLearner, CommunitySession
from .causal_trial import CausalHabitat, CausalLearner, CausalSession
from .water_trial import WaterHabitat, WaterLearner, WaterSession
from .state_trial import StateHabitat, StateLearner, StateSession
from .foresight_trial import ForesightHabitat, ForesightLearner, ForesightSession
from .defense_trial import DefenseHabitat, DefenseLearner, DefenseSession
from .survival_trial import SurvivalHabitat, SurvivalLearner, SurvivalSession

from .adaptation_trial import AdaptationHabitat, AdaptationLearner, AdaptationSession
from .landscape_trial import LandscapeHabitat, LandscapeLearner
from .forest_trial import ForestHabitat, ForestLearner
from .anticipation_trial import AnticipationHabitat, AnticipationLearner, AnticipationSession
from .sequence_trial import SequenceHabitat, SequenceLearner, SequenceSession
from .need_trial import NeedHabitat, NeedLearner, NeedSession
from .response_trial import ResponseHabitat, ResponseLearner, ResponseSession
from .comfort_trial import ComfortHabitat, ComfortLearner
from .home_trial import HomeHabitat, HomeLearner
from .reflection_trial import ReflectionHabitat, ReflectionLearner, ReflectionSession
from .strategy_trial import StrategyHabitat, StrategyLearner, StrategySession
from .affect_trial import AffectHabitat, AffectLearner, AffectSession
from .social_trial import SocialHabitat, SocialLearner, SocialSession
from .innovation_trial import InnovationHabitat, InnovationLearner, InnovationSession
from .food_chain_trial import FoodChainHabitat, FoodChainLearner, FoodChainSession
from .climate_trial import ClimateHabitat, ClimateLearner, ClimateSession
from .night_trial import NightHabitat, NightLearner
from .wildfire_trial import WildfireHabitat, WildfireLearner, LongWildfireHabitat, LongWildfireLearner
from .prophet import ProphetDialogue
from .life_seeds import LifeSeeds, select_life_seeds, create_run_directory

DECISIONS_PER_BOT = 180
EVAL_EPISODES = 12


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


def evaluate_pair(bots, episodes=EVAL_EPISODES, gravity=G, *, shelter_food=True, rest_trial=True, fear_trial=True, cancel_event=None):
    health, ticks, reward, completed = ([0., 0.], [0, 0], [0., 0.], [0, 0])
    counts = [Counter(), Counter()]
    resources = [Counter(), Counter()]
    experiment_counts = [Counter(), Counter()]
    planning_habitat = (RestHabitat if rest_trial else ShelterFoodHabitat) if shelter_food else PlanningHabitat
    if shelter_food and rest_trial and fear_trial and isinstance(bots[0], FearLearner):
        planning_habitat = LongWildfireHabitat if isinstance(bots[0], LongWildfireLearner) else WildfireHabitat if isinstance(bots[0], WildfireLearner) else NightHabitat if isinstance(bots[0], NightLearner) else ClimateHabitat if isinstance(bots[0], ClimateLearner) else FoodChainHabitat if isinstance(bots[0], FoodChainLearner) else InnovationHabitat if isinstance(bots[0], InnovationLearner) else SocialHabitat if isinstance(bots[0], SocialLearner) else AffectHabitat if isinstance(bots[0], AffectLearner) else StrategyHabitat if isinstance(bots[0], StrategyLearner) else ReflectionHabitat if isinstance(bots[0], ReflectionLearner) else HomeHabitat if isinstance(bots[0], HomeLearner) else ComfortHabitat if isinstance(bots[0], ComfortLearner) else ResponseHabitat if isinstance(bots[0], ResponseLearner) else NeedHabitat if isinstance(bots[0], NeedLearner) else SequenceHabitat if isinstance(bots[0], SequenceLearner) else AnticipationHabitat if isinstance(bots[0], AnticipationLearner) else ForestHabitat if isinstance(bots[0], ForestLearner) else LandscapeHabitat if isinstance(bots[0], LandscapeLearner) else AdaptationHabitat if isinstance(bots[0], AdaptationLearner) else SurvivalHabitat if isinstance(bots[0], SurvivalLearner) else DefenseHabitat if isinstance(bots[0], DefenseLearner) else ForesightHabitat if isinstance(bots[0], ForesightLearner) else StateHabitat if isinstance(bots[0], StateLearner) else WaterHabitat if isinstance(bots[0], WaterLearner) else CausalHabitat if isinstance(bots[0], CausalLearner) else CommunityHabitat if isinstance(bots[0], CommunityLearner) else FearHabitat
    habitat_type = (planning_habitat if isinstance(bots[0], PlanningLearner) else
                    DiscoveryHabitat if isinstance(bots[0], DiscoveryLearner) else
                    FaunaHabitat if isinstance(bots[0], FaunaLearner) else
                    ExperimentHabitat if isinstance(bots[0], ExperimentLearner) else SharedHabitat)
    final_needs = [Counter(), Counter()]
    habitat_options = {"gravity": gravity} if issubclass(habitat_type, ExperimentHabitat) else {}
    rngs = [Random(74915), Random(74916)]
    for index in range(episodes):
        env = habitat_type(900000+index, trial_limit=TRIAL_STEPS, drives=[b.drives for b in bots], **habitat_options)
        sessions = [ClimateSession(), ClimateSession()] if isinstance(env, ClimateHabitat) else [FoodChainSession(), FoodChainSession()] if isinstance(env, FoodChainHabitat) else [InnovationSession(), InnovationSession()] if isinstance(env, InnovationHabitat) else [SocialSession(), SocialSession()] if isinstance(env, SocialHabitat) else [AffectSession(), AffectSession()] if isinstance(env, AffectHabitat) else [StrategySession(), StrategySession()] if isinstance(env, StrategyHabitat) else [ReflectionSession(), ReflectionSession()] if isinstance(env, ReflectionHabitat) else [ResponseSession(), ResponseSession()] if isinstance(env, ResponseHabitat) else [NeedSession(), NeedSession()] if isinstance(env, NeedHabitat) else [SequenceSession(), SequenceSession()] if isinstance(env, SequenceHabitat) else [AnticipationSession(), AnticipationSession()] if isinstance(env, AnticipationHabitat) else [AdaptationSession(), AdaptationSession()] if isinstance(env, AdaptationHabitat) else [SurvivalSession(), SurvivalSession()] if isinstance(env, SurvivalHabitat) else [DefenseSession(), DefenseSession()] if isinstance(env, DefenseHabitat) else [ForesightSession(), ForesightSession()] if isinstance(env, ForesightHabitat) else [StateSession(), StateSession()] if isinstance(env, StateHabitat) else [WaterSession(), WaterSession()] if isinstance(env, WaterHabitat) else [CausalSession(), CausalSession()] if isinstance(env, CausalHabitat) else [CommunitySession(), CommunitySession()] if isinstance(env, CommunityHabitat) else [Session(), Session()] if isinstance(env, PlanningHabitat) else None
        while not env.finished:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Benchmark evaluation cancelled")
            before, actions, before_states = [None, None], [None, None], [None, None]
            for i, bot in enumerate(bots):
                if not env.bodies[i].alive:
                    continue
                mandatory = env.required_action(i)
                if mandatory is not None:
                    actions[i] = mandatory
                    if sessions is not None:
                        session = sessions[i]
                        session.goal, session.route, session.planned_action = None, (), None
                        session.last_decision_mode = "sleep"
                    continue
                state = env.observe(i)
                before_states[i] = state
                if sessions is not None:
                    before[i] = env.planning_perception(i, state)
                    actions[i] = bot.planning_action(state, before[i], session=sessions[i], training=False, rng=rngs[i])
                else:
                    actions[i] = bot.action(state, training=False, rng=rngs[i])
            feedback = env.step(actions)
            if sessions is not None:
                for i, action in enumerate(actions):
                    if action is not None and before[i] is not None:
                        state = env.after_sleep_state(i, before_states[i]) if env.bodies[i].sleeping else env.observe(i)
                        after = env.planning_perception(i, state)
                        sessions[i].transition(before[i], action, after)
            for i, action in enumerate(actions):
                if action is not None:
                    counts[i][env.action_names[action]] += 1
                    reward[i] += feedback[i]
        for i, body in enumerate(env.bodies):
            ticks[i] += body.ticks
            health[i] += body.health
            completed[i] += int(body.alive and body.ticks == TRIAL_STEPS)
            for key in ("food_eaten", "water_drunk", "eat_attempts", "drink_attempts"):
                resources[i][key] += env.contacts[i][key]
            for key in ("hunger", "thirst", "fatigue"):
                final_needs[i][key] += getattr(body, key)
            if isinstance(env, ExperimentHabitat):
                experiment_counts[i].update(env.experiments[i])
            if isinstance(env, RestHabitat):
                experiment_counts[i].update(env.rest_counters[i])
            if isinstance(env, FearHabitat):
                experiment_counts[i].update(env.fear_memory[i].counters)
                for key in ("flight_decisions", "avoidance_decisions", "fear_scan_decisions"):
                    experiment_counts[i][key] += sessions[i].stats[key]
            if isinstance(env, CommunityHabitat):
                experiment_counts[i].update(env.community[i].counters)
                experiment_counts[i].update({k: v for k, v in sessions[i].stats.items() if k.startswith(("storage_", "alarm_", "learned_safe_", "urgent_need_"))})
            if isinstance(env, CausalHabitat):
                experiment_counts[i].update(env.causal[i].counters)
                experiment_counts[i].update({k: v for k, v in sessions[i].stats.items() if k.startswith(("refuge_", "barrier_sound_"))})
            if isinstance(env, WaterHabitat):
                experiment_counts[i].update(env.water_individuals[i])
                experiment_counts[i].update({k: v for k, v in sessions[i].stats.items() if k.startswith("water_plan_")})
            if isinstance(env, SurvivalHabitat):
                experiment_counts[i].update(env.survival[i].counters)
                experiment_counts[i].update({k: v for k,v in sessions[i].stats.items() if k.startswith(("caution_", "injury_"))})
            if isinstance(env, LandscapeHabitat):
                experiment_counts[i].update(env.landscape_counters[i])
            if isinstance(env, ResponseHabitat):
                experiment_counts[i].update(env.response_counters[i])
            if isinstance(env, ComfortHabitat):
                experiment_counts[i].update(env.comfort_counters[i])
            if isinstance(env, AdaptationHabitat):
                experiment_counts[i].update({k: v for k,v in env.adaptation[i].counters.items() if k not in env.causal[i].counters})
                experiment_counts[i].update({k: v for k,v in sessions[i].stats.items() if k.startswith(("reserve_", "protected_", "adaptive_", "learned_protection_", "anticipation_", "sequence_", "need_", "response_", "reflective_", "reflection_", "strategic_", "strategy_", "affect_", "social_", "body_", "technology_", "emotion_", "learning_"))})
            if isinstance(env, DefenseHabitat):
                experiment_counts[i].update(env.defense[i].counters)
                experiment_counts[i].update({k: v for k,v in sessions[i].stats.items() if k.startswith(("seek_cover", "hide_", "freeze_", "vigilance_", "defend_", "reflex_", "cover_posture"))})
            if isinstance(env, ForesightHabitat):
                experiment_counts[i].update({("foresight_sleep_completed" if k == "sleep_completed" else k): v
                                             for k, v in env.foresight_counters[i].items()})
                experiment_counts[i].update({k: v for k,v in sessions[i].stats.items() if k.startswith(("forecast_", "sound_orientation"))})
            if isinstance(env, StateHabitat):
                experiment_counts[i].update(env.state_counters[i])
                experiment_counts[i].update({k: v for k, v in sessions[i].stats.items() if k.startswith("state_")})
    return [{
        "episodes": episodes,
        "trial_steps": TRIAL_STEPS,
        "mean_steps_alive": ticks[i]/episodes,
        "mean_final_health": health[i]/episodes,
        "survived": completed[i],
        "mean_survival_reward": reward[i]/max(1, ticks[i]),
        "actions": dict(counts[i]),
        "resource_totals": dict(resources[i]),
        "experiment_totals": dict(experiment_counts[i]),
        "mean_final_needs": {key: value/episodes for key, value in final_needs[i].items()},
    } for i in range(2)]


def untrained_reference(gravity=G, cancel_event=None, episodes=None, version=37):
    learner = LongWildfireLearner if version == 37 else WildfireLearner if version == 36 else NightLearner if version == 35 else ClimateLearner if version == 34 else FoodChainLearner if version == 33 else InnovationLearner if version == 32 else SocialLearner if version == 31 else AffectLearner if version == 30 else StrategyLearner if version == 29 else ReflectionLearner if version == 28 else HomeLearner if version == 27 else ComfortLearner if version == 26 else ResponseLearner
    return evaluate_pair([learner("reference Adam", 123), learner("reference Eva", 124)], gravity=gravity, cancel_event=cancel_event, **({"episodes":episodes} if episodes is not None else {}))


class BenchmarkSubject:
    def __init__(self, name, seed, learner_type, drives=None):
        self.bot = learner_type(name, seed, drives)
        self.cpu_seconds = 0.
        self.actions = Counter()

    def stats(self, pair, index):
        ended = pair.env.finished
        body = pair.env.bodies[index]
        result = {
            "name": self.bot.name,
            "decisions": self.bot.decisions,
            "cpu_seconds": self.cpu_seconds,
            "cpu_scope": "main thread in observation, decision and learning; shared world step separate",
            "microseconds_per_decision": self.cpu_seconds*1e6/max(1, self.bot.decisions),
            "learned_states": len(self.bot.observations),
            "learned_features": len(self.bot.weights),
            "learned_state_actions": len(self.bot.visits),
            "completed_training_episodes": int(ended),
            "training_deaths": int(not pair.env.bodies[index].alive),
            "actions": dict(self.actions),
            "body": {"alive": body.alive, "position": list(body.position), "hunger": body.hunger,
                     "thirst": body.thirst, "fatigue": body.fatigue, "health": body.health,
                     "lifetime_ticks": body.ticks,
                     "cumulative_raw_damage": dict(body.cumulative_damage)},
            "spatial_memory": body.memory.snapshot(),
            "resource_cues": [list(cue) for cue in body.resource_cues],
            "resources": {key: pair.env.contacts[index][key] for key in
                          ("food_eaten", "water_drunk", "eat_attempts", "drink_attempts")},
            "drives": vars(self.bot.drives).copy(),
            "reproductive_needs": {key: getattr(pair.env.bodies[index], key) for key in
                                   ("intimacy_need", "offspring_need", "attachment_need")},
        }
        if isinstance(pair.env, RestHabitat):
            result["body"].update(energy=body.energy, sleeping=body.sleeping, tired=pair.env.rest_stats(index)["tired"], resting_on=body.resting_on)
            result["rest"] = pair.env.rest_stats(index)
        if isinstance(pair.env, FearHabitat):
            result["fear"] = pair.env.fear_stats(index)
        if isinstance(pair.env, CommunityHabitat):
            result["community"] = pair.env.community_stats(index)
        if isinstance(pair.env, CausalHabitat):
            result["causal"] = pair.env.causal_stats(index)
        if isinstance(pair.env, SurvivalHabitat):
            result["survival"] = pair.env.survival_stats(index)
        if isinstance(pair.env, ResponseHabitat):
            result["response"] = dict(pair.env.response_counters[index])
        if isinstance(pair.env, ComfortHabitat):
            result["comfort"] = dict(pair.env.comfort_counters[index])
        if isinstance(pair.env, AdaptationHabitat):
            result["adaptation"] = pair.env.adaptation_stats(index)
        if isinstance(pair.env, DefenseHabitat):
            result["defense"] = pair.env.defense_stats(index)
        if isinstance(pair.env, ForesightHabitat):
            result["foresight"] = pair.env.foresight_stats(index) | {"learner": self.bot.forecast_stats()}
        if isinstance(pair.env, StateHabitat):
            result["object_states"] = pair.env.state_stats(index) | {"credit": dict(self.bot.state_credit)}
        if isinstance(pair.env, WaterHabitat):
            result["water"] = pair.env.water_stats(index)
        if isinstance(pair.env, ExperimentHabitat):
            result["experiment"] = pair.env.experiment_stats(index)
            result["learned_action_effects"] = len(self.bot.experiences)
            result["learned_demonstrations"] = sum(self.bot.demonstrations.values())
            result["reproduced_observed_effects"] = sum(self.bot.reproduced_demonstrations.values())
        if isinstance(self.bot, DiscoveryLearner):
            result["discovery"] = self.bot.discovery_stats()
        if isinstance(self.bot, ReflectionLearner):
            result["reflection"] = self.bot.reflection_stats()
        if isinstance(self.bot, StrategyLearner):
            result["strategy"] = self.bot.strategy_stats()
        if isinstance(self.bot, AffectLearner):
            result["affect"] = self.bot.affect_stats()
        if isinstance(self.bot, SocialLearner):
            result["social_v31"] = self.bot.session.social_snapshot()
        if isinstance(self.bot, InnovationLearner):
            result["innovation_v32"] = self.bot.session.innovation_snapshot()
            result["matched_previous_observed_effects"] = result.pop("reproduced_observed_effects",0)
        if isinstance(self.bot, FoodChainLearner):
            result["food_chain_v33"] = self.bot.session.food_chain_snapshot()
        if isinstance(self.bot, ClimateLearner):
            result["climate_v34"] = self.bot.session.climate_snapshot() | {"core_temperature_c":pair.env.core_temperatures[index],"thermal_discomfort":pair.env.discomfort(index),"counters":dict(pair.env.thermal_counts[index])}
        if isinstance(self.bot, PlanningLearner):
            result["planning"] = self.bot.planning_stats()
        return result


class BenchmarkPair:
    def __init__(self, seed=None, *, experimental=True, drives=None, gravity=G, version=37, shelter_food=True, seeds=None, prophet=False):
        if seed is not None and seeds is not None:
            raise ValueError("Use either a world seed or a complete seed plan")
        self.seeds = seeds if seeds is not None else LifeSeeds.fixed() if seed is None else LifeSeeds.fixed(seed)
        self.version = version
        if prophet and (version!=37 or not experimental or not shelter_food):
            raise ValueError("Prophet dialogue requires the V37 shared experiment")
        self.prophet = ProphetDialogue() if prophet else None
        learner_type = ({5: ExperimentLearner, 6: FaunaLearner, 7: DiscoveryLearner, 8: PlanningLearner, 9: PlanningLearner,
                         10: FearLearner if shelter_food else PlanningLearner,
                         11: CommunityLearner if shelter_food else PlanningLearner,
                         12: CausalLearner if shelter_food else PlanningLearner,
                         13: WaterLearner if shelter_food else PlanningLearner,
                         14: StateLearner if shelter_food else PlanningLearner,
                         15: ForesightLearner if shelter_food else PlanningLearner,
                         16: DefenseLearner if shelter_food else PlanningLearner,
                         17: SurvivalLearner if shelter_food else PlanningLearner,
                         18: AdaptationLearner if shelter_food else PlanningLearner,
                         19: LandscapeLearner if shelter_food else PlanningLearner,
                         20: ForestLearner if shelter_food else PlanningLearner,
                         21: ForestLearner if shelter_food else PlanningLearner,
                         22: AnticipationLearner if shelter_food else PlanningLearner,
                         23: SequenceLearner if shelter_food else PlanningLearner,
                         24: NeedLearner if shelter_food else PlanningLearner,
                         25: ResponseLearner if shelter_food else PlanningLearner,
                         26: ComfortLearner if shelter_food else PlanningLearner,
                         27: HomeLearner if shelter_food else PlanningLearner,
                         28: ReflectionLearner if shelter_food else PlanningLearner,
                         29: StrategyLearner if shelter_food else PlanningLearner,
                         30: AffectLearner if shelter_food else PlanningLearner,
                         31: SocialLearner if shelter_food else PlanningLearner,
                         32: InnovationLearner if shelter_food else PlanningLearner,
                         33: FoodChainLearner if shelter_food else PlanningLearner,
                         34: ClimateLearner if shelter_food else PlanningLearner,
                         35: NightLearner if shelter_food else PlanningLearner,
                         36: WildfireLearner if shelter_food else PlanningLearner,
                         37: LongWildfireLearner if shelter_food else PlanningLearner}[version]
                        if experimental else Learner)
        habitat_type = ({5: ExperimentHabitat, 6: FaunaHabitat, 7: DiscoveryHabitat, 8: ShelterFoodHabitat if shelter_food else PlanningHabitat,
                         9: RestHabitat if shelter_food else PlanningHabitat,
                         10: FearHabitat if shelter_food else PlanningHabitat,
                         11: CommunityHabitat if shelter_food else PlanningHabitat,
                         12: CausalHabitat if shelter_food else PlanningHabitat,
                         13: WaterHabitat if shelter_food else PlanningHabitat,
                         14: StateHabitat if shelter_food else PlanningHabitat,
                         15: ForesightHabitat if shelter_food else PlanningHabitat,
                         16: DefenseHabitat if shelter_food else PlanningHabitat,
                         17: SurvivalHabitat if shelter_food else PlanningHabitat,
                         18: AdaptationHabitat if shelter_food else PlanningHabitat,
                         19: LandscapeHabitat if shelter_food else PlanningHabitat,
                         20: ForestHabitat if shelter_food else PlanningHabitat,
                         21: ForestHabitat if shelter_food else PlanningHabitat,
                         22: AnticipationHabitat if shelter_food else PlanningHabitat,
                         23: SequenceHabitat if shelter_food else PlanningHabitat,
                         24: NeedHabitat if shelter_food else PlanningHabitat,
                         25: ResponseHabitat if shelter_food else PlanningHabitat,
                         26: ComfortHabitat if shelter_food else PlanningHabitat,
                         27: HomeHabitat if shelter_food else PlanningHabitat,
                         28: ReflectionHabitat if shelter_food else PlanningHabitat,
                         29: StrategyHabitat if shelter_food else PlanningHabitat,
                         30: AffectHabitat if shelter_food else PlanningHabitat,
                         31: SocialHabitat if shelter_food else PlanningHabitat,
                         32: InnovationHabitat if shelter_food else PlanningHabitat,
                         33: FoodChainHabitat if shelter_food else PlanningHabitat,
                         34: ClimateHabitat if shelter_food else PlanningHabitat,
                         35: NightHabitat if shelter_food else PlanningHabitat,
                         36: WildfireHabitat if shelter_food else PlanningHabitat,
                         37: LongWildfireHabitat if shelter_food else PlanningHabitat}[version]
                        if experimental else SharedHabitat)
        traits = drives if drives is not None else (None, None)
        self.subjects = [BenchmarkSubject("Adam", self.seeds.adam, learner_type, traits[0]),
                         BenchmarkSubject("Eva", self.seeds.eva, learner_type, traits[1])]
        self.env = habitat_type(self.seeds.world, drives=[s.bot.drives for s in self.subjects],
                                **({"gravity": gravity} if experimental else {}))
        self.world_cpu_seconds = 0.
        self.ticks = 0
        self.last_actions = [None, None]

    def tick(self):
        if self.env.finished:
            return False
        states, actions = [None, None], [None, None]
        perceptions = [None, None]
        for i, subject in enumerate(self.subjects):
            if not self.env.bodies[i].alive:
                continue
            start = time.thread_time()
            mandatory = self.env.required_action(i)
            if mandatory is not None:
                actions[i] = mandatory
                if isinstance(subject.bot, PlanningLearner):
                    session = subject.bot.session
                    session.goal, session.route, session.planned_action = None, (), None
                    session.last_decision_mode = "sleep"
                subject.bot.traces.clear()
                subject.actions[self.env.action_names[mandatory]] += 1
                subject.cpu_seconds += time.thread_time()-start
                continue
            states[i] = self.env.observe(i)
            if isinstance(subject.bot, PlanningLearner):
                perceptions[i] = self.env.planning_perception(i, states[i])
                proposed = self.prophet.choose(self.env,subject.bot,states[i],perceptions[i]) if (
                    i==1 and self.prophet is not None and self.prophet.active is not None) else None
                actions[i] = subject.bot.planning_action(states[i],perceptions[i]) if proposed is None else proposed
            else:
                actions[i] = subject.bot.action(states[i])
            subject.actions[self.env.action_names[actions[i]]] += 1
            subject.cpu_seconds += time.thread_time()-start
        start = time.thread_time()
        rewards = self.env.step(actions)
        self.world_cpu_seconds += time.thread_time()-start
        for i, subject in enumerate(self.subjects):
            if actions[i] is None or states[i] is None:
                continue
            start = time.thread_time()
            body = self.env.bodies[i]
            next_state = (self.env.after_sleep_state(i, states[i]) if body.sleeping else
                          self.env.observe(i) if body.alive else states[i])
            terminal = self.env.finished or not body.alive or body.sleeping
            if isinstance(self.env, DefenseHabitat) and self.env.reaction_moves[i] is not None:
                after = self.env.planning_perception(i,next_state)
                subject.bot.session.transition(perceptions[i],actions[i],after)
                subject.bot.traces.clear()
                subject.bot.decisions += 1
                subject.bot.session.stats["reflex_excluded_transitions"] += 1
                subject.cpu_seconds += time.thread_time()-start
                continue
            if isinstance(subject.bot, PlanningLearner):
                after = self.env.planning_perception(i, next_state)
                if isinstance(subject.bot, StateLearner):
                    subject.bot.record_experience(perceptions[i], actions[i], after, self.env.last_effects[i])
                else:
                    subject.bot.record_experience(perceptions[i], actions[i], after)
                subject.bot.session.transition(perceptions[i], actions[i], after)
            if isinstance(self.env, ExperimentHabitat):
                subject.bot.learn_experiment(states[i], actions[i], rewards[i], next_state, terminal,
                                             self.env.last_reproductive_feedback[i], self.env.last_effects[i])
                if self.env.bodies[i].alive:
                    for demonstration in self.env.last_demonstrations[i]:
                        subject.bot.see_demonstration(demonstration)
            else:
                subject.bot.learn(states[i], actions[i], rewards[i], next_state, terminal,
                                  reproduction_reward=self.env.last_reproductive_feedback[i])
            subject.cpu_seconds += time.thread_time()-start
        if self.prophet is not None and self.prophet.active is not None:
            self.prophet.after_step(self.env,actions)
        self.ticks += 1
        self.last_actions = actions
        return True



def live_observation(pair, run_id):
    env = pair.env
    return {
        "schema": "genesis-live-observation-v37" if pair.version == 37 else "genesis-live-observation-v36" if pair.version == 36 else "genesis-live-observation-v35" if pair.version == 35 else "genesis-live-observation-v34" if pair.version == 34 else "genesis-live-observation-v33" if pair.version == 33 else "genesis-live-observation-v32" if pair.version == 32 else "genesis-live-observation-v31" if pair.version == 31 else "genesis-live-observation-v30" if pair.version == 30 else "genesis-live-observation-v29" if pair.version == 29 else "genesis-live-observation-v28" if pair.version == 28 else "genesis-live-observation-v27" if pair.version == 27 else "genesis-live-observation-v26" if pair.version == 26 else "genesis-live-observation-v25" if pair.version == 25 else "genesis-live-observation-v24" if pair.version == 24 else "genesis-live-observation-v23" if pair.version == 23 else "genesis-live-observation-v22" if pair.version == 22 else "genesis-live-observation-v21",
        "scenario": "v20-forest-clearing",
        "run_id": run_id,
        "experiment_version": pair.version,
        "simulation_revision": getattr(pair.env,"revision",str(pair.version)),
        "seeds": pair.seeds.snapshot(),
        "metabolic_minutes_per_tick": METABOLIC_MINUTES_PER_TICK,
        "simulated_metabolic_minutes": env.ticks*METABOLIC_MINUTES_PER_TICK,
        "world_ticks": env.ticks,
        "both_dead": env.finished,
        "contacts": env.contact_summary(),
        "individuals": [subject.stats(pair, i) for i, subject in enumerate(pair.subjects)],
    } | ({"prophet":pair.prophet.snapshot()} if pair.prophet is not None else {})

def finish_benchmark(output, pair, decisions, baseline, elapsed, cpu,
                     rss_before, peak_before, rss_start, rss_after, peak_after,
                     graphics=None, cancel_event=None, episodes=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    stats = []
    evaluation = evaluate_pair([subject.bot for subject in pair.subjects], gravity=getattr(pair.env, "gravity", G),
                               shelter_food=isinstance(pair.env, ShelterFoodHabitat),
                               rest_trial=isinstance(pair.env, RestHabitat),
                               fear_trial=isinstance(pair.env, FearHabitat), **({"cancel_event":cancel_event} if cancel_event is not None else {}),
                               **({"episodes":episodes} if episodes is not None else {}))
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Benchmark report cancelled")
    for i, subject in enumerate(pair.subjects):
        bot = subject.bot
        file = output/(bot.name.lower()+"-model.json")
        encoded = json.dumps(bot.snapshot(), separators=(",", ":"), allow_nan=False).encode("utf-8")
        file.write_bytes(encoded)
        item = subject.stats(pair, i)
        item["model_file_bytes"] = len(encoded)
        item["evaluation"] = evaluation[i]
        stats.append(item)
    report = {
        "schema": "genesis-life-benchmark-v37-burning-branches" if isinstance(pair.env, LongWildfireHabitat) else "genesis-life-benchmark-v36-wildfire" if isinstance(pair.env, WildfireHabitat) else "genesis-life-benchmark-v35-night" if isinstance(pair.env, NightHabitat) else "genesis-life-benchmark-v34-climate" if isinstance(pair.env, ClimateHabitat) else "genesis-life-benchmark-v33-food-chain" if isinstance(pair.env, FoodChainHabitat) else "genesis-life-benchmark-v32-innovation" if isinstance(pair.env, InnovationHabitat) else "genesis-life-benchmark-v31-social" if isinstance(pair.env, SocialHabitat) else "genesis-life-benchmark-v30-affect" if isinstance(pair.env, AffectHabitat) else "genesis-life-benchmark-v29-strategy" if isinstance(pair.env, StrategyHabitat) else "genesis-life-benchmark-v28-reflection" if isinstance(pair.env, ReflectionHabitat) else "genesis-life-benchmark-v27-home" if isinstance(pair.env, HomeHabitat) else "genesis-life-benchmark-v26-comfort" if isinstance(pair.env, ComfortHabitat) else "genesis-life-benchmark-v25-response" if isinstance(pair.env, ResponseHabitat) else
                  "genesis-life-benchmark-v24-need-search" if isinstance(pair.env, NeedHabitat) else
                  "genesis-life-benchmark-v23-sequences" if isinstance(pair.env, SequenceHabitat) else
                  "genesis-life-benchmark-v22-anticipation" if isinstance(pair.env, AnticipationHabitat) else
                  "genesis-life-benchmark-v21-seeded" if pair.version == 21 and isinstance(pair.env, ForestHabitat) else
                  "genesis-life-benchmark-v20-forest" if isinstance(pair.env, ForestHabitat) else
                  "genesis-life-benchmark-v19-landscape" if isinstance(pair.env, LandscapeHabitat) else
                  "genesis-life-benchmark-v18-adaptation" if isinstance(pair.env, AdaptationHabitat) else
                  "genesis-life-benchmark-v17-survival" if isinstance(pair.env, SurvivalHabitat) else
                  "genesis-life-benchmark-v16-defense" if isinstance(pair.env, DefenseHabitat) else
                  "genesis-life-benchmark-v15-foresight" if isinstance(pair.env, ForesightHabitat) else
                  "genesis-life-benchmark-v14-object-states" if isinstance(pair.env, StateHabitat) else
                  "genesis-life-benchmark-v13-water" if isinstance(pair.env, WaterHabitat) else
                  "genesis-life-benchmark-v12-causal" if isinstance(pair.env, CausalHabitat) else
                  "genesis-life-benchmark-v11-community" if isinstance(pair.env, CommunityHabitat) else
                  "genesis-life-benchmark-v10-fear" if isinstance(pair.env, FearHabitat) else
                  "genesis-life-benchmark-v9-rest" if isinstance(pair.env, RestHabitat) else "genesis-life-benchmark-v8-planning",
        "scenario": "v20-forest-clearing" if isinstance(pair.env, ForestHabitat) else
                    "v19-expanded-landscape" if isinstance(pair.env, LandscapeHabitat) else
                    "v18-adaptive-refuge-and-reserves" if isinstance(pair.env, AdaptationHabitat) else
                    "v17-survival-and-boulder" if isinstance(pair.env, SurvivalHabitat) else
                    "v16-defense-and-cover" if isinstance(pair.env, DefenseHabitat) else
                    "v15-anticipated-consequences" if isinstance(pair.env, ForesightHabitat) else
                    "v14-object-state-learning" if isinstance(pair.env, StateHabitat) else
                    "v13-water-transport" if isinstance(pair.env, WaterHabitat) else
                    "v12-learned-barrier-effects" if isinstance(pair.env, CausalHabitat) else
                    "v11-safety-and-food-stock" if isinstance(pair.env, CommunityHabitat) else
                    "v10-learned-fear" if isinstance(pair.env, FearHabitat) else
                    "v9-energy-sleep" if isinstance(pair.env, RestHabitat) else
                    "v8.1-shelter-food" if isinstance(pair.env, ShelterFoodHabitat) else "original",
        "run_id": output.name,
        "experiment_version": pair.version,
        "simulation_revision": getattr(pair.env,"revision",str(pair.version)),
        "seeds": pair.seeds.snapshot(),
        "metabolic_minutes_per_tick": METABOLIC_MINUTES_PER_TICK,
        "simulated_metabolic_minutes": pair.ticks*METABOLIC_MINUTES_PER_TICK,
        "environment": ("single continuous shared habitat; natural food regrowth every seven days; no replenishment of caches or water"
                        if isinstance(pair.env, ForesightHabitat) else "single continuous shared habitat; no resets or replenishment"),
        "contacts": pair.env.contact_summary(),
        "mode": "3d" if graphics is not None else "headless",
        "graphics": graphics,
        "platform": platform.platform(),
        "processor": platform.processor() or None,
        "python": platform.python_version(),
        "logical_cpu_count": os.cpu_count(),
        "training_world_ticks": pair.ticks,
        "max_decisions_per_bot": decisions,
        "actual_total_decisions": sum(item["decisions"] for item in stats),
        "shared_world_cpu_seconds": pair.world_cpu_seconds,
        "training_wall_seconds": elapsed,
        "training_process_cpu_seconds": cpu,
        "training_cpu_percent_one_core": 100*cpu/max(elapsed, 1e-9),
        "training_decisions_per_second": sum(item["decisions"] for item in stats)/max(elapsed, 1e-9),
        "rss_before_bytes": rss_before,
        "rss_training_start_bytes": rss_start,
        "rss_training_end_bytes": rss_after,
        "process_peak_before_bytes": peak_before,
        "process_peak_through_training_bytes": peak_after,
        "evaluation_policy": ("frozen persistent model and learned outcome statistics; fresh independent trial memories and local need-directed experiments"
                              if isinstance(pair.env, NeedHabitat) else
                              "frozen weights; extra exploration disabled; random tie breaking; fresh spatial, social, danger and route memory per trial; learned outcome statistics frozen; no new goal probes"),
        "untrained_evaluation": baseline,
        "bots": stats,
    }
    if pair.prophet is not None:
        report["prophet"] = pair.prophet.snapshot()
    temporary_report = output/"report.json.tmp"
    temporary_report.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    temporary_report.replace(output/"report.json")
    print(f"\nGenesis | Adam & Eva | independent feature Q-learning | {report['scenario']}")
    print(f"Training: {report['actual_total_decisions']:,} decisions / {pair.ticks:,} shared ticks in {elapsed:.3f} s | "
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
    print(f"Untrained shared reference: Adam {baseline[0]['survived']}/{baseline[0]['episodes']}, Eva {baseline[1]['survived']}/{baseline[1]['episodes']} trials completed alive")
    print(f"Shared world main-thread CPU: {pair.world_cpu_seconds:.3f} s")
    contacts = report["contacts"]
    print(f"Food: {contacts['initial_food']} -> {contacts['remaining_food']} portions | "
          f"mutual sight: {contacts['mutual_visible_ticks']} ticks | "
          f"mutual bond: {contacts['bond_agreements']} | "
          f"mutual offspring intention: {contacts['offspring_agreements']}")
    if "shelter_food_trial" in contacts:
        trial = contacts["shelter_food_trial"]
        print(f"Shelter food: {trial['remaining_portions']}/{trial['initial_portions']} remaining | "
              f"depleted at tick {trial['depleted_at_tick']}")
    if "rest_trial" in contacts:
        for name, info in zip(("Adam", "Eva"), contacts["rest_trial"]["individuals"]):
            print(f"{name} energy {info['energy']:.0%} | rest: {info['counters']}")
    if "food_regrowth" in contacts:
        growth = contacts["food_regrowth"]
        print(f"Natural food regrowth: {growth['cycles']} cycles | +{growth['regrown_portions']} portions | conserved {growth['conserved']}")
    if "survival_trial" in contacts:
        for name, info in zip(("Adam","Eva"),contacts["survival_trial"]["individuals"]):
            print(f"{name} caution {info['caution']:.0%} | injury {info['injury']:.0%} | sprint {info['sprint_distance_m']:.0f} m | {info['counters']}")
    if "landscape_trial" in contacts:
        terrain = contacts["landscape_trial"]
        print(f"Landscape: {terrain['dimensions_m'][0]:g} x {terrain['dimensions_m'][1]:g} m | {len(terrain['trees'])} trees | {len(contacts['survival_trial']['boulders'])} boulders")
    if "adaptation_trial" in contacts:
        for name, info in zip(("Adam","Eva"),contacts["adaptation_trial"]["individuals"]):
            print(f"{name} adaptive protection: {info['counters']} | assessed sites {len(info['assessments'])}")
    if "defense_trial" in contacts:
        for name, info in zip(("Adam","Eva"),contacts["defense_trial"]["individuals"]):
            print(f"{name} defense: {info['counters']}")
    if "foresight_trial" in contacts:
        for name, info in zip(("Adam", "Eva"), contacts["foresight_trial"]["individuals"]):
            print(f"{name} foresight: {info['counters']}")
    if "state_trial" in contacts:
        for name, info in zip(("Adam", "Eva"), contacts["state_trial"]["individuals"]):
            print(f"{name} object states: {info['counters']}")
    if "water_trial" in contacts:
        trial = contacts["water_trial"]
        print(f"Water: source {trial['source_ml']} ml | vessels {trial['vessels_ml']} ml | shelter {trial['shelter_ml']} ml (peak {trial['peak_shelter_ml']}) | conserved {trial['conserved']}")
        for name, info in zip(("Adam", "Eva"), trial["individuals"]):
            print(f"{name} water: {info['counters']}")
    if "causal_trial" in contacts:
        trial = contacts["causal_trial"]
        print(f"Lion blocked passage attempts: {trial['lion_blocked_passage_attempts']}")
        for name, info in zip(("Adam", "Eva"), trial["individuals"]):
            print(f"{name} causal: {info['counters']} | refuge hypotheses {info['refuge_hypotheses']}")
    if "community_trial" in contacts:
        trial = contacts["community_trial"]
        print(f"Shelter stock: {trial['shelter_total_portions']} portions (peak {trial['peak_shelter_total_portions']}) | carried {trial['carried_portions']}")
        for name, info in zip(("Adam", "Eva"), trial["individuals"]):
            print(f"{name} community: {info['counters']}")
    if "fear_trial" in contacts:
        for name, info in zip(("Adam", "Eva"), contacts["fear_trial"]["individuals"]):
            print(f"{name} fear {info['level']:.0%} | learned threats {info['learned_associations']} | {info['counters']}")
    for animal in contacts.get("animals", []):
        print(f"{animal['species']}: health {animal['health']:.0%} | hunger {animal['hunger']:.0%} | "
              f"thirst {animal['thirst']:.0%} | {animal['behavior']} | {animal['counters']}")
    for item, contact in zip(stats, contacts["individuals"]):
        print(f"{item['name']} contacts: sight {contact.get('visible_ticks', 0)} | "
              f"signals emitted {contact.get('signals_emitted', 0)} | "
              f"heard {contact.get('signals_received', 0)} | "
              f"oriented {contact.get('oriented_to_peer', 0)}")
    for item in stats:
        ev = item["evaluation"]
        print(f"{item['name']}: {item['cpu_seconds']:.3f} s main-thread CPU | "
              f"{item['microseconds_per_decision']:.2f} us/decision | "
              f"{item['learned_states']:,} states | {item['learned_state_actions']:,} learned state-actions | "
              f"{item['learned_features']:,} learned features | model {item['model_file_bytes']/1024:.1f} KiB on disk")
        body = item["body"]
        print(f"  Food eaten {item['resources']['food_eaten']} | water drunk {item['resources']['water_drunk']} | "
              f"known cells {len(item['spatial_memory'])} | health {body['health']:.0%} | "
              f"hunger {body['hunger']:.0%} | thirst {body['thirst']:.0%}")
        if "experiment" in item:
            activity = item["experiment"]["actions_and_effects"]
            print(f"  Objects inspected {activity.get('inspected', 0)} | picked up {activity.get('picked_up', 0)} | "
                  f"nuts opened {activity.get('nuts_opened', 0)} | nuts eaten {activity.get('nut_eaten', 0)} | "
                  f"fruit eaten {activity.get('fruit_eaten', 0)} | "
                  f"distinct effects {item['learned_action_effects']} | witnessed demonstrations {item['learned_demonstrations']}")
        if "discovery" in item:
            social = item["experiment"]["social_learning"]["counters"]
            print(f"  Watch {social.get('watch_successes', 0)} successful | witnessed food {social.get('witnessed_food', 0)} | "
                  f"water {social.get('witnessed_water', 0)} | danger experiences {social.get('danger_experiences', 0)} | "
                  f"matched observed effects {item.get('matched_previous_observed_effects',item.get('reproduced_observed_effects',0))} | "
                  f"repeated-failure contexts {item['discovery']['contexts_with_repeated_failure']}")
        if "planning" in item:
            planning = item["planning"]["counters"]
            print(f"  Goals selected {planning.get('goals_selected', 0)} | planned moves {planning.get('planned_moves', 0)} | "
                  f"goals with relief {planning.get('goals_with_relief', 0)} | probes {planning.get('probe_attempts', 0)} | "
                  f"replans {planning.get('replans', 0)}")
        print(f"  Frozen-model held-out trials (separate local memory): mean {ev['mean_steps_alive']:.1f}/{TRIAL_STEPS} steps alive | "
              f"{ev['survived']}/{ev['episodes']} completed alive | final health {ev['mean_final_health']:.3f}")
    print(f"Results: {output.resolve()}")
    return report


def finish_graphical_report(output, pair, decisions, elapsed, cpu,
                            rss_before, peak_before, rss_start, rss_after, peak_after,
                            graphics, episodes=None):
    baseline = untrained_reference(getattr(pair.env,"gravity",G),episodes=episodes,version=pair.version)
    return finish_benchmark(output,pair,decisions,baseline,elapsed,cpu,
                            rss_before,peak_before,rss_start,rss_after,peak_after,
                            graphics,episodes=episodes)


def run_benchmark(output, decisions=DECISIONS_PER_BOT, *, progress=True, gravity=G, seeds=None):
    if type(decisions) is not int or decisions < 1:
        raise ValueError("The benchmark requires a positive decision count")
    seeds = seeds if seeds is not None else select_life_seeds()
    output = create_run_directory(output, "headless", seeds, gravity)
    rss_before, peak_before = memory_bytes()
    pair = BenchmarkPair(gravity=gravity, seeds=seeds)
    baseline = untrained_reference(gravity)
    rss_start, _ = memory_bytes()
    start, cpu_start = time.perf_counter(), time.process_time()
    interval = max(1, decisions//5)
    for step in range(decisions):
        if not pair.tick():
            break
        if progress and ((step+1) % interval == 0 or step+1 == decisions or pair.env.finished):
            elapsed = max(time.perf_counter()-start, 1e-9)
            print(f"{step+1:>7,}/{decisions:,} shared world ticks | "
                  f"{sum(s.bot.decisions for s in pair.subjects)/elapsed:,.0f} decisions/s total | "
                  f"RAM {mib(memory_bytes()[0])}", flush=True)
    elapsed, cpu = time.perf_counter()-start, time.process_time()-cpu_start
    rss_after, peak_after = memory_bytes()
    return finish_benchmark(output, pair, decisions, baseline, elapsed, cpu,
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
