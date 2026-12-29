from collections import Counter
from dataclasses import dataclass, replace
from math import hypot

from .community_trial import GATHER, ALARM
from .fauna import clear_line
from .fear_trial import CAUTION_THRESHOLD
from .learning import METABOLIC_MINUTES_PER_TICK, TURN_LEFT, TURN_RIGHT
from .planning import Goal
from .rest_trial import REST
from .state_trial import StateHabitat, StateLearner, StatePerception, StateSession
from .water_trial import WaterLearner

REGROWTH_TICKS = 7*24*60//METABOLIC_MINUTES_PER_TICK
FORECAST_TICKS = 30
MIN_SAMPLES = 6


@dataclass
class SleepEvidence:
    completed: int = 0
    attacked: int = 0
    sound: int = 0
    other: int = 0
    ticks: int = 0

    @property
    def episodes(self):
        return self.completed+self.attacked+self.sound+self.other


@dataclass(frozen=True)
class ForesightPerception(StatePerception):
    sleep_sites: tuple
    sound_direction: int
    heard_sound: bool
    learned_away_steps: int


class ForesightHabitat(StateHabitat):
    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.natural_capacity = dict(self.food)
        self.natural_food = dict(self.food)
        self.regrown_food = 0
        self.regrowth_cycles = 0
        self.regrowth_log = []
        self.sleep_evidence = [{}, {}]
        self.sleep_episode = [None, None]
        self.foresight_counters = [Counter(), Counter()]
        self.sound_cues = [None, None]

    def _natural_removal(self, cell, amount):
        if amount > 0 and cell in self.natural_food:
            self.natural_food[cell] = max(0, self.natural_food[cell]-amount)

    def consume_food(self, index):
        cell = self.bodies[index].position
        before = self.food.get(cell, 0)
        result = super().consume_food(index)
        self._natural_removal(cell, before-self.food.get(cell, 0))
        return result

    def apply_object_action(self, index, action):
        cell = self.bodies[index].position
        before = self.food.get(cell, 0)
        alarm_before = self.alarm_last[index]
        super().apply_object_action(index, action)
        if action == GATHER:
            self._natural_removal(cell, before-self.food.get(cell, 0))
        if action == ALARM and self.alarm_last[index] != alarm_before:
            self.emit_sound(cell, 1.3, exclude=index)

    def regrow_food(self):
        if self.ticks == 0 or self.ticks%REGROWTH_TICKS or self.regrowth_cycles >= self.ticks//REGROWTH_TICKS:
            return
        added = 0
        for cell, capacity in self.natural_capacity.items():
            missing = capacity-self.natural_food[cell]
            self.natural_food[cell] += missing
            self.food[cell] = self.food.get(cell, 0)+missing
            added += missing
        self.regrowth_cycles += 1
        self.regrown_food += added
        self.regrowth_log.append({"tick": self.ticks, "portions": added})
        self.event("natural_food_regrowth")
        self.events[-1].update(tick=self.ticks, portions=added)

    def food_regrowth_stats(self):
        return {"interval_ticks": REGROWTH_TICKS, "interval_days": 7,
                "cycles": self.regrowth_cycles, "regrown_portions": self.regrown_food,
                "total_food_supplied": self.initial_food+self.regrown_food,
                "conserved": self.food_remaining()+sum(c["food_eaten"] for c in self.contacts)
                +self.animal_rations_eaten == self.initial_food+self.regrown_food,
                "sites": [{"cell": list(cell), "capacity": capacity,
                           "natural_portions": self.natural_food[cell],
                           "deposited_loose_portions": self.food.get(cell, 0)-self.natural_food[cell]}
                          for cell, capacity in sorted(self.natural_capacity.items())],
                "history": list(self.regrowth_log)}

    def emit_sound(self, cell, strength, exclude=None):
        for i, body in enumerate(self.bodies):
            if i == exclude or not body.alive or not body.sleeping:
                continue
            d = hypot(body.position[0]-cell[0], body.position[1]-cell[1])
            level = strength/(1.+.4*d*d)
            if not self.line_clear(body.position, cell):
                level *= .3
            if level < .4:
                continue
            self.sound_cues[i] = (self.ticks, self.bearing(body.position, cell))
            body.sleeping = False
            body.resting_on = None
            self.wake_guard[i] = True
            self.foresight_counters[i]["sound_wakings"] += 1
            self.event("woke_by_sound", i)
            self.events[-1].update(tick=self.ticks, intensity=round(level, 3))

    def move_animal(self, animal, target):
        old = animal.position
        blocked = animal.counters["blocked_passage_attempts"]
        super().move_animal(animal, target)
        if animal.position != old:
            self.emit_sound(animal.position, 1. if animal.species == "lion" else .25)
        elif animal.counters["blocked_passage_attempts"] > blocked:
            self.emit_sound(animal.position, 1.3)

    def step(self, actions):
        before = [(b.position, b.sleeping, self.rest_counters[i].copy(),
                   self.fauna_contacts[i]["lion_attacks"], self.foresight_counters[i]["sound_wakings"])
                  for i, b in enumerate(self.bodies)]
        result = super().step(actions)
        self.regrow_food()
        for i, body in enumerate(self.bodies):
            pos, was_asleep, rest, attacks, sounds = before[i]
            now = self.rest_counters[i]
            episode = self.sleep_episode[i]
            if episode is None and (was_asleep or now["sleep_starts"] > rest["sleep_starts"]):
                episode = [pos, 0]
                self.sleep_episode[i] = episode
            if episode is None:
                continue
            episode[1] += now["sleep_ticks"]-rest["sleep_ticks"]
            outcome = None
            if self.fauna_contacts[i]["lion_attacks"] > attacks:
                outcome = "attacked"
            elif not body.alive:
                outcome = "other"
            elif self.foresight_counters[i]["sound_wakings"] > sounds:
                outcome = "sound"
            elif now["sleep_completed"] > rest["sleep_completed"]:
                outcome = "completed"
            elif not body.sleeping:
                outcome = "other"
            if outcome:
                cell, ticks = episode
                data = self.sleep_evidence[i].setdefault(cell, SleepEvidence())
                setattr(data, outcome, getattr(data, outcome)+1)
                data.ticks += ticks
                self.foresight_counters[i]["sleep_"+outcome] += 1
                if not body.alive:
                    self.foresight_counters[i]["fatal_sleep_episodes"] += 1
                self.sleep_episode[i] = None
        return result

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        sound = self.sound_cues[index]
        heard = sound is not None and 0 <= self.ticks-sound[0] <= 2
        evidence = tuple((cell, v.completed, v.attacked, v.sound, v.other, v.ticks)
                         for cell, v in sorted(self.sleep_evidence[index].items()))
        return ForesightPerception(**vars(view), sleep_sites=evidence,
                                   heard_sound=heard, sound_direction=sound[1] if heard else 4,
                                   learned_away_steps=self.fear_memory[index].counters["away_steps"])

    def foresight_stats(self, index):
        return {"counters": dict(self.foresight_counters[index]),
                "sleep_sites": [{"cell": list(cell), **vars(e)}
                                for cell, e in sorted(self.sleep_evidence[index].items())]}

    def contact_summary(self):
        return super().contact_summary() | {"food_regrowth": self.food_regrowth_stats(),
                "foresight_trial": {"individuals": [self.foresight_stats(i) for i in range(2)]}}


