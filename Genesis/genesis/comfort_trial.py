from collections import Counter
from dataclasses import dataclass, fields
from math import pi
from random import Random

from .experiment import PhysicalObject, BED, CHAIR, TABLE, STICK, ROCK, LOOSE_FOOD, DROP, TAKE, STRIKE
from .response_trial import ResponseHabitat, ResponseLearner
from .fauna import SHELTER, DOOR_IN, DOOR_OUT
from .rest_trial import REST

SECOND_BED_CELL = (0,1)
SECOND_CHAIR_CELL = (1,1)
TABLE_CELL = (1,0)
TABLE_HEIGHT = .74
TABLE_CAPACITY = 6


def pedestrian_offset(index, cell, bed_cells=(), chair_cells=()):
    sign = -1. if index == 0 else 1.
    if cell in bed_cells or cell in chair_cells:
        return (.50+.15*sign,.38*sign)
    return (.38*sign,.38*sign)


@dataclass
class MaterialObject(PhysicalObject):
    length_m: float = .5
    width_m: float = .04
    outline: str = "irregular"
    end_form: str = "rounded"
    wear: float = 0.
    original_fracture_energy: float = 0.

    @property
    def material_cue(self):
        length = "short" if self.length_m < .6 else "medium" if self.length_m < 1.2 else "long"
        condition = "worn" if self.wear >= .35 else "sound"
        return f"{length}:{self.outline}:{self.end_form}:{condition}"

    def snapshot(self):
        return super().snapshot() | {
            "length_m":self.length_m,"width_m":self.width_m,"outline":self.outline,
            "end_form":self.end_form,"wear":self.wear,
            "original_fracture_energy_j":self.original_fracture_energy,
        }


