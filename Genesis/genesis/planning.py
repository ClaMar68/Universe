from collections import Counter
from dataclasses import dataclass, field
from heapq import heappop, heappush
from math import sqrt

from .discovery import DiscoveryHabitat, DiscoveryLearner
from .learning import DIRECTIONS, urgency

NEED_NAMES = ("hunger", "thirst", "fatigue")
NEED_WEIGHTS = (.4, .45, .15)
PROBE_ACTIONS = (4, 5, 6, *range(10, 25))


def neighbor(cell, action):
    dx, dy = DIRECTIONS[action]
    return cell[0]+dx, cell[1]+dy


def cue_tags(state):
    tags = ["local"]
    if state[3]:
        tags.append("food")
    if state[4]:
        tags.append("water")
    if state[20] and state[25]:
        tags.append(f"object:{state[20]}")
    if state[23]:
        tags.append(f"held:{state[23]}")
    return tuple(tags)


@dataclass(frozen=True)
class Perception:
    position: tuple
    needs: tuple
    tags: tuple
    cells: frozenset
    sites: tuple
    dangers: tuple
    walls: int
    elevated: bool
    tick: int


class PlanningHabitat(DiscoveryHabitat):
    def planning_perception(self, index, state):
        body = self.bodies[index]
        sites = {(cell, "food") for cell in body.memory.food}
        sites.update((cell, "water") for cell in body.memory.water)
        sites.update((cell, tag) for tag, memory in self.social_sites[index].items()
                     for cell in memory)
        sites.update((cell, f"object:{signature[0]}")
                     for cell, signature, _ in self.known[index].values())
        return Perception(
            body.position, (body.hunger, body.thirst, body.fatigue), cue_tags(state),
            frozenset(body.memory.cells) | {body.position}, tuple(sorted(sites)),
            tuple(sorted((cell, severity) for cell, (severity, _) in self.danger_memory[index].items())),
            state[19], bool(state[26]), self.ticks,
        )


@dataclass(frozen=True)
class Goal:
    cell: tuple
    cue: str
    action: int
    mode: str

    def snapshot(self):
        return {"cell": list(self.cell), "cue": self.cue, "action": self.action, "mode": self.mode}


