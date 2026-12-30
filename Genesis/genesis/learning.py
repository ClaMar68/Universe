from dataclasses import dataclass, field
from math import sqrt, hypot
from functools import lru_cache
from collections import Counter, deque
from random import Random

ACTIONS = ("north", "east", "south", "west", "eat", "drink", "rest", "turn_left", "turn_right", "orient", "signal", "bond_offer", "offspring_offer")
TURN_LEFT, TURN_RIGHT, ORIENT, SIGNAL, BOND, OFFSPRING = range(7, 13)
SIGHT_RANGE = 6.
HEARING_RANGE = 5.
DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))
SIZE = 9
TRIAL_STEPS = 1200
METABOLIC_MINUTES_PER_TICK = 5
SMELL_RANGE = 2.
CUE_NONE, CUE_SEEN, CUE_SMELLED, CUE_REMEMBERED = range(4)


def need_band(value):
    return min(4, int(value*5))


def urgency(value):
    return .25*value + .75*value*value


@lru_cache(maxsize=4096)
def local_cells(position, heading, size=SIZE, min_cell=0):
    x, y = position
    hx, hy = DIRECTIONS[heading]
    visible, smell = [], []
    radius = int(max(SIGHT_RANGE, SMELL_RANGE))
    for cy in range(max(min_cell, y-radius), min(min_cell+size, y+radius+1)):
        for cx in range(max(min_cell, x-radius), min(min_cell+size, x+radius+1)):
            dx, dy = cx-x, cy-y
            distance = hypot(dx, dy)
            if distance == 0 or distance <= SIGHT_RANGE and (dx*hx+dy*hy) >= .5*distance:
                visible.append(((cx, cy), distance))
            if 0 < distance <= SMELL_RANGE:
                smell.append(((cx, cy), distance))
    return tuple(sorted(visible, key=lambda entry: (entry[1], entry[0]))), tuple(sorted(smell, key=lambda entry: (entry[1], entry[0])))


@dataclass
class SpatialMemory:
    cells: dict = field(default_factory=dict)
    food: set = field(default_factory=set)
    water: set = field(default_factory=set)

    def remember(self, cell, food, water, tick):
        self.cells[cell] = (bool(food), bool(water), tick)
        for present, known in ((food, self.food), (water, self.water)):
            if present:
                known.add(cell)
            else:
                known.discard(cell)

    def snapshot(self):
        return [{"cell": list(cell), "food": food, "water": water, "last_seen_tick": tick}
                for cell, (food, water, tick) in sorted(self.cells.items())]



@dataclass(frozen=True)
class Drives:
    survival: float = .5
    curiosity: float = .5
    sexual_drive: float = .5
    desire_for_children: float = .5
    attachment: float = .5

    def __post_init__(self):
        if not all(0 <= value <= 1 for value in vars(self).values()):
            raise ValueError("Drive strengths must be between zero and one")


def clip(value):
    return min(1., max(0., value))


@dataclass
class Body:
    position: tuple[int, int]
    hunger: float = .35
    thirst: float = .35
    fatigue: float = .15
    health: float = 1.
    ticks: int = 0
    heading: int = 0
    signaling: bool = False
    drives: Drives = field(default_factory=Drives)
    intimacy_need: float = 0.
    offspring_need: float = 0.
    attachment_need: float = 0.
    offer: int = 0
    memory: SpatialMemory = field(default_factory=SpatialMemory)
    resource_cues: tuple = ((4, 4, CUE_NONE), (4, 4, CUE_NONE))
    cumulative_damage: Counter = field(default_factory=Counter)
    sleeping: bool = False
    resting_on: str | None = None

    def __post_init__(self):
        self.intimacy_need = .35*self.drives.sexual_drive
        self.offspring_need = .35*self.drives.desire_for_children
        self.attachment_need = .35*self.drives.attachment

    def grow_reproductive_needs(self):
        for name, strength, rate in (
            ("intimacy_need", self.drives.sexual_drive, .001),
            ("offspring_need", self.drives.desire_for_children, .0005),
            ("attachment_need", self.drives.attachment, .0008),
        ):
            setattr(self, name, min(strength, getattr(self, name)+rate*strength))

    @property
    def alive(self):
        return self.health > 0

    @property
    def energy(self):
        return 1.-self.fatigue

    def deficit(self):
        return .4*urgency(self.hunger) + .45*urgency(self.thirst) + .15*urgency(self.fatigue)

    def physical_capacity(self):
        return 1.-max(self.hunger, self.thirst, self.fatigue)**2


