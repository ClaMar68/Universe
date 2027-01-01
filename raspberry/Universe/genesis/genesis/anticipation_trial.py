from collections import Counter
from dataclasses import dataclass, field
from heapq import heappop, heappush
from math import ceil

from .adaptation_trial import AdaptationPerception, AdaptationSession, THREAT_SOURCES
from .defense_trial import HIDE, VIGILANCE
from .fear_trial import CAUTION_THRESHOLD
from .forest_trial import ForestHabitat, ForestLearner
from .learning import METABOLIC_MINUTES_PER_TICK, TURN_LEFT, TURN_RIGHT
from .planning import Goal, neighbor

DAY_TICKS = 24 * 60 // METABOLIC_MINUTES_PER_TICK
PHASE_TICKS = DAY_TICKS // 6
REGION_SIZE = 3
EPISODE_GAP = 12
TRACK_HORIZON = 6


def region(cell):
    return tuple(value // REGION_SIZE for value in cell)


def phase(tick):
    return tick % DAY_TICKS // PHASE_TICKS


def injury_band(value):
    return sum(value >= edge for edge in (.15, .40, .70))


@dataclass(frozen=True)
class AnticipationPerception(AdaptationPerception):
    noticed_threat: tuple | None
    sighted_threat: tuple | None
    awake: bool


class AnticipationHabitat(ForestHabitat):
    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        body = self.bodies[index]
        awake = body.alive and not body.sleeping
        memory = self.fear_memory[index]
        noticed = (view.threat_cell if awake and memory.perceived_tick == self.ticks
                   and view.threat_source in THREAT_SOURCES else None)
        sighted = None
        if awake and noticed is not None:
            visible = self.perceived_threat(index)
            if visible is not None and visible[3] in ("sight", "contact"):
                sighted = visible[1]
        return AnticipationPerception(**vars(view), noticed_threat=noticed,
                                     sighted_threat=sighted, awake=awake)


@dataclass
class AnticipationSession(AdaptationSession):
    encounters: Counter = field(default_factory=Counter)
    phase_encounters: Counter = field(default_factory=Counter)
    phase_days: dict = field(default_factory=dict)
    last_encounter: dict = field(default_factory=dict)
    movements: Counter = field(default_factory=Counter)
    last_track: tuple | None = None
    last_observation: int = -1
    mobility_attempts: Counter = field(default_factory=Counter)
    mobility_successes: Counter = field(default_factory=Counter)
    precaution_until: int = -1

    def perceive(self, view):
        super().perceive(view)
        if not isinstance(view, AnticipationPerception) or not view.awake or view.tick <= self.last_observation:
            return
        self.last_observation = view.tick
        if view.noticed_threat is not None:
            area = region(view.noticed_threat)
            previous = self.last_encounter.get(area, -EPISODE_GAP-1)
            if view.tick-previous > EPISODE_GAP:
                key = (area, phase(view.tick))
                self.encounters[area] += 1
                self.phase_encounters[key] += 1
                self.phase_days.setdefault(key, set()).add(view.tick//DAY_TICKS)
                self.stats["anticipation_threat_episodes"] += 1
            self.last_encounter[area] = view.tick
        if view.sighted_threat is not None:
            area = region(view.sighted_threat)
            if self.last_track is not None:
                old, tick = self.last_track
                if old != area and view.tick-tick == 1:
                    self.movements[old, area] += 1
                    self.stats["anticipation_observed_movements"] += 1
            self.last_track = area, view.tick
        elif self.last_track is not None and view.tick-self.last_track[1] > TRACK_HORIZON:
            self.last_track = None

    def temporal_risk(self, area, tick):
        key = (area, phase(tick))
        count = self.phase_encounters[key]
        if len(self.phase_days.get(key, ())) < 2:
            return 0.
        return .55*count/(count+2.)

    def movement_risk(self, area, tick):
        if self.last_track is None:
            return 0.
        origin, last = self.last_track
        elapsed = tick-last
        if not 0 <= elapsed <= TRACK_HORIZON:
            return 0.
        count = self.movements[origin, area]
        if count < 2:
            return 0.
        total = sum(v for (source, _), v in self.movements.items() if source == origin)
        return .5*count/(total+2.)*(1.-elapsed/(TRACK_HORIZON+1.))

    def risk(self, cell, tick):
        area = region(cell)
        count = self.encounters[area]
        return min(1., .75*count/(count+3.)+self.temporal_risk(area, tick)
                   +self.movement_risk(area, tick))

    def mobility(self, view):
        band = injury_band(view.injury)
        attempts = self.mobility_attempts[band]
        return (self.mobility_successes[band]+2.)/(attempts+2.) if attempts else 1.

    def paths(self, view):
        if not isinstance(view, AnticipationPerception):
            return super().paths(view)
        paths = {view.position: (0., ())}
        if view.elevated:
            return paths
        hazard = dict(view.dangers)
        protection = {cell: physical for cell, _, physical, _, _ in view.protection}
        delay = 1./max(.15, self.mobility(view))
        heap = [(0., view.position)]
        risk_cache = {}
        while heap:
            cost, cell = heappop(heap)
            if cost != paths[cell][0]:
                continue
            route = paths[cell][1]
            arrival = view.tick+ceil((len(route)+1)*delay)
            for action in range(4):
                destination = neighbor(cell, action)
                edge = cell, destination
                if destination not in self.cells or edge in self.walls or edge in self.temporary_blocks:
                    continue
                key = region(destination), arrival
                if key not in risk_cache:
                    risk_cache[key] = self.risk(destination, arrival)
                risk = risk_cache[key]*(1.-.75*protection.get(destination, 0.))
                new = cost+delay*(1.+.8*hazard.get(destination, 0.)+2.*risk)+(0. if edge in self.traversed else .25)
                if destination not in paths or new < paths[destination][0]:
                    paths[destination] = new, route+(action,)
                    heappush(heap, (new, destination))
        return paths

    def travel_ticks(self, view, route):
        return ceil(len(route)/max(.15, self.mobility(view)))

    def transition(self, before, action, after):
        if (isinstance(before, AnticipationPerception) and isinstance(after, AnticipationPerception)
                and action < 4 and before.awake and not before.elevated and not after.micro_path
                and not before.walls & (1 << action)):
            moved = after.position == neighbor(before.position, action)
            if moved or after.movement_limited:
                band = injury_band(before.injury)
                self.mobility_attempts[band] += 1
                self.mobility_successes[band] += int(moved)
                self.stats["anticipation_mobility_samples"] += 1
        super().transition(before, action, after)

    def snapshot(self):
        return super().snapshot() | {"anticipation": {
            "region_size_cells": REGION_SIZE,
            "phase_hours": 4,
            "independent_encounters": [{"region": list(area), "episodes": n}
                                        for area, n in sorted(self.encounters.items())],
            "time_associations": [{"region": list(area), "phase": p, "episodes": n,
                                   "days": sorted(self.phase_days[area, p]),
                                   "corroborated": len(self.phase_days[area, p]) >= 2}
                                  for (area, p), n in sorted(self.phase_encounters.items())],
            "observed_movements": [{"from": list(a), "to": list(b), "count": n}
                                   for (a, b), n in sorted(self.movements.items())],
            "mobility": [{"injury_band": band, "attempts": self.mobility_attempts[band],
                          "successes": self.mobility_successes[band],
                          "estimated_steps_per_tick": (self.mobility_successes[band]+2.)/(self.mobility_attempts[band]+2.)}
                         for band in range(4)],
        }}


class AnticipationLearner(ForestLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = AnticipationSession()

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        action = super().planning_action(state, view, session=session, training=training, rng=rng)
        if (not isinstance(view, AnticipationPerception) or not isinstance(session, AnticipationSession)
                or action >= 4 or view.elevated or view.fear >= CAUTION_THRESHOLD
                or view.noticed_threat is not None or not self.drives.survival
                or max(view.needs) >= .65 or max(self.forecast(view.needs, 8)) >= .75
                or view.tick <= session.precaution_until):
            return action
        destination = neighbor(view.position, action)
        risk = session.risk(destination, view.tick+session.travel_ticks(view, (action,)))
        current = session.risk(view.position, view.tick)
        protection = {cell: physical for cell, _, physical, _, _ in view.protection}
        risk *= 1.-.75*protection.get(destination, 0.)
        current *= 1.-.75*protection.get(view.position, 0.)
        if current >= .45:
            paths = session.paths(view)
            options = []
            for cell, confidence, physical in self.protected_sites(view, session, paths):
                cost, route = paths[cell]
                if not route or not self.safe_route(view, route):
                    continue
                ticks = session.travel_ticks(view, route)
                future = self.forecast(view.needs, ticks+8)
                target_risk = session.risk(cell, view.tick+ticks)*(1.-.75*physical)
                if max(future) < .75 and target_risk+.20 < current:
                    options.append((cost/(confidence+.1), cell, route))
            if options:
                _, cell, route = min(options)
                session.precaution_until = view.tick+5
                return self.select(session, Goal(cell, "learned_protection", HIDE, "anticipation"), route, "anticipation_refuge")
        if risk >= .40 and risk > current+.10:
            session.precaution_until = view.tick+5
            session.stats["anticipation_scan_decisions"] += 1
            session.pending_check = (view.position, action)
            session.planned_action = None
            session.last_decision_mode = "anticipation_scan"
            return VIGILANCE if view.heading == action else TURN_RIGHT if (action-view.heading)%4 in (1, 2) else TURN_LEFT
        return action

    def snapshot(self):
        return super().snapshot() | {"schema": "genesis-feature-q-v22-anticipation"}
