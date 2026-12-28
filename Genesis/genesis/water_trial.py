from collections import Counter
from dataclasses import dataclass

from .causal_trial import CausalHabitat, CausalLearner, CausalPerception, CausalSession
from .community_trial import COMMUNITY_ACTIONS
from .experiment import PhysicalObject, KINDS, DROP, TAKE, FOCUS, THROW, PUSH, INSPECT
from .fauna import WATER_CELL
from .fear_trial import CAUTION_THRESHOLD
from .planning import Goal

VESSEL = 10
KINDS[VESSEL] = "coconut_shell"
WATER_ACTIONS = COMMUNITY_ACTIONS + ("dip", "pour")
DIP, POUR = range(len(COMMUNITY_ACTIONS), len(WATER_ACTIONS))
CAPACITY_ML = 500
SOURCE_ML = 120000
DRINK_ML = 500
DRY_MASS = .09


@dataclass
class Vessel(PhysicalObject):
    water_ml: int = 0
    capacity_ml: int = CAPACITY_ML
    last_fill_cell: tuple | None = None

    def snapshot(self):
        return super().snapshot() | {"water_ml": self.water_ml, "capacity_ml": self.capacity_ml,
                                     "last_fill_cell": list(self.last_fill_cell) if self.last_fill_cell is not None else None}

    def change_water(self, delta):
        amount = self.water_ml + delta
        if not 0 <= amount <= self.capacity_ml or (amount and self.fractured):
            raise ValueError("Invalid vessel water volume")
        self.water_ml = amount
        self.mass = DRY_MASS + amount/1000.


@dataclass(frozen=True)
class WaterPerception(CausalPerception):
    vessels: tuple
    held_vessel: int | None
    held_water: int
    held_origin: tuple | None
    selected_vessel: int | None
    source_sites: tuple
    source_reachable: bool
    selected_water: int


