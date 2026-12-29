from collections import Counter
from dataclasses import dataclass, field

from .adaptation_trial import PROTECTION_THRESHOLD
from .anticipation_trial import AnticipationHabitat, AnticipationLearner, AnticipationPerception, AnticipationSession
from .community_trial import GATHER
from .defense_trial import VIGILANCE
from .experiment import CLIMB, DESCEND, DROP, FOCUS, INSPECT, PUSH, STRIKE, TAKE, THROW
from .fear_trial import CAUTION_THRESHOLD
from .planning import Goal, neighbor
from .rest_trial import REST
from .state_trial import object_cue
from .water_trial import DIP, POUR

LOCAL_ACTIONS = (4, 5, FOCUS, INSPECT, TAKE, DROP, PUSH, STRIKE, THROW, CLIMB, DESCEND, GATHER, DIP, POUR)
OBSERVABLE_ACTIONS = tuple(a for a in LOCAL_ACTIONS if a not in (FOCUS, INSPECT))
FAILURE_THRESHOLD = 3
RETRY_TICKS = 12
CYCLE_WINDOW = 8
SEQUENCE_DEPTH = 3


def public_context(view):
    return (view.held_cue, view.loose_here, view.source_reachable, view.elevated)


def personal_context(view):
    return (*public_context(view), view.selected_cue, view.surface_cue)


@dataclass(frozen=True)
class WitnessedTransition:
    tick: int
    before: tuple
    action: int
    after: tuple
    consumed: int | None


@dataclass(frozen=True)
class SequencePerception(AnticipationPerception):
    held_id: int | None
    witnessed_transition: WitnessedTransition | None


class SequenceHabitat(AnticipationHabitat):
    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.witnessed_transitions = [None, None]

    def visible_peer_context(self, observer):
        actor = 1-observer
        watcher, body = self.bodies[observer], self.bodies[actor]
        if (not watcher.alive or watcher.sleeping or not body.alive or body.sleeping
                or not self.detailed_peer_visible(observer)):
            return None
        visible = dict(self.visible_cells(watcher.position, watcher.heading)[0])
        if body.position not in visible:
            return None
        nearby_water = self.source_reachable(actor)
        if nearby_water and not any(cell in visible for cell in self.water_sites()):
            return None
        return (object_cue(self.held(actor), held=True),
                bool(self.elevation[actor] == 0. and self.food.get(body.position, 0)),
                bool(nearby_water), bool(self.elevation[actor]))

    def step(self, actions):
        self.witnessed_transitions = [None, None]
        if self.finished or len(actions) != 2 or any(
                (body.alive and (type(action) is not int or not 0 <= action < len(self.action_names)))
                or (not body.alive and action is not None)
                for body,action in zip(self.bodies,actions)):
            return super().step(actions)
        before = [self.visible_peer_context(i) if actions[1-i] in OBSERVABLE_ACTIONS else None
                  for i in range(2)]
        result = super().step(actions)
        for i, initial in enumerate(before):
            if initial is None:
                continue
            final = self.visible_peer_context(i)
            actor = 1-i
            labels = {effect[-1] for effect in self.last_demonstrations[i] if effect[0] == actions[actor]}
            if final is None or not labels:
                continue
            consumed = 0 if "consumed_food" in labels else 1 if "consumed_water" in labels else None
            if initial != final or consumed is not None:
                self.witnessed_transitions[i] = WitnessedTransition(self.ticks, initial, actions[actor], final, consumed)
        return result

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        return SequencePerception(**vars(view), held_id=self.hands[index] if view.awake else None,
                                  witnessed_transition=self.witnessed_transitions[index] if view.awake else None)


@dataclass
class ActionEvidence:
    own_attempts: int = 0
    witnessed: int = 0
    outcomes: Counter = field(default_factory=Counter)
    relief: dict = field(default_factory=dict)

    def add(self, destination, improvement, witnessed=False):
        weight = .5 if witnessed else 1.
        self.witnessed += int(witnessed)
        self.own_attempts += int(not witnessed)
        self.outcomes[destination] += weight
        old = self.relief.get(destination, (0., 0.))
        self.relief[destination] = tuple(a+weight*b for a,b in zip(old, improvement))

    def branches(self):
        total = self.own_attempts+.5*self.witnessed+1.
        for destination, count in self.outcomes.items():
            yield destination, count/total, tuple(x/count for x in self.relief[destination])