class ForesightSession(StateSession):
    def transition(self, before, action, after):
        if self.goal is not None and self.planned_action == action:
            if self.last_decision_mode.startswith("forecast_") and action >= 4:
                self.stats[self.last_decision_mode+"_attempts"] += 1
                if (action in (4, 5, 6) and before.needs[action-4]-after.needs[action-4] > .005):
                    self.stats[self.last_decision_mode+"_relief"] += 1
        super().transition(before, action, after)


class ForesightLearner(StateLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = ForesightSession()
        self.rate_samples = [0, 0, 0]
        self.rates = [0., 0., 0.]
        self.rate_errors = [0., 0., 0.]

    def record_experience(self, before, action, after, effects=()):
        super().record_experience(before, action, after, effects)
        for i, (old, new) in enumerate(zip(before.needs, after.needs)):
            if action == i+4 or old >= .95 or new <= old:
                continue
            elapsed = after.tick-before.tick
            if elapsed <= 0:
                continue
            change = (new-old)/elapsed
            n = self.rate_samples[i]
            if n:
                self.rate_errors[i] += abs(change-self.rates[i])
            self.rates[i] += (change-self.rates[i])/min(n+1, 120)
            self.rate_samples[i] += 1

    def forecast(self, needs, horizon=FORECAST_TICKS):
        return tuple(min(1., n+r*horizon) if s >= MIN_SAMPLES else n
                     for n, r, s in zip(needs, self.rates, self.rate_samples))

    def forecast_stats(self):
        return {"horizon_ticks": FORECAST_TICKS, "samples": list(self.rate_samples),
                "rate_per_tick": list(self.rates),
                "mean_absolute_rate_error": [err/max(1,n-1) for err,n in zip(self.rate_errors,self.rate_samples)]}

    def sleep_choice(self, view, session, future, training):
        if view.needs[2] < .45 or future[2] < .70 or max(view.needs[:2]) >= .75:
            return None
        paths = session.paths(view)
        sleeps = {cell:(done, attack, sound, other, ticks)
                  for cell, done, attack, sound, other, ticks in view.sleep_sites}
        places = {cell:(safe,risk,recovered) for cell,safe,risk,recovered,_ in view.places}
        dangers = dict(view.dangers)
        surfaces = {cell:tag for cell,tag in view.sites if tag in ("surface:bed","surface:chair")}

        def quality(cell):
            done, attack, sound, other, ticks = sleeps.get(cell,(0,0,0,0,0))
            safe,risk,recovered = places.get(cell,(0.,0.,0))
            return min(1.,done*.55)+.65*safe+min(.25,recovered*.02)-1.4*attack/(1.+done)-.18*sound/(1.+done)-.5*risk-.35*dangers.get(cell,0.)

        if (session.goal is not None and session.goal.mode == "forecast_sleep"
                and session.goal.cell == view.position and future[2] >= .70
                and session.goal not in session.cooldowns):
            return session.goal,()
        if not sleeps and not any(self.skill_success[tag, REST] for tag in
                                   ("surface:ground","surface:bed","surface:chair")):
            return None
        origin = view.position
        options = []
        for cell,(cost,route) in paths.items():
            if cell == origin or cost > 25 or cost*self.rates[2]+view.needs[2] >= .94:
                continue
            tag = surfaces.get(cell,"surface:ground")
            if cell not in places and cell not in sleeps and cell not in surfaces:
                continue
            exploratory = training and tag != "surface:ground" and cell not in sleeps
            score = quality(cell)-quality(origin)-.035*cost
            if exploratory:
                score += .22*self.drives.curiosity
            if score > .15:
                goal = Goal(cell,tag,REST,"forecast_sleep")
                if goal not in session.cooldowns:
                    options.append((score,goal,route))
        if options:
            _,goal,route = max(options,key=lambda item:(item[0],item[1].cell))
            return goal,route
        return None

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if (isinstance(view,ForesightPerception) and not view.elevated
                and view.learned_away_steps >= 3 and view.threat_cell is not None
                and view.threat_source in ("sight","sound","contact","memory")
                and .12 <= view.fear < CAUTION_THRESHOLD and max(view.needs) < .75
                and hypot(view.position[0]-view.threat_cell[0],view.position[1]-view.threat_cell[1]) <= 3.):
            session.perceive(view)
            options = self.escape_options(view,session)
            current = hypot(view.position[0]-view.threat_cell[0],view.position[1]-view.threat_cell[1])
            if options and max(d for d,_ in options) > current and rng.random() < .6*self.drives.survival:
                session.stats["forecast_avoidance_decisions"] += 1
                return self.fear_action(view,session,rng,"anticipatory_avoidance")
        if not isinstance(view,ForesightPerception) or view.elevated or view.fear >= CAUTION_THRESHOLD:
            return super().planning_action(state,view,session=session,training=training,rng=rng)
        session.perceive(view)
        future = self.forecast(view.needs)

        def select(goal, route, mode):
            session.goal, session.route = goal,route
            session.planned_action = route[0] if route else goal.action
            session.last_decision_mode = mode
            session.stats[mode+"_decisions"] += 1
            return session.planned_action

        if (view.heard_sound and view.sound_direction not in (4,view.heading)
                and max(view.needs) < .85 and rng.random() < .4*self.drives.curiosity):
            session.goal,session.route,session.planned_action = None,(),None
            session.last_decision_mode = "sound_orientation"
            session.stats["sound_orientation_decisions"] += 1
            return TURN_RIGHT if (view.sound_direction-view.heading)%4 in (1,2) else TURN_LEFT
        if max(view.needs) < .85 and rng.random() < min(.95,.75*self.drives.survival):
            sleep = self.sleep_choice(view,session,future,training)
            if sleep and future[2] >= max(future[:2])-.08:
                return select(*sleep,"forecast_sleep")
            for i in sorted(range(2),key=lambda j:future[j],reverse=True):
                if not (.18 <= view.needs[i] < .65 <= future[i]):
                    continue
                if max(view.needs) >= .78:
                    break
                choice = self.choose_goal(state,replace(view,needs=future),session,False,(i+4,))
                if choice:
                    _,goal,route = choice
                    return select(goal,route,"forecast_food" if i==0 else "forecast_water")
            if max(view.needs) < .70:
                if self.rate_samples[0] >= MIN_SAMPLES and future[0] >= .48 and view.needs[0] < .55 and (view.carrying_food or not state[23]) and self.knows_storage_actions(state,view):
                    choice = self.storage_goal(view,session)
                    if choice and choice[0] not in session.cooldowns:
                        return select(*choice,"forecast_food_stock")
                if self.rate_samples[1] >= MIN_SAMPLES and future[1] >= .48 and view.needs[1] < .55 and self.knows("vessel_water_drunk"):
                    choice = WaterLearner.water_choice(self,state,view,session)
                    if choice and choice[0] not in session.cooldowns:
                        return select(*choice,"forecast_water_stock")
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v15-foresight",
                                     "forecast":self.forecast_stats()}