class WaterHabitat(CausalHabitat):
    action_names = WATER_ACTIONS

    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.source_ml = SOURCE_ML
        self.source_initial_ml = SOURCE_ML
        self.water_totals = Counter()
        self.water_individuals = [Counter(), Counter()]
        self.vessel_memory = [{}, {}]
        self.fill_origins = [{}, {}]
        self.peak_shelter_water_ml = 0
        x, y = WATER_CELL
        for cell in ((x, y), (x, y), (x-1, y), (x+1, y), (x, y-1), (x, y+1)):
            obj = Vessel(self._next_id, VESSEL, cell, DRY_MASS, .45, fracture_energy=2.7)
            self.objects[obj.id] = obj
            self._next_id += 1

    def source_reachable(self, index):
        return self.source_ml > 0 and super().can_drink(index)

    def accessible_vessel(self, index):
        held = self.held(index)
        target = self.selected(index)
        for obj in (held, target):
            if (isinstance(obj, Vessel) and not obj.fractured and obj.water_ml
                    and (obj is held or self.reachable(index, obj))):
                return obj
        return None

    def can_drink(self, index):
        return self.source_reachable(index) or self.accessible_vessel(index) is not None

    def take_source(self, amount):
        taken = min(amount, self.source_ml)
        self.source_ml -= taken
        if not self.source_ml:
            self.water.discard(WATER_CELL)
        return taken

    def water_effect(self, index, action, label, obj, amount):
        self._effect(index, action, label, obj)
        self.events[-1]["water_ml"] = amount
        self.events[-1]["cell"] = list(self.bodies[index].position)

    def drink_water(self, index):
        obj = self.accessible_vessel(index)
        if self.source_reachable(index):
            amount = self.take_source(DRINK_ML)
            self.water_individuals[index]["source_drunk_ml"] += amount
        elif obj is not None:
            amount = min(DRINK_ML, obj.water_ml)
            obj.change_water(-amount)
            self.water_individuals[index]["vessel_drunk_ml"] += amount
            self.water_effect(index, 5, "vessel_water_drunk", obj, amount)
        else:
            return 0.
        self.water_totals["human_drunk_ml"] += amount
        return .46*amount/DRINK_ML

    def drink_animal(self, animal):
        desired = 100 if animal is self.cat else 1000
        amount = self.take_source(desired)
        self.water_totals["animal_drunk_ml"] += amount
        return .46*amount/desired

    def spill(self, obj, index, action):
        amount = obj.water_ml
        if not amount:
            return
        obj.change_water(-amount)
        self.water_totals["spilled_ml"] += amount
        if index is not None:
            self.water_individuals[index]["spilled_ml"] += amount
            self.water_effect(index, action, "water_spilled", obj, amount)

    def _impact(self, index, action, target, energy):
        super()._impact(index, action, target, energy)
        if isinstance(target, Vessel) and target.fractured:
            self.spill(target, index, action)

    def _release(self, index, action, obj, cell, energy=0.):
        if isinstance(obj, Vessel) and (action == THROW or self.elevation[index] > 0):
            self.spill(obj, index, action)
        super()._release(index, action, obj, cell, energy)
        if isinstance(obj, Vessel) and action == DROP and obj.water_ml and cell != obj.last_fill_cell:
            c = self.water_individuals[index]
            c["water_deposited_ml"] += obj.water_ml
            if cell in self.shelter:
                c["water_deposited_in_shelter_ml"] += obj.water_ml
            self.water_effect(index, action, "water_deposited", obj, obj.water_ml)

    def apply_object_action(self, index, action):
        held = self.held(index)
        selected = self.refresh_focus(index)
        c = self.water_individuals[index]
        if action in (DIP, POUR):
            c[self.action_names[action]+"_attempts"] += 1
            if not isinstance(held, Vessel) or held.fractured or self.elevation[index]:
                return
            if action == DIP and self.source_reachable(index):
                amount = self.take_source(held.capacity_ml-held.water_ml)
                if amount:
                    held.change_water(amount)
                    held.last_fill_cell = self.bodies[index].position
                    self.fill_origins[index][held.id] = held.last_fill_cell
                    c["filled_ml"] += amount
                    c["successful_fills"] += 1
                    self.water_effect(index, action, "vessel_filled", held, amount)
            elif action == POUR and held.water_ml:
                if isinstance(selected, Vessel) and not selected.fractured and self.reachable(index, selected):
                    amount = min(held.water_ml, selected.capacity_ml-selected.water_ml)
                    if amount:
                        held.change_water(-amount)
                        selected.change_water(amount)
                        selected.last_fill_cell = held.last_fill_cell
                        self.fill_origins[index][selected.id] = held.last_fill_cell
                        c["poured_ml"] += amount
                        self.water_effect(index, action, "water_transferred", selected, amount)
                elif super().can_drink(index):
                    amount = held.water_ml
                    held.change_water(-amount)
                    self.source_ml += amount
                    self.water.add(WATER_CELL)
                    c["returned_ml"] += amount
                    self.water_effect(index, action, "water_returned", held, amount)
                else:
                    self.spill(held, index, action)
            return
        if action == DROP and isinstance(held, Vessel) and not self.elevation[index]:
            self.experiments[index]["drop_attempts"] += 1
            self._release(index, action, held, self.bodies[index].position)
            return
        old_cell = selected.cell if selected is not None else None
        super().apply_object_action(index, action)
        if action == PUSH and isinstance(selected, Vessel) and selected.cell != old_cell:
            self.spill(selected, index, action)

    def observe(self, index):
        state = super().observe(index)
        b = self.bodies[index]
        if not b.alive or b.sleeping:
            return state
        visible = dict(self.visible_cells(b.position, b.heading)[0])
        memory = self.vessel_memory[index]
        for oid, data in list(memory.items()):
            if data[0] in visible:
                del memory[oid]
        for obj in self.objects.values():
            if isinstance(obj, Vessel) and obj.holder is None and obj.cell in visible:
                memory[obj.id] = (obj.cell, obj.water_ml, obj.fractured)
            elif isinstance(obj, Vessel) and obj.holder == index:
                memory.pop(obj.id, None)
        return state

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        held = self.held(index)
        target = self.selected(index)
        own = isinstance(held, Vessel)
        selected = isinstance(target, Vessel) and self.reachable(index, target)
        source_sites = tuple(sorted(self.bodies[index].memory.water))
        return WaterPerception(**vars(view),
            vessels=tuple((oid, *data) for oid, data in sorted(self.vessel_memory[index].items())),
            held_vessel=held.id if own else None, held_water=held.water_ml if own else 0,
            held_origin=self.fill_origins[index].get(held.id) if own else None,
            selected_vessel=target.id if selected else None, source_sites=source_sites,
            source_reachable=self.source_reachable(index),
            selected_water=target.water_ml if selected else 0)

    def shelter_water(self):
        return sum(obj.water_ml for obj in self.objects.values() if isinstance(obj, Vessel)
                   and obj.holder is None and obj.cell in self.shelter)

    def step(self, actions):
        before = [(b.position, self.held(i)) for i, b in enumerate(self.bodies)]
        result = super().step(actions)
        for i, (pos, held) in enumerate(before):
            b = self.bodies[i]
            if isinstance(held, Vessel) and held.water_ml:
                if not b.alive and held.holder is None:
                    self.spill(held, None, DROP)
                elif held.holder == i and pos != b.position:
                    self.water_individuals[i]["water_carried_steps"] += 1
        if self.ticks % 12 == 0:
            for obj in self.objects.values():
                if isinstance(obj, Vessel) and obj.water_ml:
                    obj.change_water(-1)
                    self.water_totals["evaporated_ml"] += 1
        self.peak_shelter_water_ml = max(self.peak_shelter_water_ml, self.shelter_water())
        if self.water_balance() != self.source_initial_ml:
            raise RuntimeError("Water balance violated")
        return result

    def water_balance(self):
        return self.source_ml + sum(obj.water_ml for obj in self.objects.values()
                                    if isinstance(obj, Vessel)) + sum(self.water_totals.values())

    def water_stats(self, index):
        return {"counters": dict(self.water_individuals[index]),
                "known_vessels": [{"id": oid, "cell": list(cell), "water_ml": amount, "fractured": broken}
                                  for oid, cell, amount, broken in sorted(
                                      (oid, *data) for oid, data in self.vessel_memory[index].items())]}

    def experiment_stats(self, index):
        return super().experiment_stats(index) | {"water": self.water_stats(index)}

    def contact_summary(self):
        result = super().contact_summary()
        result["water_trial"] = {
            "initial_ml": self.source_initial_ml, "source_ml": self.source_ml,
            "vessels_ml": sum(obj.water_ml for obj in self.objects.values() if isinstance(obj, Vessel)),
            "shelter_ml": self.shelter_water(), "peak_shelter_ml": self.peak_shelter_water_ml,
            "human_drunk_ml": self.water_totals["human_drunk_ml"],
            "animal_drunk_ml": self.water_totals["animal_drunk_ml"],
            "spilled_ml": self.water_totals["spilled_ml"],
            "evaporated_ml": self.water_totals["evaporated_ml"],
            "balance_ml": self.water_balance(), "conserved": self.water_balance() == self.source_initial_ml,
            "individuals": [self.water_stats(i) for i in range(2)]}
        return result


