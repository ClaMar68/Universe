from collections import Counter
from dataclasses import dataclass, field, replace
from heapq import heappop, heappush
from math import ceil

from .causal_trial import CausalMemory, RefugeEvidence, EPISODE_TICKS
from .community_trial import GATHER
from .defense_trial import HIDE, enclosure, wall_blocks
from .experiment import DROP, TAKE, FOCUS
from .fear_trial import CAUTION_THRESHOLD, distance
from .planning import Goal, neighbor
from .rest_trial import REST
from .survival_trial import SurvivalHabitat, SurvivalLearner, SurvivalPerception, SurvivalSession
from .water_trial import DIP, VESSEL

PROTECTION_THRESHOLD = .40
RESERVE_FOOD = 3
RESERVE_WATER = 450
REST_HORIZON = 50
THREAT_SOURCES = ("sight", "sound", "contact", "witnessed_attack", "alarm_and_sight")


@dataclass
class AdaptiveEvidence(RefugeEvidence):
    penetrations: int = 0

    @property
    def physical_points(self):
        return 2.5*self.direct_visual+1.5*self.direct_audible+2.*self.witnessed

    @property
    def physical_confidence(self):
        p = self.physical_points
        return p/(2.+p+4.*self.contrary+2.*self.penetrations)

    @property
    def confidence(self):
        p = self.physical_points+min(3., .4*self.quiet_after_crossing)
        return min(.95, p/(2.+p+4.*self.contrary+2.*self.penetrations))


@dataclass
class AdaptiveCausalMemory(CausalMemory):
    def evidence(self, cell):
        return self.refuge.setdefault(cell, AdaptiveEvidence())


@dataclass
class AdaptationMemory:
    episode: int = 0
    last_threat: int = -100
    quiet_episode: dict = field(default_factory=dict)
    breach_episode: dict = field(default_factory=dict)
    last_sight: tuple | None = None
    last_attack: dict = field(default_factory=dict)
    barriers: set = field(default_factory=set)
    counters: Counter = field(default_factory=Counter)
    assessments: tuple = ()


@dataclass(frozen=True)
class AdaptationPerception(SurvivalPerception):
    protection: tuple


def protection_assessment(cell, evidence, geometry, attacks, edges):
    nearby = sum(value/(1.+distance(cell, site))**2 for site, value in attacks.items()
                 if site != cell and distance(cell, site) <= 2.
                 and not wall_blocks(site, cell, edges))
    physical = evidence.physical_confidence
    weak_geometry = .45+.55*min(1., geometry/.65)
    confidence = (physical+(evidence.confidence-physical)*weak_geometry)/(1.+.65*nearby)
    if not physical and geometry < .60:
        confidence = min(confidence, .35)
    return confidence, physical, nearby, geometry


def observed_pocket(gate, cells, walls):
    origin, dest = gate
    if dest not in cells:
        return frozenset()
    visited = {dest}
    frontier = [dest]
    while frontier:
        cell = frontier.pop()
        for direction in range(4):
            nxt = neighbor(cell, direction)
            edge = cell, nxt
            if edge in walls or edge == gate or edge == gate[::-1]:
                continue
            if nxt == origin or nxt not in cells:
                return frozenset()
            if nxt not in visited:
                visited.add(nxt)
                if len(visited) > 12:
                    return frozenset()
                frontier.append(nxt)
    return frozenset(visited)


