from collections import Counter
from dataclasses import dataclass

from .water_trial import WaterHabitat, WaterLearner, WaterPerception, WaterSession, Vessel, VESSEL
from .experiment import NUT, FRUIT, LOOSE_FOOD, BED, CHAIR, FOCUS
from .fauna import MEAT
from .fear_trial import CAUTION_THRESHOLD
from .planning import Goal, PROBE_ACTIONS

BASE_LENGTH = 49
CONSUMPTION_ACTIONS = (4, 5)
DIRECT_ACTIONS = (4, 5, 6)


def object_cue(obj, held=False):
    if obj is None:
        return ""
    shape = "broken" if obj.fractured else "intact"
    level = "high" if not held and obj.height > 1.5 else "ground"
    content = "solid"
    if isinstance(obj, Vessel):
        content = "liquid" if obj.water_ml else "empty"
    elif obj.kind in (NUT, FRUIT, LOOSE_FOOD, MEAT):
        content = "sealed" if obj.sealed else "present" if obj.portions else "empty"
    prefix = "held" if held else "object"
    form = getattr(obj,"material_cue",None)
    return f"{prefix}:{obj.kind}:{shape}:{level}{':'+form if form else ''}:{content}"


@dataclass(frozen=True)
class ObjectMemory:
    oid: int
    cell: tuple
    cue: str
    tick: int

    def snapshot(self):
        return {"id": self.oid, "cell": list(self.cell), "cue": self.cue, "last_seen_tick": self.tick}


@dataclass(frozen=True)
class StatePerception(WaterPerception):
    objects: tuple
    local_objects: tuple
    selected_id: int | None
    selected_cue: str
    held_cue: str
    surface_cue: str
    loose_here: bool
    visible_animals: str
    place_cue: str


class StateHabitat(WaterHabitat):
    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.object_states = [{}, {}]
        self.animal_states = [{}, {}]
        self.state_counters = [Counter(), Counter()]

    def observe(self, index):
        body = self.bodies[index]
        state = super().observe(index)
        visible = dict(self.visible_cells(body.position, body.heading)[0])
        memory = self.object_states[index]
        seen = {}
        if body.alive and not body.sleeping:
            for obj in self.objects.values():
                if obj.holder is None and obj.cell in visible and not self.depleted(obj):
                    seen[obj.id] = ObjectMemory(obj.id, obj.cell, object_cue(obj), self.ticks)
            for oid, data in list(memory.items()):
                if (data.cell in visible and oid not in seen) or self.hands[index] == oid:
                    del memory[oid]
                    self.state_counters[index]["stale_objects_removed"] += 1
            for oid, data in seen.items():
                previous = memory.get(oid)
                if previous is not None and previous.cue != data.cue:
                    self.state_counters[index]["observed_state_changes"] += 1
                memory[oid] = data
            for animal in self.animals:
                if animal.position in visible:
                    self.animal_states[index][getattr(animal,"identity",animal.species)] = (
                        animal.position, "alive" if animal.alive else "dead", self.ticks)
        selected = self.selected(index)
        held = self.held(index)
        selected_cue = object_cue(selected) if self.reachable(index, selected) else ""
        held_cue = object_cue(held, held=True)
        surface = "surface:"+self.surface(index)
        animals = ",".join(sorted(f"{a.species}:{'alive' if a.alive else 'dead'}"
                                  for a in self.animals if a.position in visible))
        place = self.community[index].places.get(body.position)
        refuge = self.causal[index].refuge.get(body.position)
        place_cue = ("place:risk" if place is not None and place.risk >= 1. else
                     "place:refuge_estimate" if refuge is not None and refuge.confidence >= .4 else "place:unknown")
        return (*state, selected_cue, held_cue, int(self.source_reachable(index)),
                int(self.elevation[index] == 0. and self.food_here(index)),
                surface, animals, place_cue)

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        selected_cue, held_cue, source, food, surface, animals, place = state[BASE_LENGTH:]
        body = self.bodies[index]
        awake = body.alive and not body.sleeping
        memory = self.object_states[index]
        local = tuple((obj.id, object_cue(obj)) for obj in self.local_targets(index)
                      if self.reachable(index, obj)) if awake else ()
        sites = {(cell, "food") for cell in body.memory.food}
        for cell in view.cells:
            if any(abs(cell[0]-p[0])+abs(cell[1]-p[1]) <= 1 for p in view.source_sites):
                sites.add((cell, "water"))
        for data in memory.values():
            sites.add((data.cell, data.cue))
            if data.cue.startswith(f"object:{BED}:"):
                sites.add((data.cell, "surface:bed"))
            if data.cue.startswith(f"object:{CHAIR}:"):
                sites.add((data.cell, "surface:chair"))
        tags = ["local", surface]
        if source:
            tags.append("water")
        if food:
            tags.append("food")
        if selected_cue:
            tags.append(selected_cue)
        if held_cue:
            tags.append(held_cue)
        return StatePerception(**(vars(view) | {"tags": tuple(tags), "sites": tuple(sorted(sites))}),
            objects=tuple(memory[oid] for oid in sorted(memory)),
            local_objects=local, selected_id=self.focus[index] if awake else None,
            selected_cue=selected_cue, held_cue=held_cue, surface_cue=surface,
            loose_here=bool(food), visible_animals=animals, place_cue=place)

    def state_stats(self, index):
        return {
            "counters": dict(self.state_counters[index]),
            "objects": [obs.snapshot() for _, obs in sorted(self.object_states[index].items())],
            "animals": [{"species": species, "cell": list(cell), "state": condition, "last_seen_tick": tick}
                        for species, (cell, condition, tick) in sorted(self.animal_states[index].items())],
        }

    def contact_summary(self):
        return super().contact_summary() | {"state_trial": {
            "individuals": [self.state_stats(i) for i in range(2)]}}