class WaterSession(CausalSession):
    def transition(self, before, action, after):
        if self.goal is not None and self.goal.mode == "water_transport" and self.planned_action == action and action >= 4:
            success = (action == FOCUS and before.selected_vessel != after.selected_vessel
                       or action == TAKE and after.held_vessel is not None
                       or action == DIP and after.held_water > before.held_water
                       or action == DROP and before.held_vessel is not None and after.held_vessel is None
                       or action == 5 and after.needs[1] < before.needs[1])
            self.stats["water_plan_successes" if success else "water_plan_failures"] += 1
            if not success:
                self.cooldowns[self.goal] = after.tick+6
            self.goal, self.route, self.planned_action = None, (), None
        super().transition(before, action, after)


class WaterLearner(CausalLearner):
    action_names = WATER_ACTIONS

    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = WaterSession()

    @staticmethod
    def features(state, action):
        if action in (DIP, POUR):
            group = WATER_ACTIONS[action]
            return ((group, "bias"), (group, "object", *state[20:27]),
                    (group, "liquid_near", state[4]), (group, "thirst", state[1]))
        return CausalLearner.features(state, action)

    def action_weights(self, state):
        weights = super().action_weights(state)
        held = state[23] == VESSEL and not state[24]
        weights[DIP] *= 3. if held and state[4] and not state[26] else .02
        weights[POUR] *= 1. if held and not state[26] else .02
        if state[20] == VESSEL and state[25] and not state[23]:
            weights[TAKE] *= 1.+2.*self.drives.curiosity
        return weights

    def knows(self, label):
        return any(e[-1] == label for e in self.experiences.keys() | self.demonstrations.keys())

    def water_choice(self, state, view, session):
        if not self.knows("vessel_filled"):
            return None
        paths = session.paths(view)
        def local(action, tag):
            return Goal(view.position, tag, action, "water_transport"), ()
        def route_to(cell, action, tag):
            return Goal(cell, tag, action, "water_transport"), paths[cell][1]
        if view.held_water or view.selected_water:
            if view.needs[1] >= .28 and not view.source_reachable:
                return local(5, "liquid")
        if view.held_vessel is not None:
            if state[24]:
                return local(DROP, "broken_shell")
            if view.held_water:
                if not self.knows("vessel_water_drunk") or not any(e[0] == DROP and e[4] == VESSEL and e[-1] == "released" for e in self.experiences.keys() | self.demonstrations.keys()):
                    if view.source_reachable:
                        options = [(cost, cell) for cell, (cost, route) in paths.items()
                                   if route and all(abs(cell[0]-p[0])+abs(cell[1]-p[1]) > 1 for p in view.source_sites)]
                        if options:
                            return route_to(min(options)[1], 5, "liquid_probe")
                    return None
                if max(view.needs) >= .78 or view.held_origin is None:
                    return None
                places = [(safe+min(.5, recovered*.025)+min(.5, deposited*.06)-risk-.06*paths[cell][0], cell)
                          for cell, safe, risk, recovered, deposited in view.places
                          if cell in paths and cell != view.held_origin and (safe >= .4 or recovered >= 5 or deposited)]
                if places and max(places)[0] > .1:
                    return route_to(max(places)[1], DROP, "liquid_cache")
                return None
            if view.source_reachable:
                return local(DIP, "liquid_source")
            options = [(paths[cell][0], cell) for cell in view.source_sites if cell in paths]
            return route_to(min(options)[1], DIP, "liquid_source") if options else None
        if state[23] or not view.source_sites:
            return None
        options = [(paths[cell][0]-.2*(amount > 0), oid, cell) for oid, cell, amount, fractured in view.vessels
                   if cell in paths and not fractured]
        if options:
            _, oid, cell = min(options)
            return route_to(cell, TAKE if cell != view.position or view.selected_vessel == oid else FOCUS, "shell")
        return None

    def local_experiment(self, state, view, session, rng):
        if max(view.needs) >= .75 or self.knows("vessel_filled"):
            return None
        candidates = ()
        if view.held_vessel is not None and not state[24] and view.source_reachable:
            candidates = (DIP, POUR, INSPECT, DROP)
        elif not state[23] and any(cell == view.position and not broken for _, cell, _, broken in view.vessels):
            candidates = (TAKE, INSPECT) if view.selected_vessel is not None else (FOCUS,)
        if not candidates or rng.random() >= .5*self.drives.curiosity:
            return None
        weights = self.action_weights(state)
        scores = [weights[a]/(1.+self.outcome_attempts[self.outcome_key(state, a)])**.7 for a in candidates]
        action = rng.choices(candidates, weights=scores, k=1)[0]
        session.goal, session.route, session.planned_action = None, (), None
        session.last_decision_mode = "vessel_experiment"
        session.stats["water_local_experiments"] += 1
        return action

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if (isinstance(view, WaterPerception) and not view.elevated and view.fear < CAUTION_THRESHOLD
                and (training or self.knows("vessel_water_drunk"))):
            if training:
                action = self.local_experiment(state, view, session, rng)
                if action is not None:
                    return action
            if max(view.needs[0], view.needs[2]) < .78 and (view.held_vessel is not None
                    or view.needs[1] >= .35 or session.goal is not None and session.goal.mode == "water_transport"
                    or rng.random() < .12*self.drives.curiosity):
                session.perceive(view)
                choice = self.water_choice(state, view, session)
                if choice is not None and choice[0] not in session.cooldowns:
                    goal, route = choice
                    session.goal, session.route = goal, route
                    session.planned_action = route[0] if route else goal.action
                    session.last_decision_mode = "water_transport"
                    session.stats["water_plan_decisions"] += 1
                    return session.planned_action
        return super().planning_action(state, view, session=session, training=training, rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema": "genesis-feature-q-v13-water"}
