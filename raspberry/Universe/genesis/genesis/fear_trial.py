from collections import Counter
from dataclasses import dataclass, field
from math import hypot

from .fauna import clear_line
from .learning import DIRECTIONS, TURN_LEFT, TURN_RIGHT
from .planning import Perception, PlanningLearner, neighbor
from .rest_trial import RestHabitat

FEAR_DECAY = .12
THREAT_MEMORY_TICKS = 5
CAUTION_THRESHOLD = .25
DIRECT_ASSOCIATION = 1.
WITNESSED_ASSOCIATION = .65


def distance(a, b):
    return hypot(a[0]-b[0], a[1]-b[1])


def flight_threshold(survival):
    return .56-.12*survival


@dataclass
class FearMemory:
    associations: dict = field(default_factory=dict)
    level: float = 0.
    threat_cell: tuple | None = None
    threat_species: str | None = None
    source: str = "none"
    perceived_tick: int = -1
    updated_tick: int = -1
    first_learned_tick: int | None = None
    counters: Counter = field(default_factory=Counter)


@dataclass(frozen=True)
class FearPerception(Perception):
    fear: float
    threat_cell: tuple | None
    threat_species: str | None
    threat_source: str
    heading: int


class FearHabitat(RestHabitat):
    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.fear_memory = [FearMemory(), FearMemory()]

    def learn_threat(self, index, species, position, direct):
        memory = self.fear_memory[index]
        prior = memory.associations.get(species, 0.)
        strength = DIRECT_ASSOCIATION if direct else min(.9, max(WITNESSED_ASSOCIATION, prior+.12))
        memory.associations[species] = max(prior, strength)
        if memory.first_learned_tick is None:
            memory.first_learned_tick = self.ticks
            self.event("learned_fear_"+species, index)
            self.events[-1]["tick"] = self.ticks
        memory.counters["direct_experiences" if direct else "witnessed_experiences"] += 1
        memory.level = max(memory.level, strength)
        memory.threat_cell, memory.threat_species = position, species
        memory.perceived_tick = self.ticks
        memory.source = "contact" if direct else "witnessed_attack"

    def lion_attack(self, prey, index, feedback):
        before = self.lion.counters["attacks"]
        position = prey.position
        super().lion_attack(prey, index, feedback)
        if self.lion.counters["attacks"] == before:
            return
        if index is not None:
            self.learn_threat(index, self.lion.species, position, True)
        for i, body in enumerate(self.bodies):
            if i == index or not body.alive or body.sleeping:
                continue
            visible, _ = self.visible_cells(body.position, body.heading)
            if distance(body.position, position) <= 3. and any(cell == position for cell, _ in visible):
                self.learn_threat(i, self.lion.species, position, False)

    def perceived_threat(self, index):
        memory = self.fear_memory[index]
        body = self.bodies[index]
        if body.sleeping or not body.alive or not memory.associations:
            return None
        visible = dict(self.visible_cells(body.position, body.heading)[0])
        candidates = []
        for animal in self.animals:
            strength = memory.associations.get(animal.species, 0.)
            if not animal.alive or not strength:
                continue
            if animal.position in visible:
                cell = animal.position
                source = "contact" if cell == body.position else "sight"
                sensed_distance = visible[cell]
            elif (animal.species == "lion" and animal.behavior in ("hunting", "attacking")
                  and distance(body.position, animal.position) <= 3.
                  and self.line_clear(body.position, animal.position)):
                direction, band = self.animal_cue(index, animal, visible)
                if direction == 4:
                    continue
                dx, dy = DIRECTIONS[direction]
                sensed_distance = 1 if band == 1 else 2
                cell = (body.position[0]+dx*sensed_distance, body.position[1]+dy*sensed_distance)
                source = "sound"
            else:
                continue
            intensity = strength*max(.15, 1.-.12*sensed_distance)
            candidates.append((intensity, cell, animal.species, source))
        return max(candidates) if candidates else None

    def update_fear(self, index):
        memory = self.fear_memory[index]
        if memory.updated_tick == self.ticks:
            return memory
        elapsed = max(1, self.ticks-memory.updated_tick)
        memory.updated_tick = self.ticks
        if memory.perceived_tick != self.ticks:
            memory.level = max(0., memory.level-FEAR_DECAY*elapsed)
        perceived = self.perceived_threat(index)
        if perceived is not None:
            intensity, cell, species, source = perceived
            memory.level = max(memory.level, intensity)
            memory.threat_cell, memory.threat_species = cell, species
            memory.perceived_tick, memory.source = self.ticks, source
        elif memory.perceived_tick == self.ticks:
            pass
        elif self.ticks-memory.perceived_tick <= THREAT_MEMORY_TICKS and memory.threat_cell is not None:
            memory.source = "memory"
        else:
            memory.threat_cell, memory.threat_species = None, None
            memory.source = "none"
        return memory

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        memory = self.update_fear(index)
        return FearPerception(**vars(view), fear=memory.level, threat_cell=memory.threat_cell,
                              threat_species=memory.threat_species, threat_source=memory.source,
                              heading=self.bodies[index].heading)

    def step(self, actions):
        if self.finished or len(actions) != 2 or any(
                (body.alive and (type(action) is not int or not 0 <= action < len(self.action_names)))
                or (not body.alive and action is not None)
                for body, action in zip(self.bodies, actions)):
            return super().step(actions)
        previous = []
        for i, body in enumerate(self.bodies):
            memory = self.update_fear(i)
            awake = body.alive and self.required_action(i) is None
            active = awake and memory.threat_cell is not None and memory.level >= CAUTION_THRESHOLD
            high = active and memory.level >= flight_threshold(body.drives.survival)
            previous.append((body.position, memory.threat_cell, active, high))
            if active:
                memory.counters["fear_ticks"] += 1
                memory.counters["high_fear_ticks"] += int(high)
                memory.counters["sensed_threat_ticks"] += int(memory.source != "memory")
        result = super().step(actions)
        for i, (origin, threat, active, high) in enumerate(previous):
            body = self.bodies[i]
            memory = self.fear_memory[i]
            if active and actions[i] < 4:
                memory.counters["fear_move_attempts"] += 1
                if distance(body.position, threat) > distance(origin, threat):
                    memory.counters["away_steps"] += 1
                    if high:
                        memory.counters["high_fear_away_steps"] += 1
                elif body.position == origin:
                    memory.counters["blocked_fear_moves"] += 1
            self.update_fear(i)
            if not body.alive:
                memory.level = 0.
                memory.threat_cell, memory.threat_species = None, None
                memory.source = "none"
        return result

    def fear_stats(self, index):
        memory = self.fear_memory[index]
        return {
            "level": memory.level, "learned_associations": dict(memory.associations),
            "first_learned_tick": memory.first_learned_tick,
            "last_known_threat_cell": list(memory.threat_cell) if memory.threat_cell is not None else None,
            "threat_species": memory.threat_species, "source": memory.source,
            "last_perceived_tick": memory.perceived_tick if memory.perceived_tick >= 0 else None,
            "flight_threshold": flight_threshold(self.bodies[index].drives.survival),
            "counters": dict(memory.counters),
        }

    def experiment_stats(self, index):
        result = super().experiment_stats(index)
        result["fear"] = self.fear_stats(index)
        return result

    def contact_summary(self):
        result = super().contact_summary()
        result["fear_trial"] = {
            "memory_ticks": THREAT_MEMORY_TICKS, "decay_per_tick": FEAR_DECAY,
            "caution_threshold": CAUTION_THRESHOLD,
            "individuals": [self.fear_stats(i) for i in range(2)],
        }
        return result


