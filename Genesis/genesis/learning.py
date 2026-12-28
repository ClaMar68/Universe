from dataclasses import dataclass
from math import sqrt
from random import Random

ACTIONS = ("north", "east", "south", "west", "eat", "drink", "rest")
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

    @property
    def alive(self):
        return self.health > 0

    def deficit(self):
        return .4*self.hunger + .45*self.thirst + .15*self.fatigue


class SharedHabitat:
    def __init__(self, seed):
        rng = Random(seed)
        cells = [(x, y) for y in range(SIZE) for x in range(SIZE)]
        self.food = {cell: 7 for cell in rng.sample(cells, 18)}
        self.water = set(rng.sample(cells, 14))
        self.bodies = [Body(position) for position in rng.sample(cells, 2)]
        self.ticks = 0

    @staticmethod
    def neighbor(position, direction):
        dx, dy = DIRECTIONS[direction]
        x, y = position
        return (max(0, min(SIZE-1, x+dx)), max(0, min(SIZE-1, y+dy)))

    def cue(self, position, resource):
        for direction in range(4):
            cell = self.neighbor(position, direction)
            if cell != position and resource(cell):
                return direction
        return 4

    def peer_cue(self, index):
        body, peer = self.bodies[index], self.bodies[1-index]
        x, y = body.position
        dx, dy = peer.position[0]-x, peer.position[1]-y
        if not peer.alive or max(abs(dx), abs(dy)) > 2:
            return 4
        if abs(dx) >= abs(dy):
            return 1 if dx > 0 else 3
        return 2 if dy > 0 else 0

    def observe(self, index):
        body = self.bodies[index]
        pos = body.position
        food = lambda cell: self.food.get(cell, 0) > 0
        water = self.water.__contains__
        return (min(2, int(body.hunger*3)), min(2, int(body.thirst*3)),
                min(2, int(body.fatigue*3)), int(food(pos)), int(water(pos)),
                self.cue(pos, food), self.cue(pos, water), self.peer_cue(index))

    @property
    def finished(self):
        return self.ticks >= TRIAL_STEPS or not any(body.alive for body in self.bodies)

    def step(self, actions):
        if self.finished:
            raise RuntimeError("The test episode has ended")
        if len(actions) != 2:
            raise ValueError("Both individuals must have an action slot")
        for body, action in zip(self.bodies, actions):
            if (body.alive and (type(action) is not int or not 0 <= action < len(ACTIONS))
                    or not body.alive and action is not None):
                raise ValueError("Invalid action for current body")
        origins = [body.position for body in self.bodies]
        destinations = [self.neighbor(body.position, action)
                        if action is not None and action < 4 else body.position
                        for body, action in zip(self.bodies, actions)]
        contested = destinations[0] == destinations[1]
        feedback = [0., 0.]
        for i, (body, action) in enumerate(zip(self.bodies, actions)):
            if action is None:
                continue
            previous_deficit, previous_health = body.deficit(), body.health
            body.hunger += .012
            body.thirst += .018
            body.fatigue += .010
            if action < 4:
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
            body.hunger, body.thirst, body.fatigue = map(
                clip, (body.hunger, body.thirst, body.fatigue))
            body.health = clip(body.health - .035*(
                max(0., body.hunger-.85) + max(0., body.thirst-.85) +
                max(0., body.fatigue-.95)))
            body.ticks += 1
            feedback[i] = previous_deficit-body.deficit() + 2*(body.health-previous_health)
        self.ticks += 1
        return tuple(feedback)


class Learner:
    def __init__(self, name, seed, drives=None):
        self.name = name
        self.seed = seed
        self.drives = drives if drives is not None else Drives()
        self.rng = Random(seed)
        self.q = {}
        self.visits = {}
        self.decisions = 0

    @property
    def epsilon(self):
        return max(.06, .35/(1+self.decisions/8000))

    def action(self, state, *, training=True, rng=None):
        rng = self.rng if rng is None else rng
        if training and rng.random() < self.epsilon:
            return rng.randrange(len(ACTIONS))
        values = self.q.get(state)
        if values is None:
            return rng.randrange(len(ACTIONS))
        best = max(values)
        return rng.choice([i for i, value in enumerate(values) if value == best])

    def learn(self, state, action, survival_reward, next_state, terminal):
        key = (state, action)
        count = self.visits.get(key, 0) + 1
        self.visits[key] = count
        reward = self.drives.survival*2*survival_reward
        reward += .025*self.drives.curiosity/sqrt(count)
        values = self.q.setdefault(state, [0.]*len(ACTIONS))
        future = 0. if terminal else max(self.q.get(next_state, (0.,)))
        values[action] += .2*(reward + .96*future-values[action])
        self.decisions += 1

    def snapshot(self):
        return {
            "schema": "genesis-tabular-q-v2-shared",
            "name": self.name,
            "seed": self.seed,
            "drives": vars(self.drives).copy(),
            "actions": list(ACTIONS),
            "decisions": self.decisions,
            "q": [[list(state), values.copy()] for state, values in sorted(self.q.items())],
            "visits": [[list(state), action, count]
                       for (state, action), count in sorted(self.visits.items())],
        }
