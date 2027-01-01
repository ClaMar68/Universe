from collections import Counter

from .adaptation_trial import AdaptationHabitat, AdaptationLearner
from .experiment import TREE, FRUIT, TREE_HEIGHT
from .fear_trial import distance
from .survival_trial import CELL_METRES


class LandscapeHabitat(AdaptationHabitat):
    size = 30
    min_cell = -10
    boulder_targets = ((5, 5), (11, 5))
    additional_tree_cells = ((-3, 4), (11, 7))

    def placement_range(self):
        return range(9)

    def boulder_placement_bounds(self, index):
        return (0, 9) if index == 0 else super().boulder_placement_bounds(index)

    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        for cell in self.additional_tree_cells:
            trunk = self.add(TREE, cell, 35., .60, portable=False, climbable=True)
            self.add(FRUIT, cell, .35, .15, portions=2, height=TREE_HEIGHT,
                     parent=trunk.id, attachment_energy=1.2)
        self.initial_food = self.food_remaining()
        self.landscape_counters = [Counter(), Counter()]
        self.initial_lion_distances = [distance(b.position, self.lion.position)*CELL_METRES for b in self.bodies]
        self.closest_lion_distances = self.initial_lion_distances.copy()
        self.walked_cells = [0, 0]

    def step(self, actions):
        before = [(b.position, b.alive) for b in self.bodies]
        result = super().step(actions)
        for i, body in enumerate(self.bodies):
            origin, was_alive = before[i]
            if not was_alive:
                continue
            path = (origin, *self.micro_paths[i], body.position)
            self.walked_cells[i] += sum(a != b for a,b in zip(path, path[1:]))
            if self.lion.alive:
                metres = distance(body.position, self.lion.position)*CELL_METRES
                self.closest_lion_distances[i] = min(self.closest_lion_distances[i], metres)
                if metres <= 4.*CELL_METRES:
                    self.landscape_counters[i]["lion_within_8m_ticks"] += 1
                    if self.line_clear(body.position, self.lion.position):
                        self.landscape_counters[i]["lion_within_8m_clear_line_ticks"] += 1
        return result

    def contact_summary(self):
        data = super().contact_summary()
        data["landscape_trial"] = {
            "grid_cells": [self.size, self.size], "cell_metres": CELL_METRES,
            "grid_origin_cell": [self.min_cell]*2, "original_core_bounds_cells": [[0,0],[8,8]],
            "dimensions_m": [self.size*CELL_METRES]*2,
            "area_m2": (self.size*CELL_METRES)**2,
            "trees": [list(o.cell) for o in self.objects.values() if o.kind == TREE],
            "water_source_cell": list(self.water_cell),
            "initial_food": self.initial_food,
            "individuals": [{"counters": dict(self.landscape_counters[i]),
                             "initial_lion_distance_m": self.initial_lion_distances[i],
                             "closest_sampled_lion_distance_m": self.closest_lion_distances[i],
                             "walked_distance_m": self.walked_cells[i]*CELL_METRES}
                            for i in range(2)]}
        return data


class LandscapeLearner(AdaptationLearner):
    def snapshot(self):
        return super().snapshot() | {"schema": "genesis-feature-q-v19-landscape"}
