from collections import Counter
from dataclasses import dataclass, field

from .community_trial import CommunityHabitat, CommunityLearner, CommunityPerception, CommunitySession
from .fauna import DOOR_IN, DOOR_OUT, SHELTER, clear_line
from .fear_trial import CAUTION_THRESHOLD, distance
from .learning import TURN_LEFT, TURN_RIGHT
from .planning import Goal, neighbor
from .rest_trial import REST

EPISODE_TICKS = 8
QUIET_TICKS = 3
EVIDENCE_THRESHOLD = .40
IMPACT_HEARING = 3.
LION_RETRY_LIMIT = 2
LION_PASSAGE_AVOID_TICKS = 24


@dataclass
class RefugeEvidence:
    direct_visual: int = 0
    direct_audible: int = 0
    witnessed: int = 0
    quiet_after_crossing: int = 0
    contrary: int = 0

    @property
    def confidence(self):
        points = (2.5*self.direct_visual + 1.5*self.direct_audible
                  + 2.*self.witnessed + min(1., .5*self.quiet_after_crossing))
        return min(.95, points/3.)/(1.+1.5*self.contrary)


@dataclass
class Passage:
    origin: tuple
    destination: tuple
    tick: int
    prior_threat: tuple
    quiet: int = 0


@dataclass
class CausalMemory:
    walls: set = field(default_factory=set)
    passages: set = field(default_factory=set)
    refuge: dict = field(default_factory=dict)
    recent: dict = field(default_factory=dict)
    counters: Counter = field(default_factory=Counter)
    last_evidence: dict = field(default_factory=dict)
    last_impact: tuple | None = None

    def evidence(self, cell):
        return self.refuge.setdefault(cell, RefugeEvidence())


@dataclass(frozen=True)
class SensoryFrame:
    position: tuple
    heading: int
    walls: frozenset
    actors: tuple
    threat: tuple | None
    threat_strength: float
    threat_source: str

    def cell(self, actor):
        return dict(self.actors).get(actor)


@dataclass(frozen=True)
class CausalPerception(CommunityPerception):
    refuges: tuple
    learned_passages: tuple
    learned_obstacles: tuple
    barrier_sound_direction: int


