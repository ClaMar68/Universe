from collections import Counter

from .experiment import BED, CHAIR
from .learning import need_band
from .shelter_trial import ShelterFoodHabitat

REST = 6
TIRED_ENERGY = .30
EXHAUSTED_ENERGY = .05
WAKE_ENERGY = .80
BED_CELL = (0, 0)
CHAIR_CELL = (1, 0)
AWAKE_RECOVERY = {"ground": .010, "bed": .015, "chair": .014}
SLEEP_RECOVERY = {"ground": .014, "bed": .018, "chair": .016}


class RestHabitat(ShelterFoodHabitat):
    bed_cell, chair_cell = BED_CELL, CHAIR_CELL

    def action_surface(self,index,action):
        return self.surface(index) if action == REST else None
    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.bed = self.add(BED, self.bed_cell, 24., .45, portable=False)
        self.chair = self.add(CHAIR, self.chair_cell, 7., .65, portable=False)
        self.beds = [self.bed]
        self.chairs = [self.chair]
        self.rest_counters = [Counter(), Counter()]
        self.wake_guard = [False, False]

    def surface(self, index):
        body = self.bodies[index]
        if self.elevation[index] == 0.:
            if any(body.position == obj.cell for obj in self.beds):
                return "bed"
            if any(body.position == obj.cell for obj in self.chairs):
                return "chair"
        return "ground"

    def required_action(self, index):
        body = self.bodies[index]
        return REST if body.alive and (body.sleeping or
                    (body.energy <= EXHAUSTED_ENERGY + 1e-12 and not self.wake_guard[index])) else None

    def contact(self, index):
        if self.bodies[index].sleeping:
            return 4, 3, 4
        return super().contact(index)

    def metabolic_rates(self, index):
        return (.0009, .0017, .004) if self.bodies[index].sleeping else super().metabolic_rates(index)

    def rest_recovery(self, index):
        surface = self.surface(index)
        rates = SLEEP_RECOVERY if self.bodies[index].sleeping else AWAKE_RECOVERY
        return rates[surface]

    def resolve_offers(self, actions, previous, old_contacts):
        if any(body.sleeping for body in self.bodies):
            return 0., 0.
        return super().resolve_offers(actions, previous, old_contacts)

    def step(self, actions):
        if self.finished or len(actions) != 2 or any(
                (body.alive and (type(action) is not int or not 0 <= action < len(self.action_names)))
                or (not body.alive and action is not None)
                for body, action in zip(self.bodies, actions)):
            return super().step(actions)
        actions = list(actions)
        previous_attacks = [contact["lion_attacks"] for contact in self.fauna_contacts]
        for i, body in enumerate(self.bodies):
            if not body.alive:
                continue
            counter = self.rest_counters[i]
            forced = self.required_action(i) is not None
            self.wake_guard[i] = False
            if forced:
                actions[i] = REST
            if not body.sleeping and actions[i] == REST and body.energy <= TIRED_ENERGY + 1e-12:
                body.sleeping = True
                counter["sleep_starts"] += 1
                counter["exhaustion_sleep_starts" if forced else "voluntary_sleep_starts"] += 1
                counter["sleep_started_on_" + self.surface(i)] += 1
                self.event("sleep_started_exhaustion" if forced else "sleep_started", i)
            body.resting_on = self.action_surface(i,actions[i])
            if body.energy <= TIRED_ENERGY + 1e-12:
                counter["tired_ticks"] += 1
            if body.sleeping:
                counter["sleep_ticks"] += 1
                counter["sleep_ticks_on_" + body.resting_on] += 1
            elif actions[i] == REST:
                counter["awake_rest_ticks"] += 1
                counter["awake_rest_ticks_on_" + body.resting_on] += 1
        result = super().step(tuple(actions))
        for i, body in enumerate(self.bodies):
            if not body.alive:
                body.sleeping = False
                body.resting_on = None
                continue
            if body.sleeping:
                attacked = self.fauna_contacts[i]["lion_attacks"] > previous_attacks[i]
                if attacked or body.energy >= WAKE_ENERGY - 1e-12:
                    body.sleeping = False
                    body.resting_on = None
                    self.rest_counters[i]["interrupted_by_attack" if attacked else "sleep_completed"] += 1
                    self.wake_guard[i] = bool(attacked)
                    self.event("woke_after_attack" if attacked else "woke_recovered", i)
                    self.events[-1]["tick"] = self.ticks
        return result

    def after_sleep_state(self, index, state):
        body = self.bodies[index]
        changed = list(state)
        changed[:3] = map(need_band, (body.hunger, body.thirst, body.fatigue))
        changed[18] = need_band(1.-body.health)
        return tuple(changed)

    def rest_stats(self, index):
        body = self.bodies[index]
        return {"energy": body.energy, "tired": body.energy <= TIRED_ENERGY + 1e-12,
                "sleeping": body.sleeping, "resting_on": body.resting_on,
                "counters": dict(self.rest_counters[index])}

    def experiment_stats(self, index):
        result = super().experiment_stats(index)
        result["rest"] = self.rest_stats(index)
        return result

    def contact_summary(self):
        result = super().contact_summary()
        result["rest_trial"] = {
            "tired_energy": TIRED_ENERGY, "exhausted_energy": EXHAUSTED_ENERGY,
            "wake_energy": WAKE_ENERGY, "bed_cell": list(self.bed.cell),
            "chair_cell": list(self.chair.cell), "awake_recovery_per_tick": AWAKE_RECOVERY,
            "sleep_recovery_per_tick": SLEEP_RECOVERY,
            "individuals": [self.rest_stats(i) for i in range(2)],
        }
        return result