@dataclass
class Session:
    cells: set = field(default_factory=set)
    walls: set = field(default_factory=set)
    traversed: set = field(default_factory=set)
    temporary_blocks: dict = field(default_factory=dict)
    cooldowns: dict = field(default_factory=dict)
    probe_streak: Counter = field(default_factory=Counter)
    stats: Counter = field(default_factory=Counter)
    goal: Goal | None = None
    route: tuple = ()
    planned_action: int | None = None
    last_decision_mode: str = "free"

    def perceive(self, view):
        self.cells.update(view.cells)
        self.cells.add(view.position)
        for action in range(4):
            edge = (view.position, neighbor(view.position, action))
            if view.walls & (1 << action):
                self.walls.add(edge)
                self.walls.add(edge[::-1])
        self.temporary_blocks = {edge: tick for edge, tick in self.temporary_blocks.items() if tick > view.tick}
        self.cooldowns = {goal: tick for goal, tick in self.cooldowns.items() if tick > view.tick}

    def paths(self, view):
        origin = view.position
        paths = {origin: (0., ())}
        if view.elevated:
            return paths
        hazard = dict(view.dangers)
        heap = [(0., origin)]
        while heap:
            cost, cell = heappop(heap)
            if cost != paths[cell][0]:
                continue
            for action in range(4):
                destination = neighbor(cell, action)
                edge = (cell, destination)
                if (destination not in self.cells or edge in self.walls
                        or edge in self.temporary_blocks):
                    continue
                tentative = 0. if edge in self.traversed else .25
                new = cost+1.+tentative+.8*hazard.get(destination, 0)
                if destination not in paths or new < paths[destination][0]:
                    paths[destination] = (new, paths[cell][1]+(action,))
                    heappush(heap, (new, destination))
        return paths

    def abandon(self, goal, tick):
        self.cooldowns[goal] = tick+6
        self.stats["replans"] += 1
        self.goal, self.route, self.planned_action = None, (), None

    def transition(self, before, action, after):
        if action < 4 and not before.elevated:
            expected = neighbor(before.position, action)
            edge = (before.position, expected)
            if after.position == expected:
                self.traversed.add(edge)
                self.traversed.add(edge[::-1])
                self.temporary_blocks.pop(edge, None)
                if self.planned_action == action:
                    self.stats["planned_moves"] += 1
                    if self.route and self.route[0] == action:
                        self.route = self.route[1:]
            elif not before.walls & (1 << action):
                self.temporary_blocks[edge] = after.tick+5
                if self.planned_action == action and self.goal is not None:
                    self.stats["blocked_plan_steps"] += 1
                    self.abandon(self.goal, after.tick)
        if self.planned_action == action and action >= 4 and self.goal is not None:
            relief = tuple(max(0., old-new) for old, new in zip(before.needs, after.needs))
            self.stats["planned_goal_attempts"] += 1
            if self.goal.mode == "probe":
                self.stats["probe_attempts"] += 1
            if max(relief) > .005:
                self.stats["goals_with_relief"] += 1
                if self.goal.mode == "probe":
                    self.stats["probe_discoveries"] += 1
                    self.probe_streak.pop(self.goal, None)
                self.goal, self.route = None, ()
            else:
                self.stats["goals_without_relief"] += 1
                if self.goal.mode == "probe":
                    self.probe_streak[self.goal] += 1
                    if self.probe_streak[self.goal] >= 4:
                        self.probe_streak.pop(self.goal, None)
                        self.abandon(self.goal, after.tick)
                else:
                    self.abandon(self.goal, after.tick)
        self.planned_action = None

    def snapshot(self):
        return {
            "counters": dict(self.stats), "active_goal": self.goal.snapshot() if self.goal else None,
            "planned_route": list(self.route), "last_decision_mode": self.last_decision_mode,
            "known_cells": len(self.cells),
            "traversed_edges": len(self.traversed), "known_wall_edges": len(self.walls),
            "temporary_blocked_edges": len(self.temporary_blocks),
        }