class AdaptationHabitat(SurvivalHabitat):
    def __init__(self, seed, **kwargs):
        self.adaptation = [AdaptationMemory(), AdaptationMemory()]
        super().__init__(seed, **kwargs)
        self.causal = [AdaptiveCausalMemory(), AdaptiveCausalMemory()]

    def observe(self, index):
        state = super().observe(index)
        if state[-1] == "place:refuge_estimate":
            cell = self.bodies[index].position
            defense = self.defense[index]
            evidence = self.causal[index].refuge.get(cell, AdaptiveEvidence())
            score = protection_assessment(cell, evidence, enclosure(cell, defense.edges),
                                          defense.attacks, defense.edges)[0]
            if score < PROTECTION_THRESHOLD:
                state = (*state[:-1], "place:unknown")
        return state

    def threat_episode(self, index):
        memory = self.adaptation[index]
        if self.ticks-memory.last_threat > EPISODE_TICKS:
            memory.episode += 1
            memory.counters["threat_episodes"] += 1
        memory.last_threat = self.ticks

    def update_fear(self, index):
        fear = super().update_fear(index)
        if fear.source in THREAT_SOURCES and fear.perceived_tick == self.ticks:
            self.threat_episode(index)
        return fear

    def learn_threat(self, index, species, position, direct):
        if species == "lion":
            self.threat_episode(index)
            self.causal[index].evidence(position)
            memory = self.adaptation[index]
            memory.last_attack[position] = self.ticks
            memory.counters["direct_protection_failures" if direct else "witnessed_protection_failures"] += 1
        super().learn_threat(index, species, position, direct)

    def credit(self, index, cell, kind, tick):
        memory = self.adaptation[index]
        if kind == "quiet_after_crossing":
            if not memory.episode or memory.quiet_episode.get(cell) == memory.episode:
                return False
        if not super().credit(index, cell, kind, tick):
            return False
        if kind == "quiet_after_crossing":
            memory.quiet_episode[cell] = memory.episode
        else:
            for passage in self.causal[index].recent.values():
                if tick-passage.tick <= EPISODE_TICKS and passage.destination == cell and (passage.origin, cell) in self.causal[index].passages:
                    memory.barriers.add((passage.origin, cell))
        memory.counters[kind+"_episodes"] += 1
        return True

    def observe_access(self, index):
        frame = self.sensory_frame(index)
        if frame is None:
            return
        lion = frame.cell("lion")
        if lion is None:
            return
        self.threat_episode(index)
        memory = self.adaptation[index]
        causal = self.causal[index]
        edges = self.defense[index].edges
        prior = memory.last_sight
        known = {c for c,s,_,_,_ in memory.assessments if s >= PROTECTION_THRESHOLD}
        known.update(c for c,e in causal.refuge.items() if e.physical_points or e.quiet_after_crossing)
        for cell in sorted(known):
            evidence = causal.refuge.get(cell)
            if (memory.breach_episode.get(cell) == memory.episode
                    or memory.last_attack.get(cell) == self.ticks):
                continue
            reached = cell == lion
            around = (prior is not None and 0 < self.ticks-prior[1] <= EPISODE_TICKS
                      and distance(lion, cell) <= 1.5
                      and wall_blocks(prior[0], cell, edges)
                      and not wall_blocks(lion, cell, edges))
            if reached or around:
                if evidence is None:
                    evidence = causal.evidence(cell)
                evidence.penetrations += 1
                memory.breach_episode[cell] = memory.episode
                memory.counters["observed_access_failures"] += 1
                self.events.append(dict(tick=self.ticks, kind="observed_refuge_access",
                                        actor=index, target=None, cell=list(cell)))
        if self.blocked_attempt is not None:
            origin, dest = self.blocked_attempt
            if lion == origin and (origin, dest) in causal.passages and (
                    frame.position == dest or dest in dict(self.visible_cells(frame.position, frame.heading)[0])):
                if self.credit(index, dest, "direct_visual", self.ticks):
                    memory.barriers.add((origin, dest))
        memory.last_sight = lion, self.ticks

    def step(self, actions):
        prior = [m.quiet.copy() for m in self.defense]
        result = super().step(actions)
        for i in range(2):
            for cell, count in self.defense[i].quiet.items():
                if count > prior[i][cell]:
                    self.credit(i, cell, "quiet_after_crossing", self.ticks)
            self.observe_access(i)
        return result

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        causal = self.causal[index]
        memory = self.adaptation[index]
        defense = self.defense[index]
        geometry = dict(view.cover_scores)
        candidates = set(causal.refuge) | set(defense.quiet)
        propagated = {}
        for gate in memory.barriers:
            e = causal.refuge.get(gate[1])
            if e is None or e.physical_confidence < PROTECTION_THRESHOLD:
                continue
            for cell in observed_pocket(gate, view.cells, set(view.cover_edges)|causal.walls):
                if cell == gate[1]:
                    continue
                candidates.add(cell)
                propagated[cell] = max(propagated.get(cell, 0.), .85*e.physical_confidence)
        assessed = []
        for cell in sorted(candidates & view.cells):
            evidence = causal.refuge.get(cell, AdaptiveEvidence())
            confidence, physical, exposure, score = protection_assessment(
                cell, evidence, geometry.get(cell, 0.), defense.attacks, view.cover_edges)
            inferred = propagated.get(cell, 0.)/(1.+4.*evidence.contrary+2.*evidence.penetrations)
            confidence = max(confidence, inferred/(1.+.65*exposure))
            assessed.append((cell, confidence, max(physical, inferred), exposure, score))
        memory.assessments = tuple(assessed)
        by_cell = {cell: confidence for cell, confidence, _, _, _ in assessed}
        places = tuple((cell, by_cell.get(cell, safe), risk, rested, deposited)
                       for cell, safe, risk, rested, deposited in view.places)
        temporary = tuple((cell, n if cell not in by_cell else n/(1.+4.*causal.refuge.get(cell, AdaptiveEvidence()).contrary
                              +2.*causal.refuge.get(cell, AdaptiveEvidence()).penetrations))
                          for cell, n in view.cover_experience)
        return AdaptationPerception(**(vars(view)|{
            "refuges": tuple(sorted(by_cell.items())), "places": places,
            "cover_experience": temporary}), protection=memory.assessments)

    def adaptation_stats(self, index):
        memory = self.adaptation[index]
        return {"counters": dict(memory.counters),
                "assessments": [{"cell": list(c), "confidence": s, "physical_confidence": p,
                                 "nearby_attack_exposure": r, "observed_enclosure": g}
                                for c, s, p, r, g in memory.assessments],
                "observed_barriers": [[list(a), list(b)] for a,b in sorted(memory.barriers)],
                "independent_threat_episodes": memory.episode}

    def contact_summary(self):
        return super().contact_summary()|{"adaptation_trial": {
            "protection_threshold": PROTECTION_THRESHOLD, "rest_horizon_ticks": REST_HORIZON,
            "reserve_food_target": RESERVE_FOOD, "reserve_water_target_ml": RESERVE_WATER,
            "individuals": [self.adaptation_stats(i) for i in range(2)]}}


