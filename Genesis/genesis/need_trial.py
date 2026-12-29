from collections import Counter
from dataclasses import dataclass, field, replace

from .experiment import DROP, FOCUS
from .fear_trial import CAUTION_THRESHOLD
from .planning import Goal, NEED_NAMES
from .sequence_trial import SequenceHabitat, SequenceLearner, SequencePerception, SequenceSession, personal_context

NEED_THRESHOLD = .60
NEED_MARGIN = .15
CRITICAL_NEED = .82
MISSING_CUE_RETRY = 24


class NeedHabitat(SequenceHabitat):
    pass


@dataclass
class NeedSession(SequenceSession):
    need_trials: Counter = field(default_factory=Counter)
    need_relief: Counter = field(default_factory=Counter)
    visits: Counter = field(default_factory=Counter)
    last_visit_tick: int = -1
    priority_need: int | None = None
    missing_cues: dict = field(default_factory=dict)

    @staticmethod
    def reachable_cues(view):
        return set(view.tags) | {cue for _,cue in view.local_objects}

    def verified_sites(self, view):
        return tuple((cell,cue) for cell,cue in view.sites
                     if self.missing_cues.get((cell,cue),-1) <= view.tick)

    def perceive(self, view):
        super().perceive(view)
        if isinstance(view, SequencePerception) and view.awake and view.tick > self.last_visit_tick:
            self.visits[view.position] += 1
            self.last_visit_tick = view.tick
            local = self.reachable_cues(view)
            self.missing_cues = {key: retry for key,retry in self.missing_cues.items()
                                 if retry > view.tick and not (key[0] == view.position and key[1] in local)}

    def transition(self, before, action, after):
        if (isinstance(before, SequencePerception) and isinstance(after, SequencePerception)
                and before.awake and after.awake and self.goal is not None
                and self.planned_action == action and action < 4 and not after.micro_path
                and before.position != after.position == self.goal.cell
                and (self.goal.cue in ("food","water") or self.goal.cue.startswith("object:"))
                and self.goal.cue not in self.reachable_cues(after)):
            self.missing_cues[self.goal.cell,self.goal.cue] = after.tick+MISSING_CUE_RETRY
            self.stats["need_missing_cue_arrivals"] += 1
        if (isinstance(before, SequencePerception) and isinstance(after, SequencePerception)
                and before.awake and after.awake and before.position == after.position
                and not after.micro_path and after.injury <= before.injury+1e-8
                and after.tick == before.tick+1 and action in (4,5)
                and before.needs[action-4] >= .12):
            cues = (before.held_cue,) if before.held_cue else tuple(
                cue for cue in before.tags if cue in ("food", "water") or cue == before.selected_cue)
            for cue in set(cues):
                self.need_trials[action-4, cue] += 1
                if before.needs[action-4]-after.needs[action-4] > .005:
                    self.need_relief[action-4, cue] += 1
            if self.last_decision_mode == "need_probe":
                self.stats["need_probe_attempts"] += 1
                if before.needs[action-4]-after.needs[action-4] > .005:
                    self.stats["need_probe_relief"] += 1
        super().transition(before, action, after)

    def snapshot(self):
        return super().snapshot() | {"need_search": {
            "priority": NEED_NAMES[self.priority_need] if self.priority_need is not None else None,
            "cue_trials": [{"need": NEED_NAMES[i], "cue": cue, "attempts": count,
                            "coincident_relief": self.need_relief[i,cue]}
                           for (i,cue),count in sorted(self.need_trials.items())],
            "visited_cells": len(self.visits),
            "missing_cues": [{"cell": list(cell), "cue": cue, "retry_tick": retry}
                             for (cell,cue),retry in sorted(self.missing_cues.items())],
        }}


