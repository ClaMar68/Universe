from collections import Counter
from dataclasses import dataclass, field, replace
from math import sqrt

from .fear_trial import CAUTION_THRESHOLD
from .home_trial import HomeHabitat, HomeLearner
from .planning import Goal, PROBE_ACTIONS, neighbor
from .response_trial import ResponsePerception, ResponseSession
from .rest_trial import REST, TIRED_ENERGY
from .sequence_trial import LOCAL_ACTIONS, personal_context


@dataclass(frozen=True)
class ReflectionPerception(ResponsePerception):
    energy: float
    resting_on: str | None
    occupied_surfaces: tuple
    companion_position: tuple | None


class ReflectionHabitat(HomeHabitat):
    revision = "28"

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        body, peer = self.bodies[index], self.bodies[1-index]
        shore = set(view.source_sites)
        sites = tuple(sorted({(cell,cue) for cell,cue in view.sites if cue != "water"}
                             | {(cell,"water") for cell in shore}))
        visible = view.awake and peer.alive and self.detailed_peer_visible(index)
        occupied = ((peer.position, "surface:"+peer.resting_on),) if (
            visible and peer.resting_on in ("bed", "chair")) else ()
        return ReflectionPerception(**(vars(view) | {"sites": sites}),
                                    energy=body.energy, resting_on=body.resting_on,
                                    occupied_surfaces=occupied,
                                    companion_position=peer.position if visible else None)


@dataclass
class Evidence:
    samples: int = 0
    mean: list = field(default_factory=lambda: [0.] * 5)
    m2: list = field(default_factory=lambda: [0.] * 5)
    absolute_error: list = field(default_factory=lambda: [0.] * 5)
    changes: int = 0
    failures: int = 0

    def add(self, values, changed):
        self.samples += 1
        for i, value in enumerate(values):
            delta = value - self.mean[i]
            if self.samples > 1:
                self.absolute_error[i] += abs(delta)
            self.mean[i] += delta / self.samples
            self.m2[i] += delta * (value - self.mean[i])
        self.changes += int(changed)
        self.failures += int(not changed)

    @property
    def confidence(self):
        return self.samples / (self.samples + 5.)

    def snapshot(self):
        return {"samples": self.samples, "mean": list(self.mean),
                "standard_deviation": [sqrt(max(0., v)/max(1,self.samples-1)) for v in self.m2],
                "mean_absolute_prediction_error": [v/max(1,self.samples-1) for v in self.absolute_error],
                "confidence_weight": self.confidence,
                "observed_changes": self.changes, "no_observed_change": self.failures}


@dataclass
class ReflectionSession(ResponseSession):
    last_reflection: dict = field(default_factory=dict)

    def snapshot(self):
        return super().snapshot() | {"last_reflection": self.last_reflection}