class SharedHabitat:
    action_names = ACTIONS
    size = SIZE
    min_cell = 0
    shared_human_cells = False

    def cell_range(self):
        return range(self.min_cell, self.min_cell+self.size)

    def inside(self, cell):
        return all(self.min_cell <= v < self.min_cell+self.size for v in cell)

    def __init__(self, seed, trial_limit=None, drives=None):
        rng = Random(seed)
        cells = [(x, y) for y in self.cell_range() for x in self.cell_range()]
        self.food = {cell: 7 for cell in rng.sample(cells, 18)}
        self.initial_food = sum(self.food.values())
        self.water = set(rng.sample(cells, 14))
        first = rng.choice(cells)
        nearby = [cell for cell in cells if 1.5 <= hypot(cell[0]-first[0], cell[1]-first[1]) <= 3.]
        second = rng.choice(nearby)
        traits = drives if drives is not None else (Drives(), Drives())
        if len(traits) != 2:
            raise ValueError("Two drive profiles are required")
        self.bodies = [
            Body(first, heading=self.bearing(first, second), drives=traits[0]),
            Body(second, heading=self.bearing(second, first), drives=traits[1]),
        ]
        self.ticks = 0
        self.trial_limit = trial_limit
        self.contacts = [Counter(), Counter()]
        self.mutual_visible_ticks = 0
        self.events = deque(maxlen=200)
        self.last_reproductive_feedback = (0., 0.)
        self.bond_agreements = 0
        self.offspring_agreements = 0

    def neighbor(self, position, direction):
        dx, dy = DIRECTIONS[direction]
        x, y = position
        return (max(self.min_cell, min(self.min_cell+self.size-1, x+dx)), max(self.min_cell, min(self.min_cell+self.size-1, y+dy)))

    @staticmethod
    def bearing(origin, target):
        dx, dy = target[0]-origin[0], target[1]-origin[1]
        if not dx and not dy:
            return 4
        if abs(dx) >= abs(dy):
            return 1 if dx > 0 else 3
        return 2 if dy > 0 else 0

    def visible_cells(self, position, heading):
        return local_cells(position, heading, self.size, self.min_cell)

    def food_visible_at(self,cell):
        return self.food.get(cell,0) > 0

    def food_here(self,index):
        return self.food.get(self.bodies[index].position,0) > 0

    def sense_resources(self, index):
        body = self.bodies[index]
        pos, memory = body.position, body.memory
        visible, nearby = self.visible_cells(pos, body.heading)
        seen_food, seen_water = [], []
        for cell, distance in visible:
            food, water = self.food_visible_at(cell), cell in self.water
            memory.remember(cell, food, water, self.ticks)
            if food:
                seen_food.append((cell, distance))
            if water:
                seen_water.append((cell, distance))

        def describe(cell, distance, source):
            band = 0 if distance == 0 else 1 if distance <= 1 else 2 if distance <= 3 else 3
            return self.bearing(pos, cell), band, source

        def nearest(seen, known, odor=False):
            if seen and seen[0][1] == 0:
                return describe(*seen[0], CUE_SEEN)
            scented = next(((cell, distance) for cell, distance in nearby
                            if self.food_visible_at(cell)), None) if odor else None
            if seen and (scented is None or seen[0][1] <= scented[1]):
                return describe(*seen[0], CUE_SEEN)
            if scented is not None:
                return self.bearing(pos, scented[0]), 2, CUE_SMELLED
            if known:
                cell = min(known, key=lambda cell: (hypot(cell[0]-pos[0], cell[1]-pos[1]), cell))
                return describe(cell, hypot(cell[0]-pos[0], cell[1]-pos[1]), CUE_REMEMBERED)
            return 4, 4, CUE_NONE

        body.resource_cues = (nearest(seen_food, memory.food, True), nearest(seen_water, memory.water))
        return body.resource_cues

    def contact(self, index):
        body, peer = self.bodies[index], self.bodies[1-index]
        if not body.alive or not peer.alive:
            return (4, 3, 4)
        dx, dy = peer.position[0]-body.position[0], peer.position[1]-body.position[1]
        distance = hypot(dx, dy)
        if distance == 0:
            if self.shared_human_cells:
                direction = 1 if index == 0 else 3
                return (direction, 0, direction if peer.signaling else 4)
            return (4, 3, 4)
        hx, hy = DIRECTIONS[body.heading]
        direction = self.bearing(body.position, peer.position)
        visible = distance <= SIGHT_RANGE and (dx*hx+dy*hy)/distance >= .5
        heard = peer.signaling and distance <= HEARING_RANGE
        band = (0 if distance <= 1.5 else 1 if distance <= 3 else 2) if visible else 3
        return (direction if visible else 4, band, direction if heard else 4)

    def peer_cue(self, index):
        return self.contact(index)[0]

    def perceived_walls(self, index):
        pos = self.bodies[index].position
        return sum(1 << d for d in range(4) if self.neighbor(pos, d) == pos)

    def observe(self, index):
        body = self.bodies[index]
        pos = body.position
        food, water = self.sense_resources(index)
        contact = self.contact(index)
        peer_offer = self.bodies[1-index].offer if contact[0] != 4 or contact[2] != 4 else 0
        walls = self.perceived_walls(index)
        return (need_band(body.hunger), need_band(body.thirst), need_band(body.fatigue),
                int(self.food_here(index)), int(pos in self.water),
                food[0], water[0], *contact,
                need_band(body.intimacy_need), need_band(body.offspring_need),
                need_band(body.attachment_need), peer_offer,
                food[1], water[1], food[2], water[2], need_band(1-body.health), walls)

    @property
    def finished(self):
        return (self.trial_limit is not None and self.ticks >= self.trial_limit
                or not any(body.alive for body in self.bodies))

    def event(self, kind, actor=None, target=None):
        self.events.append(dict(tick=self.ticks+1, kind=kind, actor=actor, target=target))

    def step(self, actions):
        if self.finished:
            raise RuntimeError("The test episode has ended")
        if len(actions) != 2:
            raise ValueError("Both individuals must have an action slot")
        for body, action in zip(self.bodies, actions):
            if (body.alive and (type(action) is not int or not 0 <= action < len(self.action_names))
                    or not body.alive and action is not None):
                raise ValueError("Invalid action for current body")
        old_contacts = [self.contact(i) for i in range(2)]
        old_offers = [body.offer for body in self.bodies]
        origins = [body.position for body in self.bodies]
        destinations = [self.neighbor(body.position, action)
                        if action is not None and action < 4 else body.position
                        for body, action in zip(self.bodies, actions)]
        contested = destinations[0] == destinations[1]
        feedback = [0., 0.]
        for i, (body, action) in enumerate(zip(self.bodies, actions)):
            body.signaling = False
            body.offer = 0
            if action is None:
                continue
            previous_deficit, previous_health = body.deficit(), body.health
            hunger, thirst, fatigue = self.metabolic_rates(i)
            body.hunger += hunger
            body.thirst += thirst
            body.fatigue += fatigue
            body.grow_reproductive_needs()
            if action < 4:
                body.heading = action
                if (self.shared_human_cells or not contested and destinations[i] != origins[1-i]) and self.can_move(i):
                    body.position = destinations[i]
                body.fatigue += .0015
            elif action == 4:
                self.contacts[i]["eat_attempts"] += 1
                if self.consume_food(i):
                    body.hunger -= .34
                    self.contacts[i]["food_eaten"] += 1
                    self.event("ate", i)
            elif action == 5:
                self.contacts[i]["drink_attempts"] += 1
                relief = self.drink_water(i) if body.thirst >= .05 else 0.
                if relief > 0.:
                    body.thirst -= relief
                    self.contacts[i]["water_drunk"] += 1
                    self.event("drank", i)
            elif action == 6:
                body.fatigue -= self.rest_recovery(i)
            elif action == TURN_LEFT:
                body.heading = (body.heading-1)%4
            elif action == TURN_RIGHT:
                body.heading = (body.heading+1)%4
            elif action == ORIENT:
                visual, _, audible = old_contacts[i]
                direction = visual if visual != 4 else audible
                if direction != 4:
                    body.heading = direction
                    self.contacts[i]["oriented_to_peer"] += 1
                    self.event("orient", i, 1-i)
            elif action in (SIGNAL, BOND, OFFSPRING):
                body.signaling = True
                self.contacts[i]["signals_emitted"] += 1
                if action == SIGNAL:
                    self.event("signal", i)
                else:
                    body.offer = 1 if action == BOND else 2
                    label = "bond_offer" if action == BOND else "offspring_offer"
                    self.contacts[i][label] += 1
                    self.event(label, i)
            elif action >= len(ACTIONS):
                self.apply_object_action(i, action)
            body.hunger, body.thirst, body.fatigue = map(
                clip, (body.hunger, body.thirst, body.fatigue))
            damage_by_need = {
                "hunger": .0008*max(0., body.hunger-.85)/.15,
                "thirst": .004*max(0., body.thirst-.85)/.15,
                "fatigue": .0005*max(0., body.fatigue-.95)/.05,
            }
            body.cumulative_damage.update(damage_by_need)
            damage = sum(damage_by_need.values())
            recovery = self.health_recovery(i)
            body.health = clip(body.health - damage + recovery)
            body.ticks += 1
            if not body.alive:
                body.signaling = False
                body.offer = 0
                self.event("death", i)
            feedback[i] = previous_deficit-body.deficit() + 2*(body.health-previous_health)
        contacts = [self.contact(i) for i in range(2)]
        for i, (visible, band, audible) in enumerate(contacts):
            if visible != 4:
                self.contacts[i]["visible_ticks"] += 1
                if old_contacts[i][0] == 4:
                    self.event("sighted", i, 1-i)
                if band == 0:
                    self.contacts[i]["near_visible_ticks"] += 1
            if audible != 4:
                self.contacts[i]["signals_received"] += 1
                self.event("heard", i, 1-i)
            if actions[i] in (SIGNAL, BOND, OFFSPRING) and old_contacts[i][2] != 4:
                self.contacts[i]["signal_after_hearing"] += 1
                self.event("signal_after_hearing", i, 1-i)
        if all(c[0] != 4 for c in contacts):
            self.mutual_visible_ticks += 1
        self.last_reproductive_feedback = self.resolve_offers(actions, old_offers, old_contacts)
        self.ticks += 1
        return tuple(feedback)

    def resolve_offers(self, actions, previous, old_contacts):
        a, b = self.bodies
        if not (a.alive and b.alive):
            return (0., 0.)
        distance = hypot(a.position[0]-b.position[0], a.position[1]-b.position[1])
        if distance > 1.5:
            return (0., 0.)
        for intention, action_id in ((1, BOND), (2, OFFSPRING)):
            current = [action == action_id for action in actions]
            known = [old_contacts[i][0] != 4 or old_contacts[i][2] != 4 for i in range(2)]
            match = all(current) and all(known)
            for i in range(2):
                j = 1-i
                match |= (current[i] and known[i] and previous[j] == intention
                          and actions[j] in (6, ORIENT, action_id))
            if not match:
                continue
            if intention == 1:
                self.bond_agreements += 1
                self.event("mutual_bond", None)
                attributes = ("intimacy_need", "attachment_need")
            else:
                self.offspring_agreements += 1
                self.event("mutual_offspring_intention", None)
                attributes = ("offspring_need", "attachment_need")
            reward = []
            for body in self.bodies:
                relief = sum(getattr(body, field) for field in attributes)
                for field in attributes:
                    setattr(body, field, 0.)
                body.offer = 0
                reward.append(.30*relief*body.physical_capacity())
            return tuple(reward)
        return (0., 0.)

    def metabolic_rates(self, index):
        return .0012, .0022, .004

    def health_recovery(self, index):
        body = self.bodies[index]
        return .0006 if max(body.hunger, body.thirst, body.fatigue) < .6 else 0.

    def rest_recovery(self, index):
        return .024

    def required_action(self, index):
        return None

    def can_move(self, index):
        return True

    def can_drink(self, index):
        return self.bodies[index].position in self.water

    def drink_water(self, index):
        return .46 if self.can_drink(index) else 0.

    def consume_food(self, index):
        body = self.bodies[index]
        if self.food.get(body.position, 0) and body.hunger >= .05:
            self.food[body.position] -= 1
            return True
        return False

    def apply_object_action(self, index, action):
        raise ValueError("No object actions in this habitat")

    def food_remaining(self):
        return sum(self.food.values())

    def contact_summary(self):
        return {
            "initial_food": self.initial_food,
            "remaining_food": self.food_remaining(),
            "mutual_visible_ticks": self.mutual_visible_ticks,
            "bond_agreements": self.bond_agreements,
            "offspring_agreements": self.offspring_agreements,
            "individuals": [dict(count) for count in self.contacts],
            "recent_events": list(self.events),
        }


