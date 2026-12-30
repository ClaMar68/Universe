from collections import Counter
from random import Random
from math import floor, ceil

from .experiment import TREE, FRUIT
from .fauna import SHELTER, DOOR_OUT
from .landscape_trial import LandscapeHabitat, LandscapeLearner
from .fear_trial import distance
from .learning import DIRECTIONS
from .survival_trial import CELL_METRES
from .water_trial import Vessel


class ForestHabitat(LandscapeHabitat):
    clearing = frozenset((x, y) for x in range(9) for y in range(9))
    pond_cells = frozenset(((4, 4), (5, 4), (4, 5), (5, 5)))
    shore = frozenset(((3, 4), (3, 5), (6, 4), (6, 5), (4, 3), (5, 3), (4, 6), (5, 6)))
    pond_depth_m = .5
    pond_volume_ml = int(len(pond_cells)*CELL_METRES**2*pond_depth_m*1000000)
    boulder_targets = ((7, 5), (11, 5))
    hunting_hunger = .62
    target_tree_count = 72

    def boulder_exclusions(self):
        return self.pond_cells

    def __init__(self, seed, **kwargs):
        self.forest_rng = Random(seed ^ 0xF0857)
        self.tree_cells = frozenset()
        self.forest_visibility = {}
        super().__init__(seed, **kwargs)
        self.source_ml = self.source_initial_ml = self.pond_volume_ml
        self.forest_cells = frozenset((x,y) for x in self.cell_range() for y in self.cell_range()
                                      if (x,y) not in self.clearing)
        self.patrol_goals = {}
        self.zone_counters = {a.species: Counter() for a in self.animals}
        self.visited_zones = {a.species: set() for a in self.animals}
        clearing_dry = sorted(self.clearing-self.pond_cells-self.boulder_cells)
        dry_resources = [c for c in clearing_dry if c not in self.shelter and c not in {outside for _,outside in self.entrances()}]
        def nearest(origin, cells):
            return min(cells, key=lambda c: (distance(c,origin),c))
        for rock in self.boulders:
            if rock.cell in self.pond_cells:
                raise RuntimeError("Rock overlaps pond")
        taken = set(self.food)-self.pond_cells
        for cell in sorted(set(self.food)&self.pond_cells):
            target = nearest(cell, [c for c in dry_resources if c not in taken])
            taken.add(target)
            for stock in (self.food,self.natural_capacity,self.natural_food):
                stock[target] = stock.pop(cell)
        for obj in self.objects.values():
            if obj.kind not in (TREE,FRUIT) and (obj.cell in self.pond_cells or isinstance(obj,Vessel) and obj.cell in self.shelter):
                obj.cell = nearest(obj.cell, sorted(self.shore) if isinstance(obj,Vessel) else dry_resources)
        occupied = set(self.boulder_cells)
        fruit_trees = [o for o in self.objects.values() if o.kind == TREE]
        edge = sorted(c for c in self.forest_cells if -2<=c[0]<=10 and -2<=c[1]<=10 and c not in occupied)
        positions = []
        for obj in fruit_trees:
            candidates = [c for c in edge if c not in occupied and all(distance(c,p)>=2. for p in positions)]
            cell = nearest(obj.cell,candidates)
            positions.append(cell)
            occupied.add(cell)
            obj.cell = cell
            for child in self.objects.values():
                if child.parent == obj.id:
                    child.cell = cell
        blocks = []
        for x in range(self.min_cell,self.min_cell+self.size,3):
            for y in range(self.min_cell,self.min_cell+self.size,3):
                candidates = [(a,b) for a in range(x,x+3) for b in range(y,y+3)
                              if (a,b) in self.forest_cells and (a,b) not in occupied
                              and all(distance((a,b),c)>=1.5 for c in positions)]
                if candidates:
                    blocks.append(candidates)
        self.forest_rng.shuffle(blocks)
        for candidates in blocks[:self.target_tree_count-len(fruit_trees)]:
            cell = self.forest_rng.choice(candidates)
            self.add(TREE,cell,35.,.60,portable=False,climbable=True)
            positions.append(cell)
        self.tree_cells = frozenset(positions)
        self.forest_visibility.clear()
        self.survival_views.clear()
        self.survival_lines.clear()
        self.geometry_cache.clear()
        used = set()
        for body in self.bodies:
            if body.position in self.pond_cells or body.position in self.shelter or body.position in used:
                body.position = nearest(body.position, sorted(self.shore-used))
            used.add(body.position)
            body.heading = self.bearing(body.position,self.water_cell)
        if self.cat.position in self.pond_cells:
            self.cat.position = nearest(self.cat.position, sorted(self.shore))
        forest_start = sorted(c for c in self.forest_cells if c not in self.boulder_cells
                              and 2.<=min(distance(c,p) for p in self.clearing)<=4.)
        self.lion.position = self.forest_rng.choice(forest_start)
        self.lion.heading = self.bearing(self.lion.position,self.water_cell)
        self.lion.hunger = .25
        self.lion.memory_water = True
        self.initial_lion_distances = [distance(b.position,self.lion.position)*CELL_METRES for b in self.bodies]
        self.closest_lion_distances = self.initial_lion_distances.copy()
        self.initial_food = self.food_remaining()

    def water_sites(self):
        return self.shore

    def water_reachable_from(self, position):
        return position in self.shore

    def water_detected_from(self, position):
        return any(distance(position,c)<=5. and self.line_clear(position,c) for c in self.shore)

    def animal_water_target(self, animal):
        return min(self.shore,key=lambda c:(distance(animal.position,c),c))

    def neighbor(self, position, direction):
        dest = super().neighbor(position,direction)
        return position if dest in self.pond_cells else dest

    def line_clear(self,origin,destination):
        if not super().line_clear(origin,destination):
            return False
        key = origin,destination
        if key not in self.forest_visibility:
            ax,ay = origin
            dx,dy = destination[0]-ax,destination[1]-ay
            length2 = dx*dx+dy*dy
            blocked = False
            if length2:
                for x in range(floor(min(ax,destination[0])),ceil(max(ax,destination[0]))+1):
                    for y in range(floor(min(ay,destination[1])),ceil(max(ay,destination[1]))+1):
                        if (x,y) not in self.tree_cells or (x,y) in (origin,destination):
                            continue
                        t = ((x-ax)*dx+(y-ay)*dy)/length2
                        if 0.<t<1. and (x-ax-t*dx)**2+(y-ay-t*dy)**2<=.08**2:
                            blocked = True
                            break
                    if blocked:
                        break
            self.forest_visibility[key] = not blocked
        return self.forest_visibility[key]

    def animal_food_threshold(self, animal):
        return self.hunting_hunger if animal is self.lion else super().animal_food_threshold(animal)

    def should_wander(self, animal):
        returning = animal is self.lion and animal.position in self.clearing and animal.hunger < self.hunting_hunger
        return returning or super().should_wander(animal)

    def animal_neighbors(self, animal, position):
        for direction,cell in super().animal_neighbors(animal,position):
            if (animal is self.lion and animal.hunger < self.hunting_hunger
                    and animal.behavior != "seeking_water" and position in self.forest_cells and cell in self.clearing):
                continue
            yield direction,cell

    def wander_animal(self, animal):
        if animal is self.lion:
            if animal.hunger >= self.hunting_hunger:
                mode = "searching_prey"
                candidates = self.clearing-self.pond_cells-self.boulder_cells-self.shelter
            else:
                mode = "returning_to_forest" if animal.position in self.clearing else "forest_roaming"
                candidates = self.forest_cells-self.boulder_cells
        else:
            mode = "wandering"
            candidates = (self.clearing|self.forest_cells)-self.pond_cells-self.boulder_cells-self.shelter
        old_mode, target = self.patrol_goals.get(animal.species,(None,None))
        if mode != old_mode or target == animal.position or target not in candidates:
            if mode == "returning_to_forest":
                target = min(candidates,key=lambda c:(distance(animal.position,c),c))
            else:
                nearby = sorted(c for c in candidates if 3.<=distance(animal.position,c)<=9.)
                target = self.forest_rng.choice(nearby or sorted(candidates))
            self.patrol_goals[animal.species] = mode,target
        animal.behavior = mode
        self.move_animal(animal,target)

    def tick_animal(self, animal, feedback):
        if not animal.alive:
            return super().tick_animal(animal,feedback)
        origin = animal.position
        before_hunger = animal.hunger
        super().tick_animal(animal,feedback)
        c = self.zone_counters[animal.species]
        zone = "clearing" if animal.position in self.clearing else "forest"
        c[zone+"_ticks"] += 1
        self.visited_zones[animal.species].add(animal.position)
        if (origin in self.clearing)!=(animal.position in self.clearing):
            c[zone+"_entries"] += 1
            if animal is self.lion and zone == "clearing":
                reason = "thirst" if animal.behavior in ("seeking_water","drinking") else "hunger" if before_hunger+.0011>=self.hunting_hunger else "other"
                c["clearing_entries_"+reason] += 1
                self.events.append(dict(tick=self.ticks, kind="lion_entered_clearing",actor=None,target=None,reason=reason))
        if animal is self.lion and zone == "clearing" and animal.hunger < self.hunting_hunger:
            c["clearing_satiated_ticks"] += 1

    def contact_summary(self):
        data = super().contact_summary()
        data["forest_trial"] = {
            "clearing_cells": [list(c) for c in sorted(self.clearing)],
            "forest_area_m2": len(self.forest_cells)*CELL_METRES**2,
            "clearing_area_m2": len(self.clearing)*CELL_METRES**2,
            "tree_count": len(self.tree_cells),
            "fruit_tree_count": sum(o.kind==FRUIT for o in self.objects.values()),
            "pond_cells": [list(c) for c in sorted(self.pond_cells)],
            "shore_cells": [list(c) for c in sorted(self.shore)],
            "pond_depth_m": self.pond_depth_m,
            "lion_hunt_hunger": self.hunting_hunger,
            "animals": [{"species":a.species,"counters":dict(self.zone_counters[getattr(a,"identity",a.species)]),
                         "visited_cells":len(self.visited_zones[getattr(a,"identity",a.species)])} for a in self.animals],
        }
        return data


class ForestLearner(LandscapeLearner):
    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v20-forest"}