class FearLearner(PlanningLearner):
    def escape_options(self, view, session):
        if view.elevated or view.threat_cell is None:
            return []
        origin = view.position
        return [(distance(neighbor(origin, action), view.threat_cell), action)
                for action in range(4)
                if not view.walls & (1 << action)
                and (origin, neighbor(origin, action)) not in session.walls
                and (origin, neighbor(origin, action)) not in session.temporary_blocks]

    def scan_action(self, view):
        threat = view.threat_cell
        if threat is not None:
            dx, dy = threat[0]-view.position[0], threat[1]-view.position[1]
            direction = 1 if abs(dx) >= abs(dy) and dx > 0 else 3 if abs(dx) >= abs(dy) and dx < 0 else 2 if dy > 0 else 0
            return TURN_RIGHT if (direction-view.heading)%4 in (1, 2) else TURN_LEFT
        return TURN_LEFT

    def fear_action(self, view, session, rng, mode):
        session.goal, session.route, session.planned_action = None, (), None
        options = self.escape_options(view, session)
        current_distance = distance(view.position, view.threat_cell)
        if options:
            best = max(d for d, _ in options)
            if best >= current_distance-1e-12:
                session.last_decision_mode = mode
                session.stats[mode+"_decisions"] += 1
                return rng.choice([action for d, action in options if abs(d-best) < 1e-12])
        session.last_decision_mode = "fear_scan"
        session.stats["fear_scan_decisions"] += 1
        return self.scan_action(view)

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if isinstance(view, FearPerception) and view.threat_cell is not None:
            if view.fear >= flight_threshold(self.drives.survival):
                session.perceive(view)
                return self.fear_action(view, session, rng, "flight")
            action = super().planning_action(state, view, session=session, training=training, rng=rng)
            if (view.fear >= CAUTION_THRESHOLD and not view.elevated and action < 4
                and distance(neighbor(view.position, action), view.threat_cell) < distance(view.position, view.threat_cell)):
                return self.fear_action(view, session, rng, "avoidance")
            return action
        return super().planning_action(state, view, session=session, training=training, rng=rng)

    def snapshot(self):
        result = super().snapshot()
        result["schema"] = "genesis-feature-q-v10-fear"
        return result