class NeedLearner(SequenceLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = NeedSession()

    def priority(self, view, session=None):
        i = max(range(2), key=lambda j: (view.needs[j], self.rates[j]))
        if view.needs[2] >= .85:
            return None
        if view.needs[i] >= CRITICAL_NEED:
            previous = session.priority_need if isinstance(session, NeedSession) else None
            if previous is not None and view.needs[previous] >= view.needs[i]-.08:
                return previous
            return i
        other = max(view.needs[1-i], view.needs[2])
        return i if view.needs[i] >= NEED_THRESHOLD and view.needs[i] >= other+NEED_MARGIN else None

    def choose_goal(self, state, view, session, training, action_filter=None):
        if isinstance(session, NeedSession) and isinstance(view, SequencePerception):
            view = replace(view,sites=session.verified_sites(view))
            if action_filter is None:
                need = self.priority(view, session)
                if need is not None:
                    action_filter = (need+4,)
        return super().choose_goal(state, view, session, training, action_filter)

    def need_choice(self, state, view, session, need):
        action = need+4
        view = replace(view,sites=session.verified_sites(view))
        learned = super().choose_goal(state, view, session, False, (action,))
        if learned is not None:
            _, goal, route = learned
            if self.safe_route(view, route) and (route or not session.blocked(view, goal.action)):
                return goal, route, "need_known"

        sequence = session.best_sequence(view)
        if sequence is not None and sequence[1][-1] == action:
            _, steps, public, contexts = sequence
            key = personal_context(view), steps
            session.pending_sequence = ((view.tick+1, steps[1:], contexts[1:], public, key)
                                        if len(steps)>1 else None)
            if len(steps) == 1:
                session.terminal_sequence = key, view.tick, steps[0]
            session.stats["sequence_plans"] += 1
            session.stats["sequence_multistep_plans"] += int(len(steps)>1)
            session.stats["sequence_observable_plans"] += int(public)
            return Goal(view.position, "experienced_sequence", steps[0], "sequence"), (), "sequence"

        paths = session.paths(view)
        local_cues = {cue for _,cue in view.local_objects}
        local = local_cues | {cue for cue in view.tags if cue in ("food", "water")}
        if view.held_cue:
            local = {view.held_cue}
        options = []
        sites = {(view.position, cue) for cue in local}
        if not view.held_cue:
            sites.update((cell, cue) for cell,cue in view.sites
                         if cell != view.position and (cue in ("food","water") or cue.startswith("object:")))
        for cell,cue in sorted(sites):
            if cell not in paths or ":high:" in cue and not view.elevated:
                continue
            cost,route = paths[cell]
            trials = max(session.need_trials[need,cue], self.skill_trials[cue,action])
            if trials >= 3:
                continue
            focus = cell == view.position and cue in local_cues and cue != view.selected_cue
            actual = FOCUS if focus else action
            goal = Goal(cell,cue,actual,"need_probe")
            if goal in session.cooldowns or not self.safe_route(view,route):
                continue
            if not route and session.blocked(view,actual):
                continue
            score = 1./((1.+trials)*(1.+.18*(cost+int(focus))))
            options.append((score,goal,route))
        if options:
            best = max(options,key=lambda item:(item[0],-len(item[2]),item[1].cue,item[1].cell))
            active = next((item for item in options if item[1] == session.goal), None)
            if active is not None and active[2] and session.last_decision_mode == "need_probe":
                best = active
            _,goal,route = best
            return goal,route,"need_probe"

        if view.held_cue and not session.blocked(view,DROP):
            goal = Goal(view.position,view.held_cue,DROP,"need_clear_hand")
            if goal not in session.cooldowns:
                return goal,(),"need_clear_hand"

        options = []
        for cell,(cost,route) in paths.items():
            if not route or not self.safe_route(view,route):
                continue
            score = 1./((1.+session.visits[cell])*(1.+.12*cost))
            goal = Goal(cell,"unexplored_context",-1,"need_search")
            if goal not in session.cooldowns:
                options.append((score,goal,route))
        if options:
            best = max(options,key=lambda item:(item[0],-len(item[2]),item[1].cell))
            active = next((item for item in options if item[1] == session.goal), None)
            if active is not None and session.last_decision_mode == "need_search":
                best = active
            _,goal,route = best
            return goal,route,"need_search"
        return None

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if isinstance(view, SequencePerception) and isinstance(session, NeedSession):
            session.perceive(view)
            need = self.priority(view, session)
            continuing = (need is not None and need == session.priority_need
                          and session.goal is not None
                          and (session.route or session.goal.cell == view.position)
                          and session.last_decision_mode in ("need_probe", "need_known", "need_search"))
            session.priority_need = need
            if (need is not None and view.awake and not view.elevated
                    and view.fear < CAUTION_THRESHOLD and view.noticed_threat is None
                    and view.needs[2] < .85 and self.drives.survival > 0
                    and session.pending_sequence is None
                    and (continuing or rng.random() < min(.98, 1.4*self.drives.survival*view.needs[need]))):
                choice = self.need_choice(state,view,session,need)
                if choice is not None:
                    goal,route,mode = choice
                    session.stats["need_priority_decisions"] += 1
                    if continuing and goal == session.goal:
                        session.stats["need_target_continuations"] += 1
                    return self.select(session,goal,route,mode)
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema": "genesis-feature-q-v24-need-search"}