@dataclass
class AdaptationSession(SurvivalSession):
    @staticmethod
    def mobility(view):
        return max(.25, 1.-.75*view.injury) if view.injury > .02 else 1.

    def travel_ticks(self, view, route):
        return ceil(len(route)/self.mobility(view))

    def paths(self, view):
        if not isinstance(view, AdaptationPerception):
            return super().paths(view)
        origin = view.position
        paths = {origin: (0., ())}
        if view.elevated:
            return paths
        hazard = dict(view.dangers)
        delay = 1./self.mobility(view)
        heap = [(0., origin)]
        while heap:
            cost, cell = heappop(heap)
            if cost != paths[cell][0]:
                continue
            for action in range(4):
                destination = neighbor(cell, action)
                edge = cell, destination
                if destination not in self.cells or edge in self.walls or edge in self.temporary_blocks:
                    continue
                new = cost+delay*(1.+.8*hazard.get(destination, 0.))+(0. if edge in self.traversed else .25)
                if destination not in paths or new < paths[destination][0]:
                    paths[destination] = new, paths[cell][1]+(action,)
                    heappush(heap, (new, destination))
        return paths

    def transition(self, before, action, after):
        if self.planned_action == action and self.goal is not None:
            mode = self.last_decision_mode
            local = before.position == after.position == self.goal.cell and not after.micro_path and after.health > 0.
            if local and mode == "reserve_food" and action == DROP and after.carrying_food < before.carrying_food:
                prior = dict((c,n) for c,n,_ in before.piles).get(before.position, 0)
                now = dict((c,n) for c,n,_ in after.piles).get(after.position, 0)
                self.stats["reserve_food_deposits"] += min(before.carrying_food-after.carrying_food, max(0, now-prior))
            if local and mode == "reserve_water" and action == DROP and before.held_water and after.held_vessel is None:
                actual = next((amount for oid, cell, amount, broken in after.vessels
                               if oid == before.held_vessel and cell == after.position and not broken), 0)
                self.stats["reserve_water_deposits_ml"] += min(before.held_water, actual)
            if mode == "protected_recovery" and action == REST and after.needs[2] < before.needs[2]:
                self.stats["protected_recovery_relief"] += 1
            if mode == "learned_protection" and not after.micro_path and after.position == self.goal.cell and before.position != after.position:
                self.stats["learned_protection_arrivals"] += 1
        super().transition(before, action, after)