@dataclass
class SequenceSession(AnticipationSession):
    personal_model: dict = field(default_factory=dict)
    public_model: dict = field(default_factory=dict)
    failures: Counter = field(default_factory=Counter)
    retry_after: dict = field(default_factory=dict)
    cycle_counts: Counter = field(default_factory=Counter)
    cycle_retry: dict = field(default_factory=dict)
    pickup: tuple | None = None
    last_witness_tick: int = -1
    route_reassessment_until: int = -1
    pending_sequence: tuple | None = None
    terminal_sequence: tuple | None = None
    chain_failures: Counter = field(default_factory=Counter)
    chain_retry: dict = field(default_factory=dict)

    @staticmethod
    def add_edge(model, initial, action, final, improvement, witnessed=False):
        actions = model.setdefault(initial, {})
        actions.setdefault(action, ActionEvidence()).add(final, improvement, witnessed)

    def perceive(self, view):
        super().perceive(view)
        if not isinstance(view, SequencePerception) or not view.awake:
            return
        sample = view.witnessed_transition
        if sample is not None and sample.tick == view.tick and sample.tick > self.last_witness_tick:
            self.last_witness_tick = sample.tick
            relief = tuple(.15 if i == sample.consumed else 0. for i in range(2))
            self.add_edge(self.public_model, sample.before, sample.action, sample.after, relief, True)
            self.stats["sequence_witnessed_transitions"] += 1

    def blocked(self, view, action):
        key = personal_context(view), action
        return (self.retry_after.get(key, -1) > view.tick
                or action == TAKE and self.cycle_retry.get((view.position, view.selected_id, view.selected_cue), -1) > view.tick)

    def record_cycle(self, before, action, after):
        if self.pickup is not None:
            tick, origin, oid, cue, start = self.pickup
            valid = (before.position == after.position == origin and before.held_id == oid
                     and before.held_cue == cue and after.tick-tick <= CYCLE_WINDOW)
            if action == DROP and valid and after.held_id is None:
                self.cycle_counts[start] += 1
                self.stats["sequence_reversible_cycles"] += 1
                if self.cycle_counts[start] >= 2:
                    self.cycle_retry[start] = after.tick+RETRY_TICKS*min(8,self.cycle_counts[start]-1)
                    self.stats["sequence_cycle_cooldowns"] += 1
                self.pickup = None
            elif (not valid or after.held_id != oid or after.held_cue != cue
                  or action in (4, 5, DIP, POUR, THROW, STRIKE, PUSH, CLIMB, DESCEND)):
                self.pickup = None
        if (action == TAKE and before.held_id is None and after.held_id is not None
                and before.position == after.position):
            start = (before.position, after.held_id, before.selected_cue)
            self.pickup = (after.tick, before.position, after.held_id, after.held_cue, start)

    def learn_transition(self, before, action, after):
        if (not isinstance(before, SequencePerception) or not isinstance(after, SequencePerception)
                or not before.awake or not after.awake or after.micro_path
                or before.position != after.position or after.injury > before.injury+1e-8
                or after.tick != before.tick+1):
            self.pickup = None
            return
        self.record_cycle(before, action, after)
        if action not in LOCAL_ACTIONS or action in (4,5) and before.needs[action-4] < .12:
            return
        initial, final = personal_context(before), personal_context(after)
        relief = tuple(max(0., before.needs[i]-after.needs[i]) if action == i+4 else 0. for i in range(2))
        changed = (initial != final or before.selected_id != after.selected_id
                   or before.held_id != after.held_id or before.local_objects != after.local_objects)
        key = initial, action
        if max(relief) > .005 or (action not in (4,5) and changed):
            self.failures[key] = 0
            self.retry_after.pop(key, None)
        else:
            self.failures[key] += 1
            if self.failures[key] >= FAILURE_THRESHOLD:
                self.retry_after[key] = after.tick+RETRY_TICKS
                self.stats["sequence_failure_cooldowns"] += 1
        self.add_edge(self.personal_model, initial, action, final, relief)
        if action in OBSERVABLE_ACTIONS:
            self.add_edge(self.public_model, public_context(before), action, public_context(after), relief)
        self.stats["sequence_personal_transitions"] += 1

    def failed_chain(self, key, tick):
        self.chain_failures[key] += 1
        if self.chain_failures[key] >= 2:
            self.chain_retry[key] = tick+RETRY_TICKS*min(8,self.chain_failures[key]-1)
            self.stats["sequence_chain_cooldowns"] += 1

    def transition(self, before, action, after):
        self.learn_transition(before, action, after)
        if self.terminal_sequence is not None:
            key, tick, terminal_action = self.terminal_sequence
            if (isinstance(before,SequencePerception) and isinstance(after,SequencePerception)
                    and tick == before.tick and action == terminal_action and before.awake and after.awake
                    and not after.micro_path and after.injury <= before.injury+1e-8
                    and before.needs[action-4] >= .12):
                if before.needs[action-4]-after.needs[action-4] > .005:
                    self.chain_failures[key] = 0
                    self.chain_retry.pop(key,None)
                    self.stats["sequence_successful_outcomes"] += 1
                else:
                    self.failed_chain(key,after.tick)
                    self.stats["sequence_failed_outcomes"] += 1
            self.terminal_sequence = None
        if self.pending_sequence is not None and (not isinstance(after,SequencePerception)
                or not after.awake or after.micro_path or after.position != before.position
                or after.injury > before.injury+1e-8):
            self.pending_sequence = None
            self.stats["sequence_interrupted_plans"] += 1
        super().transition(before, action, after)

    def best_sequence(self, view):
        best = None
        weights = tuple(n*(.4+.6*n) for n in view.needs[:2])
        for model, first, public in ((self.personal_model, personal_context(view), False),
                                     (self.public_model, public_context(view), True)):
            def search(context, chain, contexts, probability, value, visited):
                nonlocal best
                if len(chain) >= SEQUENCE_DEPTH:
                    return
                for action, evidence in model.get(context, {}).items():
                    if not chain and self.blocked(view, action):
                        continue
                    if public and action == TAKE and context[0]:
                        continue
                    if public and action == DROP and not context[0]:
                        continue
                    for final, p, relief in evidence.branches():
                        if p < .12:
                            continue
                        steps = chain+(action,)
                        gain = sum(w*r for w,r in zip(weights, relief))
                        projected = value+probability*p*.85**len(chain)*gain
                        score = projected-.004*len(steps)
                        key = personal_context(view), steps
                        if (gain > .005 and self.chain_retry.get(key,-1) <= view.tick
                                and (best is None or score > best[0])):
                            best = score, steps, public, contexts+(context,)
                        if final != context and final not in visited:
                            search(final, steps, contexts+(context,), probability*p, projected, visited|{final})
            search(first, (), (), 1., 0., {first})
        return best if best is not None and best[0] > .012 else None

    def route_exposure(self, view, route):
        hazard = dict(view.dangers)
        protection = {cell: confidence for cell,confidence,_,_,_ in view.protection}
        position = view.position
        values = []
        for i,action in enumerate(route, 1):
            position = neighbor(position, action)
            tick = view.tick+self.travel_ticks(view, (0,)*i)
            values.append(min(1., self.risk(position,tick)+.5*hazard.get(position,0.))
                          *(1.-.75*protection.get(position,0.)))
        return sum(values)/max(1,len(values))

    def snapshot(self):
        def evidence_rows(model):
            return [{"context": list(initial), "action": action,
                     "own_attempts": e.own_attempts, "witnessed": e.witnessed,
                     "outcomes": [{"context": list(final), "weight": count,
                                   "mean_relief": [v/count for v in e.relief[final]]}
                                  for final,count in sorted(e.outcomes.items())]}
                    for initial,actions in sorted(model.items()) for action,e in sorted(actions.items())]
        return super().snapshot() | {"sequence_learning": {
            "pending_actions": list(self.pending_sequence[1]) if self.pending_sequence else [],
            "failed_sequences": [{"context": list(ctx), "actions": list(actions), "streak": n,
                                  "retry_tick": self.chain_retry.get((ctx,actions))}
                                 for (ctx,actions),n in sorted(self.chain_failures.items()) if n],
            "personal_model": evidence_rows(self.personal_model),
            "observable_model": evidence_rows(self.public_model),
            "failed_contexts": [{"context": list(ctx), "action": action, "streak": n,
                                 "retry_tick": self.retry_after.get((ctx,action))}
                                for (ctx,action),n in sorted(self.failures.items()) if n],
            "reversible_cycles": [{"cell": list(cell), "object": oid, "cue": cue, "count": n,
                                   "retry_tick": self.cycle_retry.get((cell,oid,cue))}
                                  for (cell,oid,cue),n in sorted(self.cycle_counts.items())],
        }}