class PlanningLearner(DiscoveryLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.skill_trials = Counter()
        self.skill_relief = {}
        self.skill_success = Counter()
        self.session = Session()

    def record_experience(self, before, action, after):
        if action not in PROBE_ACTIONS:
            return
        relief = tuple(max(0., old-new) for old, new in zip(before.needs, after.needs))
        evidence_tags = tuple(tag for tag in before.tags if tag != "local") or ("local",)
        for tag in evidence_tags:
            key = tag, action
            self.skill_trials[key] += 1
            previous = self.skill_relief.get(key, (0., 0., 0.))
            self.skill_relief[key] = tuple(old+new for old, new in zip(previous, relief))
            if max(relief) > .005:
                self.skill_success[key] += 1

    def utility(self, tag, action, needs):
        key = tag, action
        attempts = self.skill_trials[key]
        if not attempts or not self.skill_success[key]:
            return 0.
        relief = self.skill_relief[key]
        return sum(weight*(urgency(need)-urgency(max(0., need-effect/attempts)))
                   for weight, need, effect in zip(NEED_WEIGHTS, needs, relief))

    def probe_action(self, state, tag, rng):
        weights = self.action_weights(state)
        scores = {action: weights[action]/(1.+self.skill_trials[tag, action])**1.5
                  for action in PROBE_ACTIONS}
        best = max(scores.values())
        return rng.choice([action for action, score in scores.items() if score == best])

    def choose_goal(self, state, view, session, training):
        paths = session.paths(view)
        candidates = {(view.position, tag) for tag in view.tags}
        candidates.update((cell, tag) for cell, tag in view.sites
                          if cell in paths and cell != view.position)
        goals = []
        pressure = max(view.needs)
        tags = {tag for _, tag in candidates}
        learned_actions = {tag: [(self.utility(tag, action, view.needs), action) for action in PROBE_ACTIONS]
                           for tag in tags}
        trial_counts = {tag: sum(self.skill_trials[tag, action] for action in PROBE_ACTIONS) for tag in tags}
        for cell, tag in sorted(candidates):
            cost, route = paths[cell]
            for utility, action in learned_actions[tag]:
                if utility > .002:
                    goal = Goal(cell, tag, action, "learned")
                    if goal not in session.cooldowns:
                        goals.append((utility/(1.+.18*cost), goal, route))
            if training and tag != "local" and self.drives.survival > 0.:
                attempts = trial_counts[tag]
                probe_value = (.025+.015*self.drives.curiosity)*pressure/sqrt(1.+attempts/4.)
                goal = Goal(cell, tag, -1, "probe")
                if goal not in session.cooldowns:
                    goals.append((probe_value/(1.+.24*cost), goal, route))
        if not goals:
            return None
        def rank(item):
            return item[0], -len(item[2]), item[1].cue, item[1].cell
        best = max(goals, key=rank)
        if session.goal is not None:
            active = next((item for item in goals if item[1] == session.goal), None)
            arrived = next((item for item in goals if item[1].cell == view.position
                            and item[1].cue == session.goal.cue
                            and item[1].mode == session.goal.mode
                            and item[1].action == session.goal.action), None)
            candidate = arrived or active
            if candidate is not None and best[0] <= 1.5*candidate[0]:
                return candidate
        return best

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        session.perceive(view)
        session.planned_action = None
        session.last_decision_mode = "free"
        pressure = max(view.needs)
        propensity = min(.96, 2.*self.drives.survival*pressure)
        if rng.random() >= propensity:
            session.route = ()
            session.stats["free_decisions"] += 1
            return super().action(state, training=training, rng=rng)
        choice = self.choose_goal(state, view, session, training)
        if choice is None:
            session.goal, session.route = None, ()
            session.stats["free_decisions"] += 1
            return super().action(state, training=training, rng=rng)
        _, goal, route = choice
        if session.goal != goal:
            arrived = (session.goal is not None and goal.cell == view.position
                       and goal.cue == session.goal.cue and goal.mode == session.goal.mode
                       and goal.action == session.goal.action)
            if arrived:
                session.stats["goal_arrivals"] += 1
            else:
                session.stats["goals_selected"] += 1
                if session.goal is not None:
                    session.stats["goal_switches"] += 1
        session.goal, session.route = goal, route
        if route:
            action = route[0]
        elif goal.mode == "probe":
            action = self.probe_action(state, goal.cue, rng)
        else:
            action = goal.action
        session.planned_action = action
        session.last_decision_mode = "route" if route else goal.mode
        session.stats["planned_decisions"] += 1
        return action

    def planning_stats(self):
        return {
            **self.session.snapshot(),
            "learned_context_actions": len(self.skill_trials),
            "learned_need_relief_actions": sum(v > 0 for v in self.skill_success.values()),
            "experience_trials": sum(self.skill_trials.values()),
            "learned_relief_examples": [
                {"cue": tag, "action": self.action_names[action],
                 "attempts": self.skill_trials[tag, action], "successes": count,
                 "mean_need_relief": dict(zip(NEED_NAMES,
                     (total/self.skill_trials[tag, action] for total in self.skill_relief[tag, action])))}
                for (tag, action), count in sorted(self.skill_success.items()) if count
            ],
        }

    def snapshot(self):
        result = super().snapshot()
        result["schema"] = "genesis-feature-q-v8-planning"
        result["planning"] = self.planning_stats()
        result["learned_action_outcomes"] = [
            {"cue": tag, "action": self.action_names[action], "attempts": count,
             "relief_sum": list(self.skill_relief[tag, action]),
             "successes": self.skill_success[tag, action]}
            for (tag, action), count in sorted(self.skill_trials.items())
        ]
        return result
