from collections import Counter
from dataclasses import dataclass
from math import hypot, sqrt, isfinite
from random import Random

from .learning import ACTIONS, SharedHabitat, Learner, local_cells

EXPERIMENT_ACTIONS = ACTIONS + (
    "focus_next", "inspect", "take", "drop", "push", "strike", "throw", "climb", "descend",
)
FOCUS, INSPECT, TAKE, DROP, PUSH, STRIKE, THROW, CLIMB, DESCEND = range(len(ACTIONS), len(EXPERIMENT_ACTIONS))
ROCK, STICK, NUT, TREE, FRUIT = range(1, 6)
BED, CHAIR, LOOSE_FOOD, TABLE = 7, 8, 9, 11
KINDS = {0: "none", ROCK: "stone", STICK: "branch", NUT: "nut", TREE: "tree", FRUIT: "fruit",
         BED: "bed", CHAIR: "chair", LOOSE_FOOD: "loose_food", TABLE: "table"}
G = 9.80665
REACH = 1.5
TREE_HEIGHT = 2.4


@dataclass
class PhysicalObject:
    id: int
    kind: int
    cell: tuple
    mass: float
    hardness: float
    fracture_energy: float = 0.
    portions: int = 0
    sealed: bool = False
    portable: bool = True
    climbable: bool = False
    height: float = 0.
    parent: int | None = None
    attachment_energy: float = 0.
    holder: int | None = None
    fractured: bool = False
    supported_by: int | None = None

    @property
    def signature(self):
        return (self.kind, int(self.fractured), int(self.height > 0))

    def snapshot(self):
        return {
            "id": self.id, "kind": KINDS[self.kind], "cell": list(self.cell),
            "mass_kg": self.mass, "hardness_index": self.hardness,
            "fracture_energy_j": self.fracture_energy, "portions": self.portions,
            "sealed": self.sealed, "portable": self.portable, "climbable": self.climbable,
            "height_m": self.height, "parent": self.parent, "holder": self.holder,
            "fractured": self.fractured,
        } | ({"supported_by":self.supported_by} if self.supported_by is not None else {})