class ComfortHabitat(ResponseHabitat):
    shared_human_cells = True
    door_half_width_cells = .4
    revision = "26.1"
    second_bed_cell, second_chair_cell, table_cell = SECOND_BED_CELL, SECOND_CHAIR_CELL, TABLE_CELL
    table_render_offset = (0.,1.)
    chair_render_offsets = {}
    table_half_depth_m = .34

    def furniture_claim(self,index,action):
        return action == REST or self.required_action(index) == REST

    def table_can_accept(self):
        return len(self.table_items()) < TABLE_CAPACITY

    def __init__(self,seed,**kwargs):
        super().__init__(seed,**kwargs)
        self.material_rng = Random(seed ^ 0x260C)
        self.comfort_counters = [Counter(),Counter()]
        self.passage_counters = Counter()
        self.rest_reservations = None
        self.beds.append(self.add(BED,self.second_bed_cell,24.,.45,portable=False))
        self.chairs.append(self.add(CHAIR,self.second_chair_cell,7.,.65,portable=False))
        self.table = self.add(TABLE,self.table_cell,20.,.55,portable=False)
        self.table_access = frozenset((self.table_cell,self.chair_cell,self.second_chair_cell))
        for obj in tuple(self.objects.values()):
            if obj.kind in (STICK,ROCK) and obj.portable:
                self.objects[obj.id] = self.material_object(obj)
        occupied = {obj.cell for obj in self.objects.values()} | set(self.food) | set(self.pond_cells) | set(self.boulder_cells) | set(self.shelter)
        candidates = sorted(cell for cell in self.forest_cells
                            if cell not in occupied and -2<=cell[0]<=10 and -2<=cell[1]<=10)
        for cell in self.material_rng.sample(candidates,min(6,len(candidates))):
            obj = self.add(STICK,cell,.30,.45,fracture_energy=2.7)
            self.objects[obj.id] = self.material_object(obj,long=True)
        self.material_initial_mass = sum(o.mass for o in self.objects.values() if isinstance(o,MaterialObject))
        self.material_initial_count = sum(isinstance(o,MaterialObject) for o in self.objects.values())

    def material_object(self,obj,long=False):
        rng = self.material_rng
        values = {f.name:getattr(obj,f.name) for f in fields(PhysicalObject)}
        if obj.kind == STICK:
            length = rng.uniform(1.2,1.8) if long else rng.uniform(.30,1.15)
            width = rng.uniform(.025,.055)
            mass = 600.*pi*(width/2.)**2*length
            threshold = obj.fracture_energy*max(.35,width/.04)
            outline = rng.choice(("straight","curved","irregular"))
        else:
            width = (6.*obj.mass/(2600.*pi))**(1./3.)
            length = width*rng.uniform(1.,1.4)
            mass = obj.mass
            threshold = 12.*mass
            outline = rng.choice(("rounded","irregular"))
        values.update(mass=mass,fracture_energy=threshold)
        return MaterialObject(**values,length_m=length,width_m=width,outline=outline,
                              end_form=rng.choice(("rounded","irregular","angular")),
                              original_fracture_energy=threshold)

    def table_items(self):
        return tuple(o for o in self.objects.values() if o.supported_by == self.table.id
                     and o.holder is None and not self.depleted(o))

    def local_targets(self,index):
        targets = super().local_targets(index)
        if hasattr(self,"table") and self.bodies[index].position in self.table_access:
            return sorted({o.id:o for o in (*targets,self.table,*self.table_items())}.values(),key=lambda o:o.id)
        return targets

    def reachable(self,index,obj):
        if (hasattr(self,"table") and obj is not None and
                (obj is self.table or obj.supported_by == self.table.id)
                and self.bodies[index].position in self.table_access
                and self.elevation[index] == 0. and obj.holder is None and not self.depleted(obj)):
            return True
        return super().reachable(index,obj)

    def stock_at(self,cell):
        total = super().stock_at(cell)
        if hasattr(self,"table") and cell == self.table.cell:
            total += sum(o.portions for o in self.table_items())
        return total

    def _release(self,index,action,obj,cell,energy=0.):
        on_table = (hasattr(self,"table") and action == DROP and self.selected(index) is self.table
                    and self.reachable(index,self.table) and self.table_can_accept()
                    and getattr(obj,"length_m",0.) <= .95)
        obj.supported_by = None
        if not on_table:
            return super()._release(index,action,obj,cell,energy)
        portions = obj.portions
        super()._release(index,action,obj,self.table.cell,0.)
        if obj.kind == LOOSE_FOOD and portions:
            self.food[self.table.cell] -= portions
            obj = self.add(LOOSE_FOOD,self.table.cell,obj.mass,obj.hardness,portions=portions)
        obj.height = TABLE_HEIGHT
        obj.supported_by = self.table.id
        self.comfort_counters[index]["table_placements"] += 1
        self._effect(index,action,"placed_on_surface",obj)

    def apply_object_action(self,index,action):
        held = self.held(index)
        selected = self.refresh_focus(index)
        super().apply_object_action(index,action)
        after = self.held(index)
        if action == TAKE and after is not None and after is not held and after.supported_by is not None:
            after.supported_by = None
            self.comfort_counters[index]["table_retrievals"] += 1
            self._effect(index,action,"removed_from_surface",after)
        if action == STRIKE and isinstance(held,MaterialObject) and self.reachable(index,selected):
            self.wear_material(index,action,held,.10*held.mass*8.)

    def wear_material(self,index,action,obj,energy):
        if energy <= 0. or obj.wear >= 1.:
            return
        increment = min(.35,.10*energy/max(.1,obj.original_fracture_energy))
        old = obj.wear
        obj.wear = min(1.,old+increment)
        obj.fracture_energy = max(.15,obj.original_fracture_energy*(1.-.65*obj.wear))
        if old < .35 <= obj.wear:
            self.comfort_counters[index]["material_changes"] += 1
            self._effect(index,action,"material_worn",obj)

    def _impact(self,index,action,target,energy):
        if not isinstance(target,MaterialObject):
            return super()._impact(index,action,target,energy)
        broken = target.fractured
        self.wear_material(index,action,target,energy)
        super()._impact(index,action,target,energy)
        if not broken and target.fractured:
            target.end_form = self.material_rng.choice(("irregular","angular"))
            self.comfort_counters[index]["material_fractures"] += 1
            if target.kind == STICK and target.length_m >= .50:
                fraction = self.material_rng.uniform(.35,.55)
                mass = target.mass*fraction
                length = target.length_m*fraction
                target.mass -= mass
                target.length_m -= length
                fragment = MaterialObject(self._next_id,target.kind,target.cell,mass,target.hardness,
                                          fracture_energy=target.fracture_energy,fractured=True,
                                          length_m=length,width_m=target.width_m,outline=target.outline,
                                          end_form=target.end_form,wear=target.wear,
                                          original_fracture_energy=target.original_fracture_energy)
                self._next_id += 1
                self.objects[fragment.id] = fragment
                self.comfort_counters[index]["material_fragments"] += 1
                self._effect(index,action,"material_fragment_created",fragment)

    def surface(self,index):
        surface = super().surface(index)
        if surface == "ground":
            return surface
        body,peer = self.bodies[index],self.bodies[1-index]
        if self.rest_reservations is not None:
            claimant = self.rest_reservations.get(body.position)
            return "ground" if claimant is not None and claimant != index else surface
        if peer.alive and peer.position == body.position and peer.resting_on == surface:
            return "ground"
        return surface

    def step(self,actions):
        furniture = {o.cell:o for o in (*self.beds,*self.chairs)}
        places = [furniture.get(b.position) if self.elevation[i] == 0. else None
                  for i,b in enumerate(self.bodies)]
        previous = [c.copy() for c in self.rest_counters]
        origins = tuple(b.position for b in self.bodies)
        alive = tuple(b.alive for b in self.bodies)
        if len(actions) == 2:
            self.rest_reservations = {}
            for cell,obj in furniture.items():
                surface = "bed" if obj.kind == BED else "chair"
                candidates = [i for i,b in enumerate(self.bodies) if b.alive
                              and places[i] is obj and self.furniture_claim(i,actions[i])]
                if candidates:
                    self.rest_reservations[cell] = min(candidates,key=lambda i:(
                        self.bodies[i].resting_on != surface, (i-self.ticks)%2))
        try:
            result = super().step(actions)
        finally:
            self.rest_reservations = None
        destinations = tuple(b.position for b in self.bodies)
        doors = tuple(frozenset(pair) for pair in self.entrances())
        door_cells = set().union(*doors)
        if all(alive) and origins[0] != origins[1] and destinations == origins[::-1]:
            self.passage_counters["direct_swaps"] += 1
            if frozenset(origins) in doors:
                self.passage_counters["door_swaps"] += 1
        if all(b.alive for b in self.bodies) and destinations[0] == destinations[1]:
            self.passage_counters["shared_cell_ticks"] += 1
            if destinations[0] in door_cells:
                self.passage_counters["shared_door_cell_ticks"] += 1
        for i,obj in enumerate(places):
            if alive[i] and origins[i] != destinations[i]:
                if destinations[i] == origins[1-i]:
                    key = "entered_peer_cell" if alive[1-i] else "passed_corpse_cell"
                    self.passage_counters[key] += 1
                if frozenset((origins[i],destinations[i])) in doors:
                    self.passage_counters["door_crossings"] += 1
            if obj is None:
                continue
            surface = "bed" if obj.kind == BED else "chair"
            for activity in ("sleep","awake_rest"):
                key = f"{activity}_ticks_on_{surface}"
                amount = self.rest_counters[i][key]-previous[i][key]
                if amount:
                    self.comfort_counters[i][f"{surface}_{obj.id}_{activity}_ticks"] += amount
        return result

    def counter_leverage(self,held):
        base = super().counter_leverage(held)
        if isinstance(held,MaterialObject):
            return min(1.,base*min(1.35,.8+.30*held.length_m)*(1.-.40*held.wear))
        return base

    def contact_summary(self):
        result = super().contact_summary()
        result["passage_trial"] = {"revision": self.revision, "shared_human_cells": True,
                                   "door_opening_m": 2.*2.*self.door_half_width_cells,
                                   "counters": dict(self.passage_counters)}
        result["rest_trial"].update(bed_cells=[list(o.cell) for o in self.beds],
                                   chair_cells=[list(o.cell) for o in self.chairs])
        materials = [o for o in self.objects.values() if isinstance(o,MaterialObject)]
        total = sum(o.mass for o in materials)
        result["comfort_trial"] = {
            "beds":[o.id for o in self.beds],"chairs":[o.id for o in self.chairs],
            "table":self.table.id,"table_cell":list(self.table.cell),"table_height_m":TABLE_HEIGHT,
            "table_capacity":TABLE_CAPACITY,"table_items":[o.id for o in self.table_items()],
            "initial_material_count":self.material_initial_count,"material_count":len(materials),
            "material_initial_mass_kg":self.material_initial_mass,"material_current_mass_kg":total,
            "material_mass_conserved":abs(total-self.material_initial_mass)<1e-8,
            "individuals":[dict(c) for c in self.comfort_counters],
        }
        return result


class ComfortLearner(ResponseLearner):
    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v26-comfort"}