class SequenceLearner(AnticipationLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = SequenceSession()

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        action = super().planning_action(state, view, session=session, training=training, rng=rng)
        if (not isinstance(view, SequencePerception) or not isinstance(session, SequenceSession)
                or not view.awake or view.fear >= CAUTION_THRESHOLD or view.noticed_threat is not None
                or not self.drives.survival):
            if isinstance(session, SequenceSession):
                session.pending_sequence = None
            return action
        if session.pending_sequence is not None:
            tick, steps, contexts, public, key = session.pending_sequence
            actual = public_context(view) if public else personal_context(view)
            terminal_need = steps[-1]-4
            urgent_other = max(view.needs[:2]) >= .8 and view.needs[terminal_need] < .6
            if (tick == view.tick and actual == contexts[0] and not session.blocked(view,steps[0])
                    and view.needs[terminal_need] >= .25 and not urgent_other):
                session.pending_sequence = ((view.tick+1,steps[1:],contexts[1:],public,key) if len(steps)>1 else None)
                if len(steps) == 1:
                    session.terminal_sequence = key,view.tick,steps[0]
                session.stats["sequence_continuations"] += 1
                return self.select(session, Goal(view.position, "experienced_sequence", steps[0], "sequence"), (), "sequence")
            session.pending_sequence = None
            if tick == view.tick and actual != contexts[0] and not urgent_other:
                session.failed_chain(key,view.tick)
                session.stats["sequence_disconfirmed_plans"] += 1
            else:
                session.stats["sequence_interrupted_plans"] += 1
        blocked = session.blocked(view, action)
        if blocked or max(view.needs[:2]) >= .45:
            sequence = session.best_sequence(view)
            known_direct = False
            if action in (4,5) and view.needs[action-4] >= max(view.needs[:2])-.10:
                evidence = session.personal_model.get(personal_context(view), {}).get(action)
                known_direct = evidence is not None and any(
                    probability*relief[action-4] > .025 for _,probability,relief in evidence.branches())
            if sequence is not None and (blocked or not known_direct
                    and (len(sequence[1]) > 1 or sequence[1][0] != action and action not in (4,5))):
                score, steps, public, contexts = sequence
                key = personal_context(view),steps
                session.pending_sequence = ((view.tick+1,steps[1:],contexts[1:],public,key) if len(steps)>1 else None)
                if len(steps) == 1:
                    session.terminal_sequence = key,view.tick,steps[0]
                session.stats["sequence_plans"] += 1
                session.stats["sequence_multistep_plans"] += int(len(steps)>1)
                session.stats["sequence_observable_plans"] += int(public)
                return self.select(session, Goal(view.position, "experienced_sequence", steps[0], "sequence"), (), "sequence")
        if blocked:
            candidates = [a for a in range(len(self.action_names)) if not session.blocked(view,a)
                          and (a >= 4 or not view.elevated and not view.walls & (1<<a)
                               and self.safe_route(view, (a,)))]
            if candidates:
                weights = self.action_weights(state)
                session.goal, session.route, session.planned_action = None, (), None
                session.stats["sequence_reconsiderations"] += 1
                session.last_decision_mode = "sequence_reconsideration"
                return rng.choices(candidates, weights=[weights[a] for a in candidates], k=1)[0]
        if (action < 4 and view.injury >= .40 and not view.elevated
                and view.tick > session.route_reassessment_until and max(view.needs) < .65):
            confidence = max((s for cell,s,_,_,_ in view.protection if cell == view.position), default=0.)
            route = session.route if session.route and session.route[0] == action else (action,)
            ticks = session.travel_ticks(view, route)
            exposure = session.route_exposure(view, route)
            future = self.forecast(view.needs, 2*ticks+8)
            goal = session.goal
            benefit = self.utility(goal.cue, goal.action, view.needs) if goal is not None and goal.action in (4,5,REST) else 0.
            cost = exposure*ticks*.025
            if confidence >= PROTECTION_THRESHOLD and max(future) < .75 and cost > benefit+.04:
                session.route_reassessment_until = view.tick+5
                session.stats["sequence_exposure_reassessments"] += 1
                session.goal,session.route,session.planned_action = None,(),None
                session.last_decision_mode = "sequence_exposure_reassessment"
                if view.needs[2] >= .20 and self.utility(view.surface_cue,REST,view.needs)>0:
                    return REST
                return VIGILANCE
        return action

    def snapshot(self):
        return super().snapshot() | {"schema": "genesis-feature-q-v23-sequences"}
