from collections import Counter

from .fauna import SHELTER
from .planning import PlanningHabitat

SHELTER_FOOD_CELL = (0, 1)


class ShelterFoodHabitat(PlanningHabitat):
    shelter_food_cell = SHELTER_FOOD_CELL

    def shelter_food_access(self,cell):
        return cell == self.shelter_food_cell

    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.shelter_food_origin = next(iter(self.food))
        self.shelter_food_initial = self.food.pop(self.shelter_food_origin)
        self.food[self.shelter_food_cell] = self.shelter_food_initial
        self.shelter_food_depleted_tick = None
        self.shelter_trial_counters = [Counter(), Counter()]

    @property
    def shelter_food_remaining(self):
        return self.food.get(self.shelter_food_cell, 0)

    def step(self, actions):
        before_positions = [body.position for body in self.bodies]
        before_food = self.shelter_food_remaining
        before_eaten = [contact["food_eaten"] for contact in self.contacts]
        result = super().step(actions)
        remaining = self.shelter_food_remaining
        if before_food and remaining == 0:
            self.shelter_food_depleted_tick = self.ticks
        for i, body in enumerate(self.bodies):
            counter = self.shelter_trial_counters[i]
            if (self.shelter_food_access(before_positions[i])
                    and before_food > remaining
                    and self.contacts[i]["food_eaten"] > before_eaten[i]):
                counter["shelter_food_eaten"] += 1
            if not body.alive or body.position not in self.shelter:
                continue
            near_lion = self.lion.alive and self.distance(body.position, self.lion.position) <= 3.
            entered = before_positions[i] not in self.shelter
            if remaining:
                counter["ticks_inside_with_food"] += 1
                if entered:
                    counter["entries_with_food"] += 1
            elif self.shelter_food_depleted_tick is not None:
                counter["ticks_inside_after_depletion"] += 1
                if entered:
                    counter["entries_after_depletion"] += 1
                if near_lion:
                    counter["ticks_inside_after_depletion_near_lion"] += 1
                    if entered:
                        counter["entries_after_depletion_near_lion"] += 1
        return result

    def experiment_stats(self, index):
        result = super().experiment_stats(index)
        result["shelter_food_trial"] = dict(self.shelter_trial_counters[index])
        return result

    def contact_summary(self):
        result = super().contact_summary()
        result["shelter_food_trial"] = {
            "original_cell": list(self.shelter_food_origin),
            "shelter_cell": list(self.shelter_food_cell),
            "initial_portions": self.shelter_food_initial,
            "remaining_portions": self.shelter_food_remaining,
            "depleted_at_tick": self.shelter_food_depleted_tick,
            "individuals": [dict(counter) for counter in self.shelter_trial_counters],
        }
        return result
