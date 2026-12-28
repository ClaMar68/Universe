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


class TestHabitat:
    __test__ = False

    def __init__(self, seed):
        rng = Random(seed)
        cells = [(x, y) for y in range(SIZE) for x in range(SIZE)]
        food = rng.sample(cells, 18)
        water = rng.sample(cells, 14)
        self.food = {cell: 7 for cell in food}
        self.water = set(water)
        self.position = rng.choice(cells)
        self.hunger = .35
        self.thirst = .35
        self.fatigue = .15
        self.health = 1.
        self.ticks = 0

    def neighbor(self, direction):
        dx, dy = DIRECTIONS[direction]
        x, y = self.position
        return (max(0, min(SIZE-1, x+dx)), max(0, min(SIZE-1, y+dy)))

    def cue(self, resource):
        for direction in range(4):
            cell = self.neighbor(direction)
            if cell != self.position and resource(cell):
                return direction
        return 4

    def observe(self):
        food = lambda cell: self.food.get(cell, 0) > 0
        water = self.water.__contains__
        return (min(2, int(self.hunger*3)), min(2, int(self.thirst*3)),
                min(2, int(self.fatigue*3)), int(food(self.position)),
                int(water(self.position)), self.cue(food), self.cue(water))

    def deficit(self):
        return .4*self.hunger + .45*self.thirst + .15*self.fatigue

    @property
    def finished(self):
        return self.health <= 0 or self.ticks >= TRIAL_STEPS

    def step(self, action):
        if self.finished:
            raise RuntimeError("The test episode has ended")
        if not 0 <= action < len(ACTIONS):
            raise ValueError("Invalid action")
        previous_deficit, previous_health = self.deficit(), self.health
        self.hunger += .012
        self.thirst += .018
        self.fatigue += .010
        if action < 4:
            self.position = self.neighbor(action)
            self.fatigue += .006
        elif action == 4 and self.food.get(self.position, 0):
            if self.hunger >= .05:
                self.food[self.position] -= 1
                self.hunger -= .34
        elif action == 5 and self.position in self.water:
            self.thirst -= .46
        elif action == 6:
            self.fatigue -= .14
        self.hunger, self.thirst, self.fatigue = map(
            clip, (self.hunger, self.thirst, self.fatigue))
        self.health = clip(self.health - .035*(
            max(0., self.hunger-.85) + max(0., self.thirst-.85) +
            max(0., self.fatigue-.95)))
        self.ticks += 1
        reward = previous_deficit-self.deficit() + 2*(self.health-previous_health)
        return self.observe(), reward, self.finished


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
            "schema": "genesis-tabular-q-v1",
            "name": self.name,
            "seed": self.seed,
            "drives": vars(self.drives).copy(),
            "actions": list(ACTIONS),
            "decisions": self.decisions,
            "q": [[list(state), values.copy()] for state, values in sorted(self.q.items())],
            "visits": [[list(state), action, count]
                       for (state, action), count in sorted(self.visits.items())],
        }