class ExperimentHabitat(SharedHabitat):
    action_names = EXPERIMENT_ACTIONS

    def __init__(self, seed, trial_limit=None, drives=None, gravity=G):
        if not isfinite(gravity) or gravity <= 0.:
            raise ValueError("Surface gravity must be positive and finite")
        self.gravity = gravity
        super().__init__(seed, trial_limit=trial_limit, drives=drives)
        rng = Random(seed ^ 0x17AB)
        food_cells = list(self.food)
        self.food = {cell: 7 for cell in food_cells[:12]}
        cells = [(x, y) for y in self.cell_range() for x in self.cell_range()]
        self.objects = {}
        self.hands = [None, None]
        self.focus = [None, None]
        self.elevation = [0., 0.]
        self.known = [{}, {}]
        self.inspected = [{}, {}]
        self.last_effects = [[], []]
        self.last_demonstrations = [[], []]
        self.object_cues = [(0, 4), (0, 4)]
        self.experiments = [Counter(), Counter()]
        self.witnessed = [Counter(), Counter()]
        self.first_effects = [set(), set()]
        self.action_contexts = [None, None]
        self._active_observers = [False, False]
        self._next_id = 1
        for cell in food_cells[12:]:
            for _ in range(4):
                self.add(NUT, cell, .055, .65, fracture_energy=rng.uniform(3.2, 4.8),
                         portions=1, sealed=True)
        for cell in rng.sample(cells, 6):
            trunk = self.add(TREE, cell, 35., .60, portable=False, climbable=True)
            self.add(FRUIT, cell, .45, .15, portions=3, height=TREE_HEIGHT,
                     parent=trunk.id, attachment_energy=1.2)
        for cell in rng.sample(cells, 15):
            self.add(ROCK, cell, rng.uniform(.72, 1.05), .93)
        for cell in rng.sample(cells, 15):
            self.add(STICK, cell, rng.uniform(.17, .30), .45, fracture_energy=2.7)
        self.initial_food = self.food_remaining()

    def add(self, kind, cell, mass, hardness, **properties):
        obj = PhysicalObject(self._next_id, kind, tuple(cell), mass, hardness, **properties)
        self.objects[obj.id] = obj
        self._next_id += 1
        return obj

    def held(self, index):
        return self.objects.get(self.hands[index])

    def selected(self, index):
        return self.objects.get(self.focus[index])

    def local_targets(self, index):
        position = self.bodies[index].position
        return sorted(
            (obj for obj in self.objects.values()
             if obj.holder is None and obj.cell == position and not self.depleted(obj)),
            key=lambda obj: obj.id,
        )

    @staticmethod
    def depleted(obj):
        return obj.kind in (NUT, FRUIT) and obj.portions == 0

    def refresh_focus(self, index):
        targets = self.local_targets(index)
        ids = [obj.id for obj in targets]
        if self.focus[index] not in ids:
            self.focus[index] = ids[0] if ids else None
        return self.selected(index)

    def reachable(self, index, obj):
        return (obj is not None and obj.holder is None
                and obj.cell == self.bodies[index].position
                and abs(obj.height-self.elevation[index]) <= REACH
                and not self.depleted(obj))

    def can_move(self, index):
        return self.elevation[index] == 0.

    def can_drink(self, index):
        return self.elevation[index] == 0. and super().can_drink(index)

    def food_remaining(self):
        return sum(self.food.values()) + sum(obj.portions for obj in self.objects.values())

    def object_context(self, index):
        obj = self.refresh_focus(index)
        held = self.held(index)
        return (
            obj.kind if obj else 0,
            int(obj.fractured) if obj else 0,
            int(obj.height > 0) if obj else 0,
            held.kind if held else 0,
            int(held.fractured) if held else 0,
        )

    def sense_objects(self, index):
        body = self.bodies[index]
        visible, _ = self.visible_cells(body.position, body.heading)
        cells = {cell for cell, _ in visible}
        known = self.known[index]
        seen = []
        seen_ids = set()
        for obj in self.objects.values():
            if self.depleted(obj):
                continue
            if obj.holder is not None:
                cell = self.bodies[obj.holder].position
            else:
                cell = obj.cell
            if cell in cells or obj.holder == index:
                seen_ids.add(obj.id)
                known[obj.id] = (cell, obj.signature, self.ticks)
                if obj.holder is None and cell != body.position:
                    seen.append((hypot(cell[0]-body.position[0], cell[1]-body.position[1]), obj.id, cell, obj.kind))
        for oid, (cell, _, _) in list(known.items()):
            if cell in cells and oid not in seen_ids:
                del known[oid]
        if seen:
            _, _, cell, kind = min(seen)
            self.object_cues[index] = (kind, self.bearing(body.position, cell))
        else:
            remembered = [(hypot(cell[0]-body.position[0], cell[1]-body.position[1]), oid, cell, sig[0])
                          for oid, (cell, sig, _) in known.items() if cell not in cells]
            if remembered:
                _, _, cell, kind = min(remembered)
                self.object_cues[index] = (kind, self.bearing(body.position, cell))
            else:
                self.object_cues[index] = (0, 4)
        return self.object_cues[index]

    def observe(self, index):
        base = super().observe(index)
        kind, direction = self.sense_objects(index)
        obj = self.refresh_focus(index)
        context = self.object_context(index)
        tactile = self.inspected[index].get(obj.id, (0, 0)) if obj else (0, 0)
        held = self.held(index)
        held_mass = self.mass_band(held) if held else 0
        return base + context + (int(self.reachable(index, obj)), int(self.elevation[index] > 0),
                                 kind, direction, *tactile, min(3, len(self.local_targets(index))), held_mass)

    @staticmethod
    def mass_band(obj):
        return 1 if obj.mass < .2 else 2 if obj.mass < .6 else 3 if obj.mass < 2 else 4

    def _effect(self, index, action, effect, obj=None):
        context = self.action_contexts[index] or self.object_context(index)
        self.last_effects[index].append((action, *context, effect))
        self.experiments[index][effect] += 1
        self.first_effects[index].add((action, *context, effect))
        self.event(effect, index)
        effect_data = self.events[-1]
        effect_data["action"] = self.action_names[action]
        if obj:
            effect_data["object_id"] = obj.id
            effect_data["object_kind"] = KINDS[obj.kind]
        if self._active_observers[1-index] and effect != "inspected":
            self.last_demonstrations[1-index].append((action, *context, effect))
            self.witnessed[1-index][effect] += 1

    def consume_food(self, index):
        body = self.bodies[index]
        if body.hunger < .05:
            return False
        held = self.held(index)
        target = self.refresh_focus(index)
        if held is None and self.elevation[index] == 0. and super().consume_food(index):
            return True
        obj = held if held else target
        if not obj or (obj is not held and not self.reachable(index, obj)):
            return False
        if obj.sealed or obj.portions <= 0:
            self.experiments[index]["unsuccessful_object_eat"] += 1
            return False
        obj.portions -= 1
        self._effect(index, 4, "object_food_eaten", obj)
        if obj.kind == NUT:
            self.experiments[index]["nut_eaten"] += 1
        if obj.kind == FRUIT:
            self.experiments[index]["fruit_eaten"] += 1
        if obj.portions == 0 and held:
            obj.holder = None
            self.hands[index] = None
        return True

    def _detach(self, index, action, obj):
        obj.parent = None
        obj.height = 0.
        self._effect(index, action, "object_detached", obj)

    def _impact(self, index, action, target, energy):
        if target.fracture_energy > 0 and not target.fractured and energy >= target.fracture_energy:
            target.fractured = True
            target.sealed = False
            self._effect(index, action, "object_fractured", target)
            if target.kind == NUT:
                self.experiments[index]["nuts_opened"] += 1
                held = self.held(index)
                if action == STRIKE and held is not None:
                    self.experiments[index]["nuts_opened_with_held_object"] += 1
                elif action == THROW:
                    self.experiments[index]["nuts_opened_by_throw"] += 1
        for child in self.objects.values():
            if child.parent == target.id and energy*.25 >= child.attachment_energy and child.portions:
                self._detach(index, action, child)

    def _release(self, index, action, obj, cell, energy=0.):
        obj.holder = None
        self.hands[index] = None
        obj.cell = cell
        obj.height = 0.
        self._effect(index, action, "released", obj)
        if energy > 0:
            self._impact(index, action, obj, energy)

    def apply_object_action(self, index, action):
        body = self.bodies[index]
        obj = self.refresh_focus(index)
        held = self.held(index)
        local = self.local_targets(index)
        self.experiments[index][self.action_names[action]+"_attempts"] += 1
        if action == FOCUS and local:
            ids = [thing.id for thing in local]
            self.focus[index] = ids[(ids.index(self.focus[index])+1)%len(ids)]
        elif action == INSPECT:
            inspected = obj if self.reachable(index, obj) else held
            if inspected is not None and inspected.id not in self.inspected[index]:
                self.inspected[index][inspected.id] = (
                    self.mass_band(inspected),
                    1 if inspected.hardness < .3 else 2 if inspected.hardness < .7 else 3,
                )
                self._effect(index, action, "inspected", inspected)
        elif action == TAKE and held is None and self.reachable(index, obj) and obj.portable:
            if obj.parent is not None:
                self._detach(index, action, obj)
            obj.holder = index
            self.hands[index] = obj.id
            obj.height = self.elevation[index]+1.
            self.focus[index] = None
            self._effect(index, action, "picked_up", obj)
        elif action == DROP and held is not None:
            self._release(index, action, held, body.position, held.mass*self.gravity*(self.elevation[index]+1.))
        elif action == PUSH and self.reachable(index, obj) and obj.portable and obj.parent is None and obj.height == 0. and self.elevation[index] == 0.:
            destination = self.neighbor(body.position, body.heading)
            if obj.cell != destination:
                obj.cell = destination
                self._effect(index, action, "pushed", obj)
        elif action == STRIKE and self.reachable(index, obj):
            body.fatigue += .003
            energy = .5*held.mass*4.**2 if held else 1.5
            if held and held.fractured:
                energy *= .65
            self._impact(index, action, obj, energy)
        elif action == THROW and held is not None:
            body.fatigue += .003
            destination = self.neighbor(body.position, body.heading)
            energy = .5*held.mass*6.**2 + held.mass*self.gravity*self.elevation[index]
            targets = sorted((o for o in self.objects.values() if o.holder is None
                              and o.cell == destination and o.height == 0. and not self.depleted(o)),
                             key=lambda o: o.id)
            self._release(index, action, held, destination, energy*.25)
            if targets:
                self._impact(index, action, targets[0], energy)
        elif action == CLIMB and self.elevation[index] == 0. and self.reachable(index, obj) and obj.climbable and held is None:
            self.elevation[index] = TREE_HEIGHT
            body.fatigue += .025
            self._effect(index, action, "climbed", obj)
        elif action == DESCEND and self.elevation[index] > 0.:
            self.elevation[index] = 0.
            body.fatigue += .006
            self._effect(index, action, "descended", obj)

    def step(self, actions):
        self.last_effects = [[], []]
        self.last_demonstrations = [[], []]
        self.action_contexts = [self.object_context(i) if body.alive else None
                                for i, body in enumerate(self.bodies)]
        self._active_observers = [self.contact(i)[0] != 4 and self.contact(i)[1] <= 1 for i in range(2)]
        old_positions = [body.position for body in self.bodies]
        old_hands = self.hands.copy()
        result = super().step(actions)
        for i, body in enumerate(self.bodies):
            held = self.held(i)
            if held is not None:
                self.experiments[i]["held_ticks"] += 1
                if old_hands[i] == held.id and old_positions[i] != body.position:
                    self.experiments[i]["carried_steps"] += 1
                held.cell = body.position
                held.height = self.elevation[i]+1.
                if not body.alive:
                    held.holder = None
                    held.height = 0.
                    self.hands[i] = None
            if not body.alive:
                self.elevation[i] = 0.
            else:
                self.refresh_focus(i)
        return result

    def experiment_stats(self, index):
        return {
            "actions_and_effects": dict(self.experiments[index]),
            "distinct_action_effects": len(self.first_effects[index]),
            "witnessed_effects": dict(self.witnessed[index]),
            "target": self.focus[index],
            "held": self.hands[index],
            "elevation_m": self.elevation[index],
            "known_objects": [{"id": oid, "cell": list(cell), "visual_signature": list(sig),
                               "last_seen_tick": tick}
                              for oid, (cell, sig, tick) in sorted(self.known[index].items())],
            "inspected_objects": [{"id": oid, "mass_band": props[0], "hardness_band": props[1]}
                                  for oid, props in sorted(self.inspected[index].items())],
        }

    def contact_summary(self):
        result = super().contact_summary()
        result["surface_gravity_m_s2"] = self.gravity
        result["food_breakdown"] = {
            "loose_portions": sum(self.food.values()),
            "sealed_portions": sum(o.portions for o in self.objects.values() if o.sealed),
            "attached_portions": sum(o.portions for o in self.objects.values() if o.parent is not None),
            "other_object_portions": sum(o.portions for o in self.objects.values() if not o.sealed and o.parent is None),
        }
        result["experiments"] = [self.experiment_stats(i) for i in range(2)]
        result["objects"] = [obj.snapshot() for obj in self.objects.values()]
        return result