class ReflectionLearner(HomeLearner):
    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = ReflectionSession()
        self.outcomes = {}
        self.rest_evidence = {}
        self.self_state = {}
        self.last_checked_prediction = {}
        self.reflection_counts = Counter()

    @staticmethod
    def context(view, action):
        if action < 4:
            return ("movement", bool(view.walls & (1 << action)),
                    int(view.injury >= .15), int(view.injury >= .40), bool(view.held_cue))
        return (*personal_context(view), int(view.injury >= .15),
                int(view.energy <= TIRED_ENERGY), bool(view.noticed_threat))

    def record_experience(self, before, action, after, effects=()):
        super().record_experience(before, action, after, effects)
        if not isinstance(before, ReflectionPerception) or not before.awake or after.tick != before.tick+1:
            return
        self.self_state = {"tick": after.tick, "position": list(after.position),
                           "needs": list(after.needs), "energy": after.energy,
                           "health": after.health, "injury": after.injury,
                           "held_cue": after.held_cue, "awake": after.awake,
                           "perceived_companion": (list(after.companion_position)
                                                   if after.companion_position is not None else None)}
        if after.micro_path or after.injury > before.injury+1e-8:
            self.reflection_counts["confounded_outcomes"] += 1
            return
        values = (*[old-new for old,new in zip(before.needs,after.needs)],
                  after.energy-before.energy, after.health-before.health)
        if action < 4:
            changed = after.position == neighbor(before.position, action)
        elif action in (4,5,REST):
            changed = values[action-4] > .005 or action == REST and values[3] > .005
            if before.needs[action-4] < .05 and action != REST:
                return
        else:
            changed = (personal_context(before) != personal_context(after)
                       or before.held_id != after.held_id or before.selected_id != after.selected_id
                       or before.local_objects != after.local_objects or bool(effects))
        context = self.context(before, action)
        sample = self.outcomes.setdefault((context,action), Evidence())
        if sample.samples:
            self.reflection_counts["checked_predictions"] += 1
            self.last_checked_prediction = {"tick":after.tick,"action":self.action_names[action],
                "context":list(context),"prior_samples":sample.samples,"expected":list(sample.mean),
                "observed":list(values),"absolute_error":[abs(v-m) for v,m in zip(values,sample.mean)],
                "observed_change":changed}
            self.reflection_counts["unexpected_changes"] += int(
                (sample.changes > sample.samples/2) != changed)
        sample.add(values, changed)
        self.reflection_counts["observed_actions"] += 1
        if action == REST and before.position == after.position and after.resting_on is not None:
            surface = "surface:"+after.resting_on
            phase = "sleep" if not after.awake else "awake"
            self.rest_evidence.setdefault((surface,phase), Evidence()).add(values, changed)

    def recovery(self, cue, phase):
        evidence = self.rest_evidence.get((cue,phase))
        if phase == "sleep" and (evidence is None or evidence.samples < 3):
            evidence = self.rest_evidence.get((cue,"awake"))
        if evidence is None or evidence.samples < 3 or evidence.mean[3] <= .001:
            return None
        deviation = sqrt(max(0.,evidence.m2[3])/max(1,evidence.samples-1))
        return max(.001, evidence.mean[3]-.5*deviation/sqrt(evidence.samples))

    def rest_options(self, view, session):
        phase = "sleep" if view.energy <= TIRED_ENERGY else "awake"
        paths = session.paths(view)
        origin = view.position
        protected = {cell:s for cell,s,*_ in view.protection}
        danger = dict(view.dangers)
        occupied = set(view.occupied_surfaces)
        candidates = {(cell,cue) for cell,cue in view.sites
                      if cue.startswith("surface:") and cell in paths and (cell,cue) not in occupied}
        candidates = {(cell,cue) for cell,cue in candidates if cell != origin}
        candidates.add((origin,view.surface_cue))
        furniture = {cell for cell,cue in view.sites if cue.startswith("surface:")}
        ground = [cell for cell in session.visits if cell in paths and cell not in furniture and cell != origin]
        candidates.update((cell,"surface:ground") for cell in sorted(ground,key=lambda c:(paths[c][0],c))[:3])
        target = .80 if phase == "sleep" else .62
        deficit = max(.05,target-view.energy)
        move_samples = [self.outcomes.get((self.context(view,a),a)) for a in range(4) if not view.walls & (1<<a)]
        move_samples = [e for e in move_samples if e is not None and e.samples >= 3]
        move_cost = max(0.,-sum(e.mean[3] for e in move_samples)/len(move_samples)) if move_samples else .01
        options = []
        for cell,cue in sorted(candidates):
            rate = self.recovery(cue,phase)
            if rate is None:
                continue
            cost,route = paths[cell]
            travel = session.travel_ticks(view,route)
            if travel > 18 or not self.safe_route(view,route):
                continue
            energy_cost = move_cost*travel
            if route and view.energy-energy_cost <= .07:
                continue
            time = (deficit+energy_cost)/rate
            future = self.forecast(view.needs,travel+time)
            if max(future[:2]) >= .86:
                continue
            exposure = session.route_exposure(view,route)
            risk = max(0.,danger.get(cell,0.))*(1.-protected.get(cell,0.))
            score = travel+time+2.*cost+time*.40*risk+8.*exposure
            goal = Goal(cell,cue,REST,"reflective_rest")
            if goal not in session.cooldowns:
                options.append((score,goal,route,rate,travel))
        return sorted(options,key=lambda item:(item[0],item[1].cell,item[1].cue))

    def reflective_rest(self, view, session):
        if (not view.awake or view.elevated or view.noticed_threat is not None
                or view.fear >= CAUTION_THRESHOLD or view.energy <= .05
                or view.needs[2] < .45 or max(view.needs[:2]) >= .65
                or view.needs[2] < max(view.needs[:2])-.08):
            return None
        options = self.rest_options(view,session)
        current = next((o for o in options if o[1].cell == view.position),None)
        if current is None or len(options) < 2:
            return None
        best = options[0]
        if best[1].cell != view.position and best[0]+2. >= current[0]:
            return None
        if best[1].cell == view.position and best[0]+2. >= options[1][0]:
            return None
        session.last_reflection = {"tick":view.tick,"kind":"rest_comparison",
            "current":{"cue":current[1].cue,"estimated_cost":current[0],"observed_energy_gain":current[3]},
            "chosen":{"cue":best[1].cue,"cell":list(best[1].cell),
                      "estimated_cost":best[0],"observed_energy_gain":best[3],
                      "travel_ticks":best[4]},
            "reason":"lower predicted recovery and travel cost under observed conditions"}
        return best[1],best[2]

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        prior = session.goal
        action = super().planning_action(state,view,session=session,training=training,rng=rng)
        if (isinstance(view,ReflectionPerception) and isinstance(session,ReflectionSession)
                and self.drives.survival > 0 and session.pending_sequence is None
                and view.awake and not view.elevated and view.noticed_threat is None
                and view.fear < CAUTION_THRESHOLD and view.energy > .05
                and max(view.needs[:2]) < .65 and view.needs[2] >= .45
                and view.needs[2] >= max(view.needs[:2])-.08
                and action not in (4,5)):
            committed = prior is not None and prior.mode == "reflective_rest"
            intent = action == REST or session.last_decision_mode in ("forecast_sleep","protected_recovery")
            if committed and prior.cell == view.position and prior.cue == view.surface_cue:
                return self.select(session,prior,(),"reflective_rest_arrival")
            if intent or committed:
                choice = self.reflective_rest(view,session)
                if choice and (choice[1] or action != REST):
                    return self.select(session,*choice,"reflective_rest")
        if (not isinstance(view,ReflectionPerception) or not isinstance(session,ReflectionSession)
                or not training or not view.awake or view.elevated or view.noticed_threat is not None
                or view.fear >= CAUTION_THRESHOLD or max(view.needs) >= .55
                or session.last_decision_mode not in ("free","probe","sequence_reconsideration")
                or session.pending_sequence is not None or not self.drives.curiosity
                or action not in LOCAL_ACTIONS or action in (4,5)):
            return action
        evidence = self.outcomes.get((self.context(view,action),action))
        if evidence is None or evidence.samples < 4 or evidence.changes/evidence.samples > .25:
            return action
        candidates = []
        weights = self.action_weights(state)
        for candidate in LOCAL_ACTIONS:
            if candidate not in PROBE_ACTIONS or candidate in (4,5,action) or session.blocked(view,candidate):
                continue
            other = self.outcomes.get((self.context(view,candidate),candidate))
            uncertainty = 1./sqrt(1.+(other.samples if other else 0))
            if other and other.mean[4] < -.005:
                continue
            if other and other.samples >= 4 and other.changes/other.samples <= .25:
                continue
            candidates.append((weights[candidate]*uncertainty,candidate))
        if candidates:
            _,selected = max(candidates)
            session.last_reflection = {"tick":view.tick,"kind":"experiment_reassessment",
                "rejected_action":self.action_names[action],"samples":evidence.samples,
                "observed_changes":evidence.changes,"chosen_action":self.action_names[selected],
                "reason":"repeatedly unchanged context; alternative has less evidence"}
            session.stats["reflection_reconsidered_experiments"] += 1
            session.goal,session.route,session.planned_action = None,(),None
            session.last_decision_mode = "reflective_experiment"
            return selected
        return action

    def context_hypotheses(self):
        groups = {}
        for (context,action),evidence in self.outcomes.items():
            if evidence.samples < 5:
                continue
            names = (("kind","wall","injury_15","injury_40","carrying") if action < 4 else
                     ("held","food_here","water_reachable","elevated","selected","surface","injury_15","tired","threat"))
            for i,name in enumerate(names):
                if name == "kind":
                    continue
                groups.setdefault((action,i,name,context[:i]+context[i+1:]),[]).append((context[i],evidence))
        contrasts = []
        for (action,_,name,context),items in groups.items():
            if len(items) < 2:
                continue
            low,high = min(items,key=lambda p:p[1].changes/p[1].samples),max(items,key=lambda p:p[1].changes/p[1].samples)
            difference = high[1].changes/high[1].samples-low[1].changes/low[1].samples
            if difference < .20 or low[0] == high[0]:
                continue
            score = difference*min(low[1].confidence,high[1].confidence)
            contrasts.append((score,{"action":self.action_names[action],"varied_observation":name,
                "other_context":list(context),"lower":{"value":low[0],"samples":low[1].samples,
                "change_frequency":low[1].changes/low[1].samples},
                "higher":{"value":high[0],"samples":high[1].samples,
                "change_frequency":high[1].changes/high[1].samples},
                "status":"observed association, not established cause"}))
        return [row for _,row in sorted(contrasts,key=lambda item:item[0],reverse=True)[:20]]

    def reflection_stats(self):
        return {"identity":self.name,"self_state":dict(self.self_state),
                "evidence_dimensions":["hunger_relief","thirst_relief","fatigue_relief","energy_gain","health_gain"],
                "counters":dict(self.reflection_counts),
                "context_action_count":len(self.outcomes),
                "context_hypotheses":self.context_hypotheses(),
                "rest_evidence":[{"surface":cue,"phase":phase,**ev.snapshot()}
                                 for (cue,phase),ev in sorted(self.rest_evidence.items())],
                "last_checked_prediction":dict(self.last_checked_prediction),
                "last_decision":dict(self.session.last_reflection)}

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v28-reflection",
            "reflection":self.reflection_stats() | {
                "context_action_evidence":[{"context":list(ctx),"action":self.action_names[a],**ev.snapshot()}
                                           for (ctx,a),ev in sorted(self.outcomes.items(),key=lambda x:repr(x[0]))]}}
