from dataclasses import dataclass, field
from math import sqrt, hypot
from collections import Counter, deque
from random import Random

ACTIONS = ("north", "east", "south", "west", "eat", "drink", "rest", "turn_left", "turn_right", "orient", "signal", "bond_offer", "offspring_offer")
TURN_LEFT, TURN_RIGHT, ORIENT, SIGNAL, BOND, OFFSPRING = range(7, 13)
SIGHT_RANGE = 6.
HEARING_RANGE = 5.
DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))
SIZE = 9
TRIAL_STEPS = 360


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

    def __post_init__(self):
        self.intimacy_need = .35*self.drives.sexual_drive
        self.offspring_need = .35*self.drives.desire_for_children
        self.attachment_need = .35*self.drives.attachment

    def grow_reproductive_needs(self):
        for name, strength, rate in (
            ("intimacy_need", self.drives.sexual_drive, .008),
            ("offspring_need", self.drives.desire_for_children, .004),
            ("attachment_need", self.drives.attachment, .006),
        ):
            setattr(self, name, min(strength, getattr(self, name)+rate*strength))

    @property
    def alive(self):
        return self.health > 0

    def deficit(self):
        return .4*self.hunger + .45*self.thirst + .15*self.fatigue


class SharedHabitat:
    def __init__(self, seed, trial_limit=None, drives=None):
        rng = Random(seed)
        cells = [(x, y) for y in range(SIZE) for x in range(SIZE)]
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

    @staticmethod
    def neighbor(position, direction):
        dx, dy = DIRECTIONS[direction]
        x, y = position
        return (max(0, min(SIZE-1, x+dx)), max(0, min(SIZE-1, y+dy)))

    @staticmethod
    def bearing(origin, target):
        dx, dy = target[0]-origin[0], target[1]-origin[1]
        if not dx and not dy:
            return 4
        if abs(dx) >= abs(dy):
            return 1 if dx > 0 else 3
        return 2 if dy > 0 else 0

    def cue(self, position, resource):
        for direction in range(4):
            cell = self.neighbor(position, direction)
            if cell != position and resource(cell):
                return direction
        return 4

    def contact(self, index):
        body, peer = self.bodies[index], self.bodies[1-index]
        if not body.alive or not peer.alive:
            return (4, 3, 4)
        dx, dy = peer.position[0]-body.position[0], peer.position[1]-body.position[1]
        distance = hypot(dx, dy)
        if distance == 0:
            return (4, 3, 4)
        hx, hy = DIRECTIONS[body.heading]
        direction = self.bearing(body.position, peer.position)
        visible = distance <= SIGHT_RANGE and (dx*hx+dy*hy)/distance >= .5
        heard = peer.signaling and distance <= HEARING_RANGE
        band = (0 if distance <= 1.5 else 1 if distance <= 3 else 2) if visible else 3
        return (direction if visible else 4, band, direction if heard else 4)

    def peer_cue(self, index):
        return self.contact(index)[0]

    def observe(self, index):
        body = self.bodies[index]
        pos = body.position
        food = lambda cell: self.food.get(cell, 0) > 0
        water = self.water.__contains__
        contact = self.contact(index)
        peer_offer = self.bodies[1-index].offer if contact[0] != 4 or contact[2] != 4 else 0
        return (min(2, int(body.hunger*3)), min(2, int(body.thirst*3)),
                min(2, int(body.fatigue*3)), int(food(pos)), int(water(pos)),
                self.cue(pos, food), self.cue(pos, water), *contact,
                min(2, int(body.intimacy_need*3)), min(2, int(body.offspring_need*3)),
                min(2, int(body.attachment_need*3)), peer_offer)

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
            if (body.alive and (type(action) is not int or not 0 <= action < len(ACTIONS))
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
            body.hunger += .012
            body.thirst += .018
            body.fatigue += .010
            body.grow_reproductive_needs()
            if action < 4:
                body.heading = action
                if not contested and destinations[i] != origins[1-i]:
                    body.position = destinations[i]
                body.fatigue += .006
            elif action == 4 and self.food.get(body.position, 0):
                if body.hunger >= .05:
                    self.food[body.position] -= 1
                    body.hunger -= .34
            elif action == 5 and body.position in self.water:
                body.thirst -= .46
            elif action == 6:
                body.fatigue -= .14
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
            body.hunger, body.thirst, body.fatigue = map(
                clip, (body.hunger, body.thirst, body.fatigue))
            body.health = clip(body.health - .035*(
                max(0., body.hunger-.85) + max(0., body.thirst-.85) +
                max(0., body.fatigue-.95)))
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
                reward.append(.30*relief)
            return tuple(reward)
        return (0., 0.)

    def contact_summary(self):
        return {
            "initial_food": self.initial_food,
            "remaining_food": sum(self.food.values()),
            "mutual_visible_ticks": self.mutual_visible_ticks,
            "bond_agreements": self.bond_agreements,
            "offspring_agreements": self.offspring_agreements,
            "individuals": [dict(count) for count in self.contacts],
            "recent_events": list(self.events),
        }


class Learner:
    def __init__(self, name, seed, drives=None):
        self.name = name
        self.seed = seed
        self.drives = drives if drives is not None else Drives()
        self.rng = Random(seed)
        self.q = {}
        self.visits = {}
        self.observations = {}
        self.decisions = 0

    @property
    def epsilon(self):
        return max(.06, .35/(1+self.decisions/8000))

    def action_weights(self, state):
        weights = [1.]*len(ACTIONS)
        if len(state) < 14:
            return weights
        visible, _, audible = state[7:10]
        intimacy, offspring, attachment, invitation = state[10:14]
        if visible != 4 or audible != 4:
            pair = self.drives.sexual_drive*(.25+.75*intimacy/2)
            pair += .5*self.drives.attachment*(.25+.75*attachment/2)
            family = self.drives.desire_for_children*(.25+.75*offspring/2)
            weights[BOND] += 3*pair*(2 if invitation == 1 else 1)
            weights[OFFSPRING] += 3*family*(2 if invitation == 2 else 1)
        return weights

    def action(self, state, *, training=True, rng=None):
        rng = self.rng if rng is None else rng
        weights = self.action_weights(state)
        if training and rng.random() < self.epsilon:
            return rng.choices(range(len(ACTIONS)), weights=weights, k=1)[0]
        values = self.q.get(state)
        if values is None:
            return rng.choices(range(len(ACTIONS)), weights=weights, k=1)[0]
        best = max(values)
        candidates = [i for i, value in enumerate(values) if value == best]
        return rng.choices(candidates, weights=[weights[i] for i in candidates], k=1)[0]

    def learn(self, state, action, survival_reward, next_state, terminal, reproduction_reward=0.):
        key = (state, action)
        count = self.visits.get(key, 0) + 1
        self.visits[key] = count
        reward = self.drives.survival*2*survival_reward+reproduction_reward
        seen = self.observations.get(next_state, 0)+1
        self.observations[next_state] = seen
        reward += self.drives.curiosity*(.015/sqrt(count)+.015/sqrt(seen))
        values = self.q.setdefault(state, [0.]*len(ACTIONS))
        future = 0. if terminal else max(self.q.get(next_state, (0.,)))
        values[action] += .2*(reward + .96*future-values[action])
        self.decisions += 1

    def snapshot(self):
        return {
            "schema": "genesis-tabular-q-v3-three-drives",
            "name": self.name,
            "seed": self.seed,
            "drives": vars(self.drives).copy(),
            "actions": list(ACTIONS),
            "decisions": self.decisions,
            "q": [[list(state), values.copy()] for state, values in sorted(self.q.items())],
            "observations": [[list(state), count] for state, count in sorted(self.observations.items())],
            "visits": [[list(state), action, count]
                       for (state, action), count in sorted(self.visits.items())],
        }