class ExperimentLearner(Learner):
    action_names = EXPERIMENT_ACTIONS

    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.experiences = Counter()
        self.demonstrations = Counter()
        self.demonstration_contexts = Counter()
        self.reproduced_demonstrations = Counter()

    @property
    def epsilon(self):
        return max(.10, (.10+.70*self.drives.curiosity)/(1+self.decisions/1600))

    def action_weights(self, state):
        weights = super().action_weights(state)
        context = state[20:25]
        if self.drives.curiosity:
            for action in range(4, len(self.action_names)):
                count = self.demonstration_contexts[(action, *context)]
                weights[action] += min(2., self.drives.curiosity*.5*sqrt(count))
        return weights

    @staticmethod
    def features(state, action):
        base = state[:20]
        target, broken, raised, held, held_broken, reach, elevated, nearby, bearing, mass, hardness, local, held_mass = state[20:]
        if action < len(ACTIONS):
            features = Learner.features(base, action)
            if action < 4:
                relative = (bearing-action)%4 if bearing < 4 else 4
                return features + (("move", "object_bearing", nearby, relative), ("move", "elevated", elevated))
            if action == 4:
                return features + (("eat", "target", target, broken, reach, base[0]),
                                   ("eat", "held", held, held_broken, base[0]),
                                   ("eat", "elevation", elevated))
            return features
        group = EXPERIMENT_ACTIONS[action]
        return ((group, "bias"), (group, "hunger", base[0]), (group, "fatigue", base[2]),
                (group, "target", target, broken, raised), (group, "held", held, held_broken),
                (group, "relation", target, held, broken, reach),
                (group, "relation_general", target, held), (group, "reachable", reach),
                (group, "elevation", elevated), (group, "surface", mass, hardness),
                (group, "objects_here", local), (group, "impact_material", target, hardness, held_mass))

    def learn_experiment(self, state, action, survival_reward, next_state, terminal, reproduction_reward, effects):
        bonus = 0.
        for effect in effects:
            self.experiences[effect] += 1
            if self.demonstrations[effect]:
                self.reproduced_demonstrations[effect] += 1
            bonus += .018/self.experiences[effect]
        self.learn(state, action, survival_reward, next_state, terminal, reproduction_reward,
                   sensory_bonus=min(.045, bonus))

    def see_demonstration(self, effect):
        self.demonstrations[tuple(effect)] += 1
        self.demonstration_contexts[tuple(effect[:6])] += 1

    def snapshot(self):
        data = super().snapshot()
        data["schema"] = "genesis-feature-q-v5-object-experiment"
        data["experienced_effects"] = [[list(key), value] for key, value in sorted(self.experiences.items())]
        data["observed_demonstrations"] = [[list(key), value] for key, value in sorted(self.demonstrations.items())]
        data["reproduced_observed_effects"] = [[list(key), value] for key, value in sorted(self.reproduced_demonstrations.items())]
        return data