class AdaptationLearner(SurvivalLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = AdaptationSession()

    def protected_sites(self, view, session, paths):
        return [(cell, strength, physical) for cell, strength, physical, _, _ in view.protection
                if strength >= PROTECTION_THRESHOLD and cell in paths]

    def safe_route(self, view, route):
        if view.threat_cell is None or view.threat_source not in THREAT_SOURCES or not route:
            return True
        cell = view.position
        for action in route:
            nxt = neighbor(cell, action)
            if (distance(nxt, view.threat_cell) < min(1.5, distance(cell, view.threat_cell))
                    and not wall_blocks(view.threat_cell, nxt, view.cover_edges)):
                return False
            cell = nxt
        return True

    def cover_choice(self, view, session, sleep=False):
        if not isinstance(view, AdaptationPerception):
            return super().cover_choice(view, session, sleep)
        paths = session.paths(view)
        options = []
        for cell, strength, physical in self.protected_sites(view, session, paths):
            cost, route = paths[cell]
            if cost > 25 or not self.safe_route(view, route):
                continue
            if sleep and max(self.forecast(view.needs, session.travel_ticks(view, route))) >= .92:
                continue
            if not sleep and view.threat_cell is not None and not wall_blocks(view.threat_cell, cell, view.cover_edges):
                if distance(cell, view.threat_cell) <= 1.5:
                    continue
            goal = Goal(cell, "learned_protection", REST if sleep else HIDE,
                        "forecast_sleep" if sleep else "seek_cover")
            if goal not in session.cooldowns:
                options.append((2.*strength+.65*physical-.065*cost, goal, route))
        if options:
            _, goal, route = max(options, key=lambda x: (x[0], x[1].cell))
            return goal, route
        if sleep:
            return None
        return super().cover_choice(view, session, sleep)

    def sleep_choice(self, view, session, future, training):
        if isinstance(view, AdaptationPerception) and view.needs[2] >= .45 and future[2] >= .67 and max(view.needs[:2]) < .75:
            choice = self.cover_choice(view, session, True)
            if choice:
                return choice
            from .foresight_trial import ForesightLearner
            return ForesightLearner.sleep_choice(self, view, session, future, training)
        return super().sleep_choice(view, session, future, training)

    def select(self, session, goal, route, mode):
        session.goal, session.route = goal, route
        session.planned_action = route[0] if route else goal.action
        session.last_decision_mode = mode
        session.stats[mode+"_decisions"] += 1
        return session.planned_action

    def reserve_choice(self, state, view, session):
        paths = session.paths(view)
        sites = self.protected_sites(view, session, paths)
        if not sites or max(view.needs) >= .73:
            return None
        piles = {c: n for c, n, _ in view.piles}
        water = Counter()
        for _, cell, amount, broken in view.vessels:
            if not broken:
                water[cell] += amount
        rest = self.forecast(view.needs, REST_HORIZON)
        needs_water = rest[1] >= .46 or view.injury > .15
        needs_food = rest[0] >= .46 or view.injury > .15
        learned_water = self.knows("vessel_filled") and self.knows("vessel_water_drunk") and any(
            e[0] == DROP and e[4] == VESSEL and e[-1] == "released"
            for e in self.experiences.keys() | self.demonstrations.keys())
        learned_food = self.knows_storage_actions(state, view)
        options = []
        cache_paths = {}
        for cache, strength, physical in sites:
            cache_cost, cache_route = paths[cache]
            if not self.safe_route(view, cache_route):
                continue
            if cache not in cache_paths:
                cache_paths[cache] = session.paths(replace(view, position=cache))
            returns = cache_paths[cache]
            def trip(cell):
                return session.travel_ticks(view, returns[cell][1]) if cell in returns else float("inf")
            def offer(cell, action, cue, mode, pressure, extra=0.):
                if extra == float("inf"):
                    return
                cost, route = paths[cell]
                projected = self.forecast(view.needs, session.travel_ticks(view, route)+ceil(extra)+5)
                if max(projected) >= .79 or not self.safe_route(view, route):
                    return
                goal = Goal(cell, cue, action, "storage" if mode == "reserve_food" else "water_transport")
                if goal not in session.cooldowns:
                    options.append((pressure+strength+.3*physical-.045*(cost+extra), goal, route, mode))
            if learned_food and (needs_food or view.carrying_food) and (piles.get(cache, 0) < RESERVE_FOOD or view.carrying_food):
                if view.carrying_food and cache != view.carrying_from:
                    offer(cache, DROP, "protected_food_cache", "reserve_food", .9+rest[0])
                elif not state[23] and view.loose_eaten:
                    for cell, amount in piles.items():
                        if amount and cell in paths and cell != cache and not any(cell == c for c, _, _ in sites):
                            offer(cell, GATHER, "food", "reserve_food", rest[0],
                                  extra=trip(cell))
            if not learned_water or not (needs_water or view.held_water):
                continue
            if water[cache] >= RESERVE_WATER and not view.held_water:
                continue
            if view.held_vessel is not None and not state[24]:
                if view.held_water and cache != view.held_origin:
                    offer(cache, DROP, "protected_water_cache", "reserve_water", 1.+rest[1])
                elif not view.held_water:
                    sources = [view.position] if view.source_reachable else [c for c in view.source_sites if c in paths]
                    for cell in sources:
                        offer(cell, DIP, "liquid_source", "reserve_water", rest[1]+.3,
                              extra=trip(cell))
            elif not state[23] and view.source_sites:
                for oid, cell, amount, broken in view.vessels:
                    if broken or cell not in paths or (cell == cache and amount):
                        continue
                    action = FOCUS if cell == view.position and view.selected_vessel != oid else TAKE
                    extra = trip(cell)
                    if not amount:
                        from_shell = session.paths(replace(view, position=cell))
                        extra = min((session.travel_ticks(view, from_shell[source][1])+trip(source)
                                     for source in view.source_sites if source in from_shell), default=float("inf"))
                    offer(cell, action, "shell", "reserve_water", rest[1], extra=extra)
        if options:
            _, goal, route, mode = max(options, key=lambda x: (x[0], x[1].cell, x[1].action))
            return goal, route, mode
        return None

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        if isinstance(view, AdaptationPerception) and not view.elevated and self.drives.survival > 0:
            session.perceive(view)
            immediate = view.threat_source in THREAT_SOURCES and view.threat_cell is not None and distance(view.position, view.threat_cell) <= 2.
            if not immediate and view.fear < CAUTION_THRESHOLD:
                future = self.forecast(view.needs, REST_HORIZON)
                for i in sorted(range(2), key=lambda j: future[j], reverse=True):
                    if view.needs[i] >= .60 or (view.needs[i] >= .28 and future[i] >= .78):
                        choice = self.choose_goal(state, view, session, False, (i+4,))
                        if choice is not None and self.safe_route(view, choice[2]):
                            return self.select(session, choice[1], choice[2], "adaptive_urgent_need")
                if view.needs[2] >= .32 or view.injury > .15 or view.carrying_food or view.held_water:
                    choice = self.reserve_choice(state, view, session)
                    if choice:
                        return self.select(session, *choice)
                if view.injury > .15 and max(view.needs[:2]) < .60 and view.needs[2] >= .25:
                    choice = self.cover_choice(view, session, True)
                    if choice:
                        goal, route = choice
                        return self.select(session, goal, route, "protected_recovery")
            if not immediate and view.fear >= CAUTION_THRESHOLD and max(view.needs[:2]) < .80:
                choice = self.cover_choice(view, session)
                if choice and choice[0].cue == "learned_protection":
                    return self.select(session, *choice, "learned_protection")
        return super().planning_action(state, view, session=session, training=training, rng=rng)

    def snapshot(self):
        return super().snapshot()|{"schema": "genesis-feature-q-v18-adaptation"}