class StateSession(WaterSession):
    def transition(self, before, action, after):
        if self.goal is not None and self.goal.mode == "state_focus" and self.planned_action == action:
            changed = before.selected_id != after.selected_id
            self.stats["state_focus_steps" if changed else "state_focus_failures"] += 1
            if not changed:
                self.cooldowns[self.goal] = after.tick+6
            self.goal, self.route, self.planned_action = None, (), None
        super().transition(before, action, after)


class StateLearner(WaterLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = StateSession()
        self.state_credit = Counter()

    @staticmethod
    def features(state, action):
        base = WaterLearner.features(state[:BASE_LENGTH], action)
        selected, held, source, food, surface, animals, place = state[BASE_LENGTH:]
        group = "move" if action < 4 else WaterLearner.action_names[action]
        extra = ((group, "state_place", place), (group, "visible_animal_state", animals))
        if action >= 4:
            extra += ((group, "selected_state", selected), (group, "held_state", held))
        if action == 4:
            extra += ((group, "food_state", selected, held, food, state[0]),)
        elif action == 5:
            extra += ((group, "drink_state", selected, held, source, state[1]),)
        elif action == 6:
            extra += ((group, "surface_state", surface, state[2]),)
        return base+extra

    def outcome_key(self, state, action):
        key = super().outcome_key(state[:BASE_LENGTH], action)
        if key is not None and len(state) > BASE_LENGTH:
            return (*key, *state[BASE_LENGTH:BASE_LENGTH+4])
        return key

    def record_experience(self, before, action, after, effects=()):
        if action not in PROBE_ACTIONS:
            return
        if action in DIRECT_ACTIONS and before.needs[action-4] < (.05 if action == 6 else .12):
            self.state_credit["low_need_trials_not_rated"] += 1
            return
        labels = {effect[-1] for effect in effects}
        if action == 4:
            if "object_food_eaten" in labels:
                cue = before.held_cue or before.selected_cue
            elif before.loose_here and not before.held_cue:
                cue = "food"
            else:
                cue = before.held_cue or before.selected_cue
        elif action == 5:
            if "vessel_water_drunk" in labels:
                cue = before.held_cue if before.held_water else before.selected_cue
            elif before.source_reachable:
                cue = "water"
            else:
                cue = before.held_cue or before.selected_cue
        elif action == 6:
            cue = before.surface_cue
        else:
            cue = before.selected_cue or before.held_cue
        cue = cue or "local"
        key = cue, action
        relief = tuple(max(0., old-new) if n == action-4 else 0.
                       for n, (old, new) in enumerate(zip(before.needs, after.needs)))
        self.skill_trials[key] += 1
        self.skill_relief[key] = tuple(a+b for a, b in zip(self.skill_relief.get(key, (0.,0.,0.)), relief))
        if max(relief) > .005:
            self.skill_success[key] += 1
            self.state_credit["successful_state_outcomes"] += 1
        elif action in DIRECT_ACTIONS:
            self.state_credit["unsuccessful_state_outcomes"] += 1
        else:
            self.state_credit["other_state_experiments"] += 1

    def utility(self, tag, action, needs):
        learned = super().utility(tag, action, needs)
        if action in CONSUMPTION_ACTIONS and self.skill_trials[tag, action] == 0:
            if tag.startswith("object:") and ":ground:" in tag:
                other = "held:"+tag[len("object:"):]
            elif tag.startswith("held:"):
                other = "object:"+tag[len("held:"):]
            else:
                return learned
            return .75*super().utility(other, action, needs)
        return learned

    def choose_goal(self, state, view, session, training, action_filter=None):
        paths = session.paths(view)
        local_cues = {cue for _, cue in view.local_objects}
        candidates = {(view.position, tag) for tag in (*view.tags, *local_cues)}
        candidates.update((cell, tag) for cell, tag in view.sites
                          if cell in paths and (cell != view.position or tag in local_cues or tag in view.tags))
        goals = []
        pressure = max(view.needs)
        learned_actions = DIRECT_ACTIONS if action_filter is None else action_filter
        for cell, tag in sorted(candidates):
            cost, route = paths[cell]
            focus = cell == view.position and tag in local_cues and tag != view.selected_cue
            if focus:
                cost += 1.
            for action in learned_actions:
                if tag.startswith("object:") and ":high:" in tag and not view.elevated:
                    continue
                value = self.utility(tag, action, view.needs)*(1.+3.*view.needs[action-4]**4)
                if value <= .002:
                    continue
                if cell == view.position and tag.startswith("object:"):
                    if action == 4 and (view.held_cue or view.loose_here):
                        continue
                    if action == 5 and (view.source_reachable or view.held_water):
                        continue
                goal = Goal(cell, tag, FOCUS if focus else action, "state_focus" if focus else "learned")
                if goal not in session.cooldowns:
                    goals.append((value/(1.+.18*cost), goal, route))
            if training and tag != "local" and self.drives.survival > 0.:
                attempts = sum(self.skill_trials[tag, a] for a in PROBE_ACTIONS)
                goal = Goal(cell, tag, FOCUS if focus else -1, "state_focus" if focus else "probe")
                if goal not in session.cooldowns:
                    score = (.025+.015*self.drives.curiosity)*pressure/(1.+attempts/4.)**.5
                    goals.append((score/(1.+.24*cost), goal, route))
        if not goals:
            return None
        best = max(goals, key=lambda g: (g[0], -len(g[2]), g[1].cue, g[1].cell))
        active = next((g for g in goals if g[1] == session.goal), None)
        if active is not None and best[0] <= 1.15*active[0]:
            return active
        return best

    def water_choice(self, state, view, session):
        if view.needs[1] >= .35:
            choice = self.choose_goal(state, view, session, False, (5,))
            if choice is not None:
                return choice[1:]
        return super().water_choice(state, view, session)

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if isinstance(view, StatePerception) and not view.elevated and view.fear < CAUTION_THRESHOLD:
            if max(view.needs) >= .65 and rng.random() < min(.98, 2.*self.drives.survival*max(view.needs)):
                session.perceive(view)
                choice = self.choose_goal(state, view, session, False)
                if choice is not None:
                    _, goal, route = choice
                    session.goal, session.route = goal, route
                    session.planned_action = route[0] if route else goal.action
                    session.last_decision_mode = "state_need"
                    session.stats["state_need_decisions"] += 1
                    return session.planned_action
        return super().planning_action(state, view, session=session, training=training, rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema": "genesis-feature-q-v14-object-states",
                                     "state_credit": dict(self.state_credit)}