class CausalHabitat(CommunityHabitat):
    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.causal = [CausalMemory(), CausalMemory()]
        self.blocked_attempt = None
        self.lion_last_seen = None
        self.lion_avoid_passage_until = -1
        self.lion_last_block = -100
        self.lion_retry_count = 0

    def human_or_cat_prey(self):
        lion = self.lion
        candidates = [(b, i) for i, b in enumerate(self.bodies)
                      if b.alive and self.elevation[i] <= 1.5]
        if self.cat.alive:
            candidates.append((self.cat, None))
        visible = [(p, i) for p, i in candidates
                   if distance(lion.position, p.position) <= 4.
                   and self.line_clear(lion.position, p.position)
                   and not (self.ticks < self.lion_avoid_passage_until and p.position in self.shelter)]
        target = min(visible, key=lambda pi: distance(lion.position, pi[0].position)) if visible else None
        if target is not None:
            self.lion_last_seen = (target[0].position, self.ticks)
        return target

    def move_animal(self, animal, target):
        if animal.species != "lion" or target not in self.shelter:
            return super().move_animal(animal, target)
        if self.ticks < self.lion_avoid_passage_until:
            return
        inside,outside = min(self.entrances(),key=lambda pair:(
            not self.line_clear(pair[1],target), self.distance(animal.position,pair[1]))) if self.extra_entrances else (self.door_in,self.door_out)
        if animal.position != outside:
            return super().move_animal(animal, outside)
        animal.heading = self.bearing(outside, inside)
        animal.fatigue += .0015
        animal.counters["blocked_passage_attempts"] += 1
        self.blocked_attempt = (outside, inside)
        self.animal_event(animal, "blocked_passage_attempt")
        if self.ticks-self.lion_last_block > EPISODE_TICKS:
            self.lion_retry_count = 0
        self.lion_last_block = self.ticks
        self.lion_retry_count += 1
        if self.lion_retry_count >= LION_RETRY_LIMIT:
            self.lion_retry_count = 0
            self.lion_avoid_passage_until = self.ticks+LION_PASSAGE_AVOID_TICKS
            animal.counters["abandoned_blocked_passages"] += 1

    def tick_animal(self, animal, feedback):
        if animal.species != "lion":
            return super().tick_animal(animal, feedback)
        before = animal.position
        old_seen = self.lion_last_seen
        super().tick_animal(animal, feedback)
        if (animal.alive and animal.position == before and not animal.cooldown
                and self.blocked_attempt is None and self.ticks >= self.lion_avoid_passage_until
                and old_seen is not None
                and self.lion_last_seen == old_seen and animal.hunger >= .62
                and animal.thirst < .55 and animal.fatigue < .68
                and animal.behavior in ("resting", "wandering")
                and old_seen[0] in self.shelter and 0 < self.ticks-old_seen[1] <= 3):
            animal.behavior = "hunting"
            self.move_animal(animal, old_seen[0])

    def sensory_frame(self, index):
        b = self.bodies[index]
        if not b.alive or b.sleeping or self.required_action(index) is not None:
            return None
        pos = b.position
        visible = dict(self.visible_cells(pos, b.heading)[0])
        actors = [(index, pos)]
        peer = self.bodies[1-index]
        if peer.alive and peer.position in visible:
            actors.append((1-index, peer.position))
        for animal in self.animals:
            if animal.alive and animal.position in visible:
                actors.append((getattr(animal,"identity",animal.species), animal.position))
        walls = frozenset((pos, neighbor(pos, action)) for action in range(4)
                          if self.neighbor(pos, action) == pos)
        fear = self.update_fear(index)
        return SensoryFrame(pos, b.heading, walls, tuple(actors),
                            fear.threat_cell, fear.level, fear.source)

    def remember_obstacles(self, index, frame):
        memory = self.causal[index]
        for edge in frame.walls:
            if edge not in memory.walls:
                memory.counters["new_obstacle_edges"] += 1
            memory.walls.add(edge)
            memory.walls.add(edge[::-1])

    def has_local_barrier(self, frame):
        return any(self.inside(end) for _, end in frame.walls)

    def credit(self, index, cell, kind, tick):
        memory = self.causal[index]
        prior = memory.last_evidence.get(cell, -100)
        if tick-prior < EPISODE_TICKS:
            return False
        evidence = memory.evidence(cell)
        setattr(evidence, kind, getattr(evidence, kind)+1)
        memory.last_evidence[cell] = tick
        memory.counters[kind+"_episodes"] += 1
        self.event("causal_"+kind, index)
        self.events[-1]["tick"] = tick
        self.events[-1]["cell"] = list(cell)
        return True

    def learn_threat(self, index, species, position, direct):
        super().learn_threat(index, species, position, direct)
        memory = self.causal[index]
        if position in memory.refuge:
            memory.refuge[position].contrary += 1
            memory.counters["contrary_refuge_experiences"] += 1
        active = memory.recent.get(index)
        if active is not None and distance(position, active.destination) <= 1.:
            memory.recent.pop(index, None)

    def find_passages(self, index, before, after):
        memory = self.causal[index]
        tick = self.ticks
        for actor, origin in before.actors:
            if actor == "lion":
                continue
            destination = after.cell(actor)
            if destination is None or distance(origin, destination) != 1.:
                continue
            if actor == index:
                memory.passages.add((origin, destination))
                memory.passages.add((destination, origin))
                if not self.has_local_barrier(after):
                    continue
                threat = before.threat
                if (threat is None or before.threat_strength < CAUTION_THRESHOLD
                        or distance(origin, threat) > 3.
                        or distance(destination, threat) < distance(origin, threat)):
                    continue
            else:
                threat = before.cell("lion")
                if (threat is None or distance(origin, threat) > 3.
                        or distance(destination, threat) <= distance(origin, threat)):
                    continue
                memory.passages.add((origin, destination))
                memory.passages.add((destination, origin))
            active = memory.recent.get(actor)
            if active is not None and tick-active.tick <= EPISODE_TICKS and distance(destination, active.destination) <= 1.:
                continue
            memory.recent[actor] = Passage(origin, destination, tick, threat)
            memory.counters["own_escape_sequences_started" if actor == index
                            else "witnessed_escape_sequences_started"] += 1

    def connect_impact(self, index, before, after):
        if self.blocked_attempt is None:
            return
        origin, dest = self.blocked_attempt
        memory = self.causal[index]
        visible = after.cell("lion") == origin
        audible = distance(after.position, origin) <= IMPACT_HEARING
        if not (visible or audible):
            return
        memory.counters["visible_barrier_attempts" if visible else "audible_barrier_attempts"] += 1
        if audible:
            memory.last_impact = (self.ticks, self.bearing(after.position, origin))
        for actor, passage in list(memory.recent.items()):
            if self.ticks-passage.tick > EPISODE_TICKS:
                continue
            if visible and (passage.origin, passage.destination) != (origin, dest):
                continue
            observed_subject = after.cell(actor)
            if actor == index:
                if distance(after.position, passage.destination) > 1.:
                    continue
                if visible:
                    kind = "direct_visual"
                else:
                    sensed_direction = self.bearing(after.position, origin)
                    predicted_direction = self.bearing(after.position, passage.origin)
                    def band(d):
                        return 1 if d <= 1. else 2 if d <= 2. else 3
                    if (sensed_direction != predicted_direction
                            or band(distance(after.position, origin)) != band(distance(after.position, passage.origin))):
                        continue
                    kind = "direct_audible"
            else:
                if not visible or observed_subject != dest:
                    continue
                kind = "witnessed"
            if self.credit(index, passage.destination, kind, self.ticks):
                memory.recent.pop(actor, None)
                return
        if visible and before.cell("lion") == origin:
            for actor, cell in after.actors:
                if actor == "lion" or cell != dest or before.cell(actor) != dest:
                    continue
                kind = "direct_visual" if actor == index else "witnessed"
                if self.credit(index, cell, kind, self.ticks):
                    memory.recent.pop(actor, None)
                    break

    def update_quiet_sequences(self, index, after):
        memory = self.causal[index]
        for actor, passage in list(memory.recent.items()):
            age = self.ticks-passage.tick
            if age > EPISODE_TICKS:
                memory.recent.pop(actor, None)
                continue
            if actor != index:
                continue
            if distance(after.position, passage.destination) > 1.:
                memory.recent.pop(actor, None)
                continue
            if (after.cell("lion") is None
                    and after.threat_source not in ("sight", "sound", "contact", "alarm_and_sight")):
                passage.quiet += 1
            else:
                passage.quiet = 0
            if passage.quiet >= QUIET_TICKS:
                self.credit(index, passage.destination, "quiet_after_crossing", self.ticks)
                memory.recent.pop(actor, None)

    def step(self, actions):
        before = [self.sensory_frame(i) for i in range(2)]
        self.blocked_attempt = None
        result = super().step(actions)
        for i, start in enumerate(before):
            end = self.sensory_frame(i)
            if start is None or end is None:
                self.causal[i].recent.clear()
                continue
            self.remember_obstacles(i, start)
            self.remember_obstacles(i, end)
            self.find_passages(i, start, end)
            self.connect_impact(i, start, end)
            self.update_quiet_sequences(i, end)
        return result

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        memory = self.causal[index]
        places = {cell: (safe, risk, rested, deposited)
                  for cell, safe, risk, rested, deposited in view.places}
        for cell, evidence in memory.refuge.items():
            safe, risk, rested, deposited = places.get(cell, (0., 0., 0, 0))
            places[cell] = (max(safe, evidence.confidence), risk, rested, deposited)
        return CausalPerception(**(vars(view) | {"places": tuple(
            (cell, *values) for cell, values in sorted(places.items()))}),
            refuges=tuple(sorted((cell, evidence.confidence) for cell, evidence in memory.refuge.items())),
            learned_passages=tuple(sorted(memory.passages)),
            learned_obstacles=tuple(sorted(memory.walls)),
            barrier_sound_direction=memory.last_impact[1] if memory.last_impact is not None
            and self.ticks-memory.last_impact[0] <= 1 else 4)

    def causal_stats(self, index):
        memory = self.causal[index]
        return {
            "counters": dict(memory.counters),
            "last_barrier_sound": {"tick": memory.last_impact[0], "direction": memory.last_impact[1]} if memory.last_impact is not None else None,
            "refuge_hypotheses": [
                {"cell": list(cell), **vars(evidence), "confidence": evidence.confidence,
                 "in_shelter": cell in self.shelter}
                for cell, evidence in sorted(memory.refuge.items())],
            "known_obstacle_edges": [[list(a), list(b)] for a, b in sorted(memory.walls)],
            "known_passage_edges": [[list(a), list(b)] for a, b in sorted(memory.passages)],
            "pending_sequences": [
                {"actor": actor, "origin": list(p.origin), "destination": list(p.destination),
                 "tick": p.tick, "prior_threat": list(p.prior_threat), "quiet_ticks": p.quiet}
                for actor, p in sorted(memory.recent.items(), key=lambda item: str(item[0]))],
        }

    def experiment_stats(self, index):
        return super().experiment_stats(index) | {"causal": self.causal_stats(index)}

    def contact_summary(self):
        result = super().contact_summary()
        result["causal_trial"] = {
            "episode_ticks": EPISODE_TICKS,
            "quiet_ticks": QUIET_TICKS,
            "confidence_threshold": EVIDENCE_THRESHOLD,
            "lion_retry_limit": LION_RETRY_LIMIT,
            "lion_passage_avoid_ticks": LION_PASSAGE_AVOID_TICKS,
            "lion_blocked_passage_attempts": self.lion.counters["blocked_passage_attempts"],
            "individuals": [self.causal_stats(i) for i in range(2)],
        }
        return result


