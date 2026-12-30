from collections import Counter, deque
from dataclasses import dataclass, field
from functools import lru_cache
from math import hypot
from random import Random

from .learning import ACTIONS, SIZE, DIRECTIONS, clip, local_cells
from .experiment import (
    ExperimentHabitat, ExperimentLearner, EXPERIMENT_ACTIONS, KINDS, ROCK, STICK,
    NUT, TREE, FRUIT, G, TREE_HEIGHT,
)

MEAT = 6
KINDS[MEAT] = "meat"
FAUNA_ACTIONS = EXPERIMENT_ACTIONS + ("touch_animal", "offer_food")
TOUCH_ANIMAL, OFFER_FOOD = range(len(EXPERIMENT_ACTIONS), len(FAUNA_ACTIONS))
SHELTER = frozenset(((0, 0), (1, 0), (0, 1), (1, 1)))
DOOR_IN, DOOR_OUT = (1, 1), (2, 1)
WATER_CELL = (SIZE//2, SIZE//2)


@lru_cache(maxsize=SIZE**4)
def clear_line(origin, destination, door_half_width_cells=.2, bounds=(-.5,1.5,-.5,1.5), door_y=1., north_door_x=None):
    left,right,bottom,top = bounds
    ax, ay = origin
    bx, by = destination
    dx, dy = bx-ax, by-ay
    if dx:
        t = (left-ax)/dx
        if 0 < t < 1 and bottom <= ay+t*dy <= top:
            return False
        t = (right-ax)/dx
        y = ay+t*dy
        if 0 < t < 1 and bottom <= y <= top and not door_y-door_half_width_cells <= y <= door_y+door_half_width_cells:
            return False
    if dy:
        t = (bottom-ay)/dy
        x = ax+t*dx
        if 0 < t < 1 and left <= x <= right and not (
                north_door_x is not None and abs(x-north_door_x) <= door_half_width_cells):
            return False
        t = (top-ay)/dy
        x = ax+t*dx
        if 0 < t < 1 and left <= x <= right:
            return False
    return True


@lru_cache(maxsize=4096)
def fauna_visible_cells(position, heading, size=SIZE, min_cell=0):
    visible, smell = local_cells(position, heading, size, min_cell)
    return tuple(entry for entry in visible if clear_line(position, entry[0])), smell


@dataclass
class Animal:
    species: str
    position: tuple[int, int]
    heading: int = 0
    hunger: float = .30
    thirst: float = .25
    fatigue: float = .12
    health: float = 1.
    behavior: str = "resting"
    cooldown: int = 0
    ticks: int = 0
    trust: list = field(default_factory=lambda: [.25, .25])
    memory_water: bool = False
    memory_shelter: bool = False
    counters: Counter = field(default_factory=Counter)
    damage: Counter = field(default_factory=Counter)

    @property
    def alive(self):
        return self.health > 0.

    def snapshot(self,shelter=SHELTER):
        return {
            "species": self.species, "position": list(self.position), "heading": self.heading,
            "alive": self.alive, "hunger": self.hunger, "thirst": self.thirst,
            "fatigue": self.fatigue, "health": self.health, "behavior": self.behavior,
            "lifetime_ticks": self.ticks, "trust": list(self.trust) if self.species == "cat" else None,
            "in_shelter": self.position in shelter, "shelter_known": self.memory_shelter, "counters": dict(self.counters),
            "cumulative_raw_damage": dict(self.damage),
        }


class FaunaHabitat(ExperimentHabitat):
    action_names = FAUNA_ACTIONS
    water_cell = WATER_CELL
    tree_count = 4
    shelter = SHELTER
    shelter_bounds = (-.5,1.5,-.5,1.5)
    door_in, door_out = DOOR_IN, DOOR_OUT
    extra_entrances = ()

    @classmethod
    def entrances(cls):
        return ((cls.door_in, cls.door_out), *cls.extra_entrances)

    def nearest_entrance(self, position):
        return min(self.entrances(), key=lambda pair: self.distance(position, pair[1]))

    def placement_range(self):
        return self.cell_range()

    def __init__(self, seed, trial_limit=None, drives=None, gravity=G):
        super().__init__(seed, trial_limit=trial_limit, drives=drives, gravity=gravity)
        rng = Random(seed ^ 0x4F6A)
        self.animal_rng = Random(seed ^ 0xC481)
        self.water = set(self.water_sites())
        self.shelter_known = [False, False]
        self.observed_entrances = [set(),set()]
        self.fauna_cues = [(4, 4, 4, 4, 4, 4, 0, 0)]*2
        self.fauna_contacts = [Counter(), Counter()]
        self.animal_rations_eaten = 0
        self.objects.clear()
        self._next_id = 1
        cells = [(x, y) for y in self.placement_range() for x in self.placement_range()
                 if (x, y) not in self.shelter and (x, y) != self.water_cell]
        self.food = {cell: 4 for cell in rng.sample(cells, 6)}
        for cell in rng.sample(cells, 5):
            for _ in range(2):
                self.add(NUT, cell, .055, .65, fracture_energy=rng.uniform(3.2, 4.8),
                         portions=1, sealed=True)
        for cell in rng.sample(cells, self.tree_count):
            trunk = self.add(TREE, cell, 35., .60, portable=False, climbable=True)
            self.add(FRUIT, cell, .35, .15, portions=2, height=TREE_HEIGHT,
                     parent=trunk.id, attachment_energy=1.2)
        for cell in rng.sample(cells, 2):
            self.add(MEAT, cell, .65, .15, portions=4)
        for cell in rng.sample(cells, 12):
            self.add(ROCK, cell, rng.uniform(.72, 1.05), .93)
        for cell in rng.sample(cells, 12):
            self.add(STICK, cell, rng.uniform(.17, .30), .45, fracture_energy=2.7)
        self.initial_food = self.food_remaining()
        approach = [(self.water_cell[0]+dx, self.water_cell[1]+dy) for dx, dy in DIRECTIONS]
        for body, position in zip(self.bodies, rng.sample(approach, 2)):
            body.position = position
            body.heading = self.bearing(position, self.water_cell)
        first = self.bodies[0].position
        lion_cell = max(cells, key=lambda cell: min(hypot(cell[0]-b.position[0], cell[1]-b.position[1])
                                                    for b in self.bodies))
        cat_cell = min(cells, key=lambda cell: (hypot(cell[0]-first[0], cell[1]-first[1]), cell))
        self.cat = Animal("cat", cat_cell)
        self.lion = Animal("lion", lion_cell, heading=self.bearing(lion_cell, first), hunger=.59)
        self.animals = (self.cat, self.lion)

    @staticmethod
    def depleted(obj):
        return obj.kind in (NUT, FRUIT, MEAT) and obj.portions == 0

    def neighbor(self, position, direction):
        destination = super().neighbor(position, direction)
        if (position in self.shelter) != (destination in self.shelter):
            if not any((position,destination) in (pair,pair[::-1]) for pair in self.entrances()):
                return position
        return destination

    door_half_width_cells = .2

    @classmethod
    def line_clear(cls, origin, destination):
        north = next((inside[0] for inside,outside in cls.extra_entrances
                      if outside[1] < inside[1]), None)
        return clear_line(origin, destination, cls.door_half_width_cells, cls.shelter_bounds, cls.door_in[1], north)

    def visible_cells(self, position, heading):
        return fauna_visible_cells(position, heading, self.size, self.min_cell)

    def contact(self, index):
        seen, distance, heard = super().contact(index)
        if not self.line_clear(self.bodies[index].position, self.bodies[1-index].position):
            seen, distance = 4, 3
        return seen, distance, heard

    @staticmethod
    def distance(a, b):
        return hypot(a[0]-b[0], a[1]-b[1])

    def water_sites(self):
        return (self.water_cell,)

    def water_reachable_from(self, position):
        return self.distance(position, self.water_cell) <= 1.

    def water_detected_from(self, position):
        return self.distance(position, self.water_cell) <= 5. and self.line_clear(position, self.water_cell)

    def animal_water_target(self, animal):
        return self.water_cell

    def can_drink(self, index):
        return self.elevation[index] == 0. and self.water_reachable_from(self.bodies[index].position)

    def animal_cue(self, index, animal, visible):
        body = self.bodies[index]
        if not animal.alive:
            return 4, 4
        distance = self.distance(body.position, animal.position)
        if animal.position not in visible:
            if animal.species != "lion" or animal.behavior not in ("hunting", "attacking") or distance > 3.:
                return 4, 4
        return self.bearing(body.position, animal.position), 0 if distance == 0 else 1 if distance <= 1 else 2 if distance <= 3 else 3

    def observe(self, index):
        base = super().observe(index)
        base = base[:4] + (int(self.can_drink(index)),) + base[5:]
        body = self.bodies[index]
        visible = {cell for cell, _ in self.visible_cells(body.position, body.heading)[0]}
        cat_dir, cat_dist = self.animal_cue(index, self.cat, visible)
        lion_dir, lion_dist = self.animal_cue(index, self.lion, visible)
        if body.position in self.shelter or any(cell in visible for cell in self.shelter):
            self.shelter_known[index] = True
        target = self.door_in if body.position == self.door_out else self.door_out
        if self.extra_entrances:
            seen = self.observed_entrances[index]
            for inside,outside in self.entrances():
                if body.position in (inside,outside) or inside in visible and outside in visible:
                    seen.add((inside,outside))
            if seen:
                inside,outside = min(seen,key=lambda pair:(self.distance(body.position,pair[1]),pair))
                target = inside if body.position == outside else outside
            else:
                target = None
        if body.position in self.shelter:
            home_dir, home_dist = 4, 0
        elif self.shelter_known[index] and target is not None:
            home_dir = self.bearing(body.position, target)
            distance = self.distance(body.position, target)
            home_dist = 1 if distance <= 1 else 2 if distance <= 3 else 3
        else:
            home_dir, home_dist = 4, 4
        cat_here = int(self.cat.alive and body.position == self.cat.position and self.elevation[index] == 0.)
        cues = (cat_dir, cat_dist, lion_dir, lion_dist, home_dir, home_dist,
                int(body.position in self.shelter), cat_here)
        self.fauna_cues[index] = cues
        return base + cues

    def animal_event(self, animal, kind, human=None):
        self.events.append(dict(tick=self.ticks, kind=kind, actor=None, target=human,
                                animal=animal.species))

    def apply_object_action(self, index, action):
        if action < len(EXPERIMENT_ACTIONS):
            return super().apply_object_action(index, action)
        self.fauna_contacts[index][self.action_names[action]+"_attempts"] += 1
        body = self.bodies[index]
        if self.elevation[index] != 0.:
            return
        nearby = [a for a in self.animals if a.alive and a.position == body.position]
        if not nearby:
            return
        animal = self.cat if self.cat in nearby else nearby[0]
        if action == TOUCH_ANIMAL and animal.species == "cat":
            if animal.behavior == "fleeing":
                return
            animal.trust[index] = clip(animal.trust[index]+.025)
            animal.counters["human_touch"] += 1
            self.fauna_contacts[index]["cat_touched"] += 1
            self._effect(index, action, "cat_touched")
            self.events[-1]["animal"] = "cat"
        elif action == OFFER_FOOD:
            held = self.held(index)
            if held is None or held.kind != MEAT or held.portions <= 0 or animal.hunger < .12:
                return
            self.feed_animal(animal, held)
            self.fauna_contacts[index][animal.species+"_fed"] += 1
            if animal.species == "cat":
                animal.trust[index] = clip(animal.trust[index]+.12)
            if held.portions == 0:
                held.holder = None
                self.hands[index] = None
            self._effect(index, action, animal.species+"_fed")
            self.events[-1]["animal"] = animal.species

    def feed_animal(self, animal, obj):
        obj.portions -= 1
        self.animal_rations_eaten += 1
        animal.counters["meat_eaten"] += 1
        animal.hunger = clip(animal.hunger-.45)
        animal.behavior = "eating"

    def animal_neighbors(self, animal, position):
        for direction in range(4):
            cell = self.neighbor(position, direction)
            if cell != position and not (animal.species == "lion" and cell in self.shelter):
                yield direction, cell

    def can_enter_animal_cell(self, animal, cell):
        return True

    def move_animal(self, animal, target):
        if target == animal.position:
            return
        if animal.species == "lion" and target in self.shelter:
            return
        queue = deque([(animal.position, None)])
        seen = {animal.position}
        while queue:
            pos, first = queue.popleft()
            if pos == target and first is not None:
                direction, cell = first
                if not self.can_enter_animal_cell(animal, cell):
                    return
                previous = animal.position
                animal.position, animal.heading = cell, direction
                animal.fatigue += .0015
                animal.counters["moves"] += 1
                if cell in self.shelter and previous not in self.shelter:
                    animal.counters["shelter_entries"] += 1
                    self.animal_event(animal, "entered_shelter")
                return
            for direction, cell in self.animal_neighbors(animal, pos):
                if cell not in seen:
                    seen.add(cell)
                    queue.append((cell, first or (direction, cell)))

    def find_meat(self, animal):
        available = [o for o in self.objects.values() if o.kind == MEAT and o.portions > 0
                     and o.holder is None and o.height == 0.
                     and not (animal.species == "lion" and o.cell in self.shelter)
                     and self.distance(animal.position, o.cell) <= 5.
                     and self.line_clear(animal.position, o.cell)]
        return min(available, key=lambda obj: (self.distance(animal.position, obj.cell), obj.id)) if available else None

    def lion_damage(self, prey, index):
        return .22 if index is not None else .48

    def lion_attack(self, prey, index, feedback):
        lion = self.lion
        if lion.cooldown or not prey.alive or prey.position in self.shelter or prey.position != lion.position:
            return
        if index is not None and self.elevation[index] > 1.5:
            return
        before = prey.health
        damage = self.lion_damage(prey, index)
        prey.health = clip(prey.health-damage)
        lion.cooldown = 10
        lion.behavior = "attacking"
        lion.counters["attacks"] += 1
        if index is not None:
            prey.cumulative_damage["lion"] += damage
            feedback[index] += 2*(prey.health-before)
            self.fauna_contacts[index]["lion_attacks"] += 1
            self.animal_event(lion, "human_attacked", index)
        else:
            prey.damage["lion"] += damage
            prey.counters["lion_attacks"] += 1
            self.animal_event(lion, prey.species+"_attacked")
        if not prey.alive:
            lion.counters["prey_killed"] += 1
            self.on_lion_kill(prey, index)
            if index is not None:
                self.fauna_contacts[index]["death_by_lion"] += 1
                prey.signaling, prey.offer = False, 0
                held = self.held(index)
                if held:
                    held.holder, held.height = None, 0.
                    held.cell = prey.position
                    self.hands[index] = None
                self.elevation[index] = 0.
                self.animal_event(lion, "human_died", index)
            else:
                prey.behavior = "dead"
                self.animal_event(lion, "cat_died" if prey.species=="cat" else prey.species+"_killed_by_lion")

    def on_lion_kill(self, prey, index):
        self.lion.hunger = clip(self.lion.hunger-.65)

    def human_or_cat_prey(self):
        lion = self.lion
        candidates = [(b, i) for i, b in enumerate(self.bodies)
                      if b.alive and self.elevation[i] <= 1.5 and b.position not in self.shelter]
        if self.cat.alive and self.cat.position not in self.shelter:
            candidates.append((self.cat, None))
        visible = [(p, i) for p, i in candidates if self.distance(lion.position, p.position) <= 4.
                   and self.line_clear(lion.position, p.position)]
        return min(visible, key=lambda pi: self.distance(lion.position, pi[0].position)) if visible else None

    def cat_perceives_threat(self, animal):
        return (self.lion.alive and animal.position not in self.shelter
                and self.distance(animal.position, self.lion.position) <= 3.
                and self.line_clear(animal.position, self.lion.position))

    def cat_stays_in_shelter(self, animal):
        return False

    def drink_animal(self, animal):
        return .46

    def animal_food_threshold(self, animal):
        return .26

    def should_wander(self, animal):
        return self.ticks%5 == 0

    def wander_animal(self, animal):
        options = list(self.animal_neighbors(animal, animal.position))
        if options:
            animal.behavior = "wandering"
            self.move_animal(animal, self.animal_rng.choice(options)[1])

    def tick_animal(self, animal, feedback):
        if not animal.alive:
            return
        animal.ticks += 1
        animal.cooldown = max(0, animal.cooldown-1)
        animal.hunger += .00075 if animal.species == "cat" else .0011
        animal.thirst += .0017
        animal.fatigue += .0014
        if self.water_detected_from(animal.position):
            animal.memory_water = True
        meat = self.find_meat(animal) if animal.hunger >= self.animal_food_threshold(animal) else None
        threat = animal.species == "cat" and self.cat_perceives_threat(animal)
        if animal.species == "cat" and (animal.position in self.shelter or
                any(self.distance(animal.position, outside) <= 5. and self.line_clear(animal.position, outside)
                    for _,outside in self.entrances())):
            animal.memory_shelter = True
        if animal.species == "cat" and self.cat_stays_in_shelter(animal):
            animal.behavior = "sheltering"
            animal.fatigue = clip(animal.fatigue-.009)
            animal.counters["shelter_wait_ticks"] += 1
        elif threat:
            animal.behavior = "fleeing"
            if animal.memory_shelter:
                self.move_animal(animal, self.nearest_entrance(animal.position)[0])
            else:
                options = list(self.animal_neighbors(animal, animal.position))
                if options:
                    cell = max(options, key=lambda option: self.distance(option[1], self.lion.position))[1]
                    self.move_animal(animal, cell)
        elif animal.thirst >= .55 and animal.memory_water:
            animal.behavior = "seeking_water"
            if self.water_reachable_from(animal.position):
                relief = self.drink_animal(animal)
                if relief:
                    animal.thirst = clip(animal.thirst-relief)
                    animal.counters["water_drunk"] += 1
                    animal.behavior = "drinking"
            else:
                self.move_animal(animal, self.animal_water_target(animal))
        elif animal.fatigue >= .68:
            animal.behavior = "resting"
            animal.fatigue = clip(animal.fatigue-.026)
        elif meat is not None:
            animal.behavior = "seeking_food"
            if animal.position == meat.cell:
                self.feed_animal(animal, meat)
                self.animal_event(animal, "ate_meat")
            else:
                self.move_animal(animal, meat.cell)
        elif animal.species == "lion" and animal.hunger >= .62 and (target := self.human_or_cat_prey()) is not None:
            prey, index = target
            animal.behavior = "hunting"
            if animal.cooldown == 0:
                self.move_animal(animal, prey.position)
                self.lion_attack(prey, index, feedback)
        elif animal.species == "cat" and any(b.alive and animal.trust[i] >= .35
                                            and self.distance(animal.position, b.position) <= 5.
                                            for i, b in enumerate(self.bodies)):
            i = max((i for i, b in enumerate(self.bodies) if b.alive and animal.trust[i] >= .35
                     and self.distance(animal.position, b.position) <= 5.), key=lambda i: animal.trust[i])
            animal.behavior = "following"
            if self.ticks%2 == 0:
                self.move_animal(animal, self.bodies[i].position)
        elif self.should_wander(animal):
            self.wander_animal(animal)
        else:
            animal.behavior = "resting"
            animal.fatigue = clip(animal.fatigue-.009)
        animal.hunger, animal.thirst, animal.fatigue = map(clip, (animal.hunger, animal.thirst, animal.fatigue))
        damage = {
            "hunger": .00065*max(0., animal.hunger-.85)/.15,
            "thirst": .0035*max(0., animal.thirst-.85)/.15,
            "fatigue": .0005*max(0., animal.fatigue-.95)/.05,
        }
        animal.damage.update(damage)
        recovery = .00045 if max(animal.hunger, animal.thirst, animal.fatigue) < .6 else 0.
        animal.health = clip(animal.health-sum(damage.values())+recovery)
        if not animal.alive:
            animal.behavior = "dead"
            self.animal_event(animal, "animal_died")

    def step(self, actions):
        before = [body.position in self.shelter for body in self.bodies]
        feedback = list(super().step(actions))
        for i, body in enumerate(self.bodies):
            if body.alive and body.position in self.shelter:
                self.fauna_contacts[i]["shelter_ticks"] += 1
                if not before[i]:
                    self.fauna_contacts[i]["shelter_entries"] += 1
                    self.event("entered_shelter", i)
                    self.events[-1]["tick"] = self.ticks
                if self.lion.alive and self.distance(body.position, self.lion.position) <= 2.:
                    self.fauna_contacts[i]["protected_near_lion_ticks"] += 1
        self.tick_animal(self.cat, feedback)
        self.tick_animal(self.lion, feedback)
        return tuple(feedback)

    def experiment_stats(self, index):
        result = super().experiment_stats(index)
        result["fauna_interactions"] = dict(self.fauna_contacts[index])
        result["shelter_known"] = self.shelter_known[index]
        result["in_shelter"] = self.bodies[index].position in self.shelter
        result["last_fauna_cues"] = list(self.fauna_cues[index])
        return result

    def contact_summary(self):
        result = super().contact_summary()
        result["animals"] = [animal.snapshot(self.shelter) for animal in self.animals]
        result["animal_rations_eaten"] = self.animal_rations_eaten
        result["water_cells"] = [list(cell) for cell in sorted(self.water)]
        result["shelter_cells"] = [list(cell) for cell in sorted(self.shelter)]
        result["shelter_entrance"] = [list(self.door_in), list(self.door_out)]
        meat = sum(o.portions for o in self.objects.values() if o.kind == MEAT)
        result["food_breakdown"]["other_object_portions"] -= meat
        result["food_breakdown"]["meat_portions"] = meat
        return result


class FaunaLearner(ExperimentLearner):
    action_names = FAUNA_ACTIONS

    def action_weights(self, state):
        weights = super().action_weights(state)
        target, _, _, held, _, reachable, elevated, _, _, _, _, local, _ = state[20:33]
        cat_dir, cat_dist, lion_dir, lion_dist, _, _, _, cat_here = state[33:]
        physical = {
            4: bool(state[3] or held or reachable),
            5: bool(state[4] and not elevated),
            9: state[7] != 4 or state[9] != 4,
            13: local > 1, 14: bool(reachable or held),
            15: bool(reachable and not held), 16: bool(held),
            17: bool(reachable), 18: bool(reachable), 19: bool(held),
            20: bool(reachable and not elevated), 21: bool(elevated),
            TOUCH_ANIMAL: bool(cat_here or lion_dist == 0),
            OFFER_FOOD: bool(held and (cat_here or lion_dist == 0)),
        }
        for action, possible in physical.items():
            weights[action] *= 2.2 if possible else .15
        for direction in range(4):
            weights[direction] *= .15 if elevated or state[19] & (1 << direction) else 1.5
        return weights

    @staticmethod
    def features(state, action):
        cat_dir, cat_dist, lion_dir, lion_dist, shelter_dir, shelter_dist, inside, cat_here = state[33:]
        if action < len(EXPERIMENT_ACTIONS):
            features = ExperimentLearner.features(state[:33], action)
            if action < 4:
                def relative(direction):
                    return (direction-action)%4 if direction < 4 else 4
                return features + (("move","cat",relative(cat_dir),cat_dist),
                                   ("move","lion",relative(lion_dir),lion_dist),
                                   ("move","shelter",relative(shelter_dir),shelter_dist),
                                   ("move","inside",inside,lion_dist))
            group = FAUNA_ACTIONS[action]
            return features + ((group,"animal_near",cat_dist,lion_dist), (group,"inside",inside))
        group = FAUNA_ACTIONS[action]
        return ((group,"bias"), (group,"cat_here",cat_here), (group,"lion_distance",lion_dist),
                (group,"held",state[23]), (group,"hunger",state[0]), (group,"inside",inside))

    def snapshot(self):
        result = super().snapshot()
        result["schema"] = "genesis-feature-q-v6-fauna"
        return result