class Learner:
    action_names = ACTIONS
    discount = .96
    trace_decay = .65

    def __init__(self, name, seed, drives=None):
        self.name = name
        self.seed = seed
        self.drives = drives if drives is not None else Drives()
        self.rng = Random(seed)
        self.weights = {}
        self.visits = {}
        self.observations = {}
        self.traces = {}
        self.decisions = 0

    @property
    def epsilon(self):
        return max(.10, .45/(1+self.decisions/1600))

    def action_weights(self, state):
        weights = [1.]*len(self.action_names)
        visible, _, audible = state[7:10]
        intimacy, offspring, attachment, invitation = state[10:14]
        if visible != 4 or audible != 4:
            capacity = 1.-(max(state[:3])/4)**2
            pair = self.drives.sexual_drive*(.25+.75*intimacy/4)
            pair += .5*self.drives.attachment*(.25+.75*attachment/4)
            family = self.drives.desire_for_children*(.25+.75*offspring/4)
            weights[BOND] += 3*capacity*pair*(2 if invitation == 1 else 1)
            weights[OFFSPRING] += 3*capacity*family*(2 if invitation == 2 else 1)
        return weights

    @staticmethod
    def features(state, action):
        h, t, f, food, water, fd, wd, peer, distance, audible, intimate, offspring, attachment, offer, fr, wr, fs, ws, damage, walls = state
        group = "move" if action < 4 else ACTIONS[action]
        common = ((group, "bias"), (group, "hunger", h), (group, "thirst", t),
                  (group, "fatigue", f), (group, "damage", damage))
        if action < 4:
            def relative(direction):
                return (direction-action)%4 if direction < 4 else 4
            rf, rw = relative(fd), relative(wd)
            return common + (("move", "food", rf, fr, h),
                             ("move", "water", rw, wr, t),
                             ("move", "food_bearing", rf, h),
                             ("move", "water_bearing", rw, t),
                             ("move", "food_source", rf, fs),
                             ("move", "water_source", rw, ws),
                             ("move", "blocked", int(bool(walls & (1 << action)))),
                             ("move", "at_resource", food, water),
                             ("move", "peer", relative(peer), distance))
        if action in (4, 5, 6):
            return common + ((group, "food_here", food, h), (group, "water_here", water, t),
                             (group, "food_here_general", food), (group, "water_here_general", water))
        return common + ((group, "contact", int(peer != 4), int(audible != 4), distance),
                         (group, "social", intimate, offspring, attachment, offer),
                         (group, "resources", food, water))

    def value(self, state, action):
        return sum(self.weights.get(key, 0.) for key in self.features(state, action))

    def action_values(self, state):
        if not self.weights:
            return [0.]*len(self.action_names)
        return [self.value(state, a) for a in range(len(self.action_names))]

    def action(self, state, *, training=True, rng=None):
        rng = self.rng if rng is None else rng
        weights = self.action_weights(state)
        if training and rng.random() < self.epsilon:
            return rng.choices(range(len(self.action_names)), weights=weights, k=1)[0]
        values = self.action_values(state)
        best = max(values)
        candidates = [i for i, value in enumerate(values) if value == best]
        return rng.choices(candidates, weights=[weights[i] for i in candidates], k=1)[0]

    def learn(self, state, action, survival_reward, next_state, terminal, reproduction_reward=0., sensory_bonus=0.):
        key = (state, action)
        count = self.visits.get(key, 0) + 1
        self.visits[key] = count
        reward = self.drives.survival*2*survival_reward+reproduction_reward+self.drives.curiosity*sensory_bonus
        seen = self.observations.get(next_state, 0)+1
        self.observations[next_state] = seen
        reward += self.drives.curiosity*(.0015/sqrt(count)+.0015/sqrt(seen))
        features = self.features(state, action)
        prediction = sum(self.weights.get(k, 0.) for k in features)
        if prediction < max(self.action_values(state))-1e-12:
            self.traces.clear()
        future = 0. if terminal else max(self.action_values(next_state))
        delta = reward + self.discount*future-prediction
        for k in list(self.traces):
            self.traces[k] *= self.discount*self.trace_decay
            if self.traces[k] < .005:
                del self.traces[k]
        for k in features:
            self.traces[k] = 1.
        rate = .25/len(features)
        for k, trace in self.traces.items():
            self.weights[k] = max(-2., min(2., self.weights.get(k, 0.)+rate*delta*trace))
        if terminal:
            self.traces.clear()
        self.decisions += 1

    def snapshot(self):
        return {
            "schema": "genesis-feature-q-v4",
            "name": self.name,
            "seed": self.seed,
            "drives": vars(self.drives).copy(),
            "actions": list(self.action_names),
            "decisions": self.decisions,
            "weights": [[list(key), value] for key, value in sorted(self.weights.items())],
            "observations": [[list(state), count] for state, count in sorted(self.observations.items())],
            "visits": [[list(state), action, count]
                       for (state, action), count in sorted(self.visits.items())],
        }