@dataclass
class CausalSession(CommunitySession):
    refuge_arrival_sites: Counter = field(default_factory=Counter)
    def perceive(self, view):
        super().perceive(view)
        if isinstance(view, CausalPerception):
            self.walls.update(view.learned_obstacles)
            self.traversed.update(view.learned_passages)

    def transition(self, before, action, after):
        if (self.goal is not None and self.goal.mode == "refuge"
                and self.planned_action == action):
            if after.position == self.goal.cell:
                self.stats["refuge_arrivals"] += 1
                self.refuge_arrival_sites[after.position] += 1
                self.goal, self.route, self.planned_action = None, (), None
        super().transition(before, action, after)

    def snapshot(self):
        return super().snapshot() | {"refuge_arrival_sites": [
            {"cell": list(cell), "arrivals": n} for cell, n in sorted(self.refuge_arrival_sites.items())]}


class CausalLearner(CommunityLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = CausalSession()

    def refuge_choice(self, view, session, *, threat=None):
        paths = session.paths(view)
        scores = []
        risk = {cell: value for cell, _, value, _, _ in view.places}
        for cell, strength in view.refuges:
            if strength < EVIDENCE_THRESHOLD or cell not in paths or risk.get(cell, 0.) >= 1.:
                continue
            cost, route = paths[cell]
            if cost > 8.:
                continue
            if threat is not None and route:
                next_cell = neighbor(view.position, route[0])
                if distance(next_cell, threat) < min(1.5, distance(view.position, threat)):
                    continue
            scores.append((strength/(1.+.17*cost), cell, route))
        return max(scores) if scores else None

    def select_refuge(self, view, session, choice):
        _, cell, route = choice
        if not route:
            session.goal, session.route, session.planned_action = None, (), None
            session.stats["refuge_monitoring_decisions"] += 1
            session.last_decision_mode = "refuge_monitor"
            if view.threat_cell is not None:
                dx = view.threat_cell[0]-view.position[0]
                dy = view.threat_cell[1]-view.position[1]
                heading = (1 if dx > 0 else 3) if abs(dx) >= abs(dy) else (2 if dy > 0 else 0)
                if view.heading != heading:
                    return self.scan_action(view)
            return REST
        goal = Goal(cell, "learned_refuge", REST, "refuge")
        session.goal, session.route, session.planned_action = goal, route, route[0]
        session.stats["refuge_route_decisions"] += 1
        session.last_decision_mode = "refuge_route"
        return route[0]

    def fear_action(self, view, session, rng, mode):
        if (isinstance(view, CausalPerception) and not view.elevated
                and max(view.needs) < .88 and view.threat_cell is not None
                and distance(view.position, view.threat_cell) > 0.):
            choice = self.refuge_choice(view, session, threat=view.threat_cell)
            if choice is not None:
                return self.select_refuge(view, session, choice)
        return super().fear_action(view, session, rng, mode)

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if (isinstance(view, CausalPerception) and not view.elevated
                and view.fear < CAUTION_THRESHOLD and max(view.needs) < .88
                and view.barrier_sound_direction not in (4, view.heading)
                and rng.random() < .25+.5*self.drives.curiosity):
            session.perceive(view)
            session.goal, session.route, session.planned_action = None, (), None
            session.stats["barrier_sound_orientation_decisions"] += 1
            session.last_decision_mode = "barrier_sound_orientation"
            return TURN_RIGHT if (view.barrier_sound_direction-view.heading)%4 in (1, 2) else TURN_LEFT
        if (isinstance(view, CausalPerception) and not view.elevated
                and view.fear < CAUTION_THRESHOLD and view.needs[2] >= .55
                and max(view.needs[:2]) < .72
                and any(strength >= EVIDENCE_THRESHOLD for _, strength in view.refuges)):
            session.perceive(view)
            choice = self.refuge_choice(view, session)
            if choice is not None and (session.goal is not None and session.goal.mode == "refuge"
                                      or rng.random() < .18*self.drives.survival):
                return self.select_refuge(view, session, choice)
        return super().planning_action(state, view, session=session, training=training, rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema": "genesis-feature-q-v12-causal"}
