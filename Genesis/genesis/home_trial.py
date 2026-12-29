from math import hypot

from .comfort_trial import ComfortHabitat, ComfortLearner, TABLE_HEIGHT, TABLE_CAPACITY
from .experiment import LOOSE_FOOD, NUT, FRUIT
from .forest_trial import ForestHabitat


class HomeHabitat(ComfortHabitat):
    revision = "27"
    regrow_table_supply = True
    shelter = frozenset((x,y) for x in range(1,4) for y in range(2,5))
    shelter_bounds = (.5,3.5,1.5,4.5)
    door_in, door_out = (3,2),(4,2)
    shore = ForestHabitat.shore-shelter
    bed_cell, second_bed_cell = (1,2),(1,4)
    chair_cell, second_chair_cell = (2,2),(2,4)
    table_cell = shelter_food_cell = (2,3)
    table_render_offset = (0.,0.)
    table_half_depth_m = .60
    chair_render_offsets = {chair_cell:(0.,.78),second_chair_cell:(0.,-.78)}

    def __init__(self,seed,**kwargs):
        super().__init__(seed,**kwargs)
        portions = self.food.pop(self.shelter_food_cell)
        self.natural_capacity.pop(self.shelter_food_cell)
        self.natural_food.pop(self.shelter_food_cell)
        self.table_supply = self.add(LOOSE_FOOD,self.table.cell,.25,.1,portions=portions,
                                     portable=False,height=TABLE_HEIGHT,supported_by=self.table.id)
        self.table_supply_capacity = portions
        self.table_supply_regrown = 0
        self.initial_food = self.food_remaining()

    @property
    def shelter_food_remaining(self):
        supply = getattr(self,"table_supply",None)
        return supply.portions if supply is not None else super().shelter_food_remaining

    def shelter_food_access(self,cell):
        return cell in self.table_access

    def visible_table_food(self):
        return (hasattr(self,"table_supply") and any(o.portions and not o.sealed for o in self.table_items()))

    def food_visible_at(self,cell):
        return super().food_visible_at(cell) or (hasattr(self,"table_access")
                and cell in self.table_access and self.visible_table_food())

    def food_here(self,index):
        return super().food_here(index) or (hasattr(self,"table_access")
                and self.bodies[index].position in self.table_access
                and self.elevation[index] == 0. and self.visible_table_food())

    def table_can_accept(self):
        used = len(self.table_items())+int(self.table_supply.portions == 0)
        return used < TABLE_CAPACITY

    def furniture_claim(self,index,action):
        return super().furniture_claim(index,action) or (
            action == 4 and self.held(index) is None and self.visible_table_food()
            and self.bodies[index].position in (self.chair.cell,self.chairs[1].cell))

    def action_surface(self,index,action):
        if action == 4 and self.furniture_claim(index,action) and self.surface(index) == "chair":
            return "chair"
        return super().action_surface(index,action)

    def consume_food(self,index):
        b = self.bodies[index]
        if (b.hunger >= .05 and self.held(index) is None and self.elevation[index] == 0.
                and b.position in self.table_access and self.visible_table_food()):
            options = [o for o in self.table_items() if o.portions and not o.sealed]
            selected = self.selected(index)
            obj = next((o for o in options if o is selected),
                       next((o for o in options if o is self.table_supply),options[0]))
            obj.portions -= 1
            self.comfort_counters[index]["table_food_eaten"] += 1
            if b.resting_on == "chair":
                self.comfort_counters[index]["seated_table_food_eaten"] += 1
            if obj is self.table_supply:
                self.comfort_counters[index]["table_supply_eaten"] += 1
            self._effect(index,4,"table_food_eaten",obj)
            if obj.kind == NUT:
                self.experiments[index]["nut_eaten"] += 1
            if obj.kind == FRUIT:
                self.experiments[index]["fruit_eaten"] += 1
            return True
        return super().consume_food(index)

    def step(self,actions):
        result = super().step(actions)
        for i,counter in enumerate(self.shelter_trial_counters):
            count = self.comfort_counters[i]["table_supply_eaten"]
            if count:
                counter["shelter_food_eaten"] = count
            else:
                counter.pop("shelter_food_eaten",None)
        return result

    def regrow_food(self):
        before = self.regrowth_cycles
        super().regrow_food()
        if self.regrow_table_supply and self.regrowth_cycles > before:
            added = self.table_supply_capacity-self.table_supply.portions
            self.table_supply.portions += added
            self.table_supply_regrown += added
            self.regrown_food += added
            self.regrowth_log[-1]["portions"] += added
            self.regrowth_log[-1]["table_portions"] = added
            self.events[-1]["portions"] += added

    def food_regrowth_stats(self):
        report = super().food_regrowth_stats()
        report["table_source"] = {"cell":list(self.table.cell),"object_id":self.table_supply.id,
                                  "capacity":self.table_supply_capacity,
                                  "remaining_portions":self.table_supply.portions,
                                  "regrown_portions":self.table_supply_regrown}
        return report

    def contact_summary(self):
        report = super().contact_summary()
        centre = (2.,3.)
        pond = tuple(sum(c[d] for c in self.pond_cells)/len(self.pond_cells) for d in range(2))
        old_distance = 2.*hypot(pond[0]-.5,pond[1]-.5)
        new_distance = 2.*hypot(pond[0]-centre[0],pond[1]-centre[1])
        report["home_trial"] = {
            "shelter_size_m":[6.,6.],"shelter_area_m2":36.,
            "shelter_centre_cell":list(centre),"pond_centre_cell":list(pond),
            "old_centre_distance_m":old_distance,"new_centre_distance_m":new_distance,
            "distance_reduction_fraction":1.-new_distance/old_distance,
            "door_in":list(self.door_in),"door_out":list(self.door_out),
            "table_access_cells":[list(c) for c in sorted(self.table_access)],
            "table_food_portions":sum(o.portions for o in self.table_items()),
            "table_source_id":self.table_supply.id,
            "table_source_portions":self.table_supply.portions,
            "individuals":[dict(c) for c in self.comfort_counters],
        }
        report["shelter_food_trial"]["surface"] = "table"
        return report


class HomeLearner(ComfortLearner):
    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v27-home"}
