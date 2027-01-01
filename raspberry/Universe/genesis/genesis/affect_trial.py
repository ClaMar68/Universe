from collections import Counter
from dataclasses import dataclass, field, replace

from .community_trial import GATHER
from .experiment import DROP
from .fear_trial import CAUTION_THRESHOLD
from .planning import Goal, neighbor
from .reflection_trial import ReflectionPerception
from .rest_trial import REST
from .strategy_trial import StrategyHabitat, StrategyLearner, StrategySession


def clamp(value):
    return min(1., max(0., value))


class AffectHabitat(StrategyHabitat):
    revision = "30"
    regrow_table_supply = False


@dataclass
class AffectSession(StrategySession):
    exposure: dict = field(default_factory=dict)
    contexts: dict = field(default_factory=dict)
    social_contexts: dict = field(default_factory=dict)
    last_sample: dict = field(default_factory=dict)
    geometry: dict = field(default_factory=dict)
    anticipated: float = 0.
    safety: float = 0.
    relief: float = 0.
    acute: float = 0.
    affect_tick: int = -1
    perceived_position: tuple | None = None
    peak_anticipated: float = 0.
    peak_safety: float = 0.
    injury_samples: int = 0
    injury_cost: float = 0.
    consumption: dict = field(default_factory=dict)
    last_comparison: dict = field(default_factory=dict)
    food_trip: dict | None = None
    next_food_at: int = 0
    next_comparison_at: int = 0

    def context_at(self, cell):
        return min(2, int(3*self.geometry.get(cell, 0.)))

    def evidence_at(self, cell):
        return self.exposure.get(cell, Counter())

    def risk(self, cell, tick):
        base = super().risk(cell,tick)
        local = self.evidence_at(cell)
        context = self.contexts.get(self.context_at(cell), Counter())
        seen = local["danger"]+local["calm"]
        learned = local["danger"]/(seen+3.)
        context_risk = context["danger"]/(context["danger"]+context["calm"]+6.)
        calm_credit = .55*local["calm"]/(local["calm"]+local["danger"]+6.)
        return clamp(max(base*(1.-calm_credit), learned, .45*context_risk))

    def security_at(self, cell):
        local = self.evidence_at(cell)
        context = self.contexts.get(self.context_at(cell), Counter())
        confidence = local["calm"]/(local["calm"]+2.*local["danger"]+5.)
        general = context["calm"]/(context["calm"]+2.*context["danger"]+12.)
        return clamp(.70*confidence+.30*general)

    def social_safety_adjustment(self, view):
        if view.companion_position is None:
            return 0.
        band = self.context_at(view.position)
        together = self.social_contexts.get((band,True),Counter())
        alone = self.social_contexts.get((band,False),Counter())
        n = together["calm"]+together["danger"]
        m = alone["calm"]+alone["danger"]
        if min(n,m) < 3:
            return 0.
        return .25*min(n,m)/(min(n,m)+6.)*(together["calm"]/n-alone["calm"]/m)

    def perceived_risk(self, view, cell):
        observed = dict(view.dangers).get(cell,0.)
        physical = next((p for c,_,p,*_ in view.protection if c == cell),0.)
        return clamp(max(self.risk(cell,view.tick),.35*observed)*(1.-.75*physical))

    def perceive(self, view):
        super().perceive(view)
        if not isinstance(view,ReflectionPerception) or not view.awake or view.tick <= self.affect_tick:
            return
        elapsed = max(1,view.tick-self.affect_tick)
        self.affect_tick = view.tick
        self.geometry.update(view.cover_scores)
        self.perceived_position = view.position
        old = max(self.acute,self.anticipated)
        self.acute = view.fear
        self.safety = clamp(self.security_at(view.position)+self.social_safety_adjustment(view))
        local = self.perceived_risk(view,view.position)
        if view.noticed_threat is not None:
            local = max(local,.55*view.fear)
        target = clamp(local*(1.-.45*self.safety))
        retained = self.anticipated*(.965-.025*self.safety)**elapsed
        self.anticipated = clamp(max(retained,target))
        self.relief = max(0.,old-max(self.acute,self.anticipated))
        self.peak_anticipated = max(self.peak_anticipated,self.anticipated)
        self.peak_safety = max(self.peak_safety,self.safety)
        if self.anticipated >= .20 and view.noticed_threat is None:
            self.stats["affect_anticipation_without_contact_ticks"] += 1
        if self.relief > .015:
            self.stats["affect_relief_observations"] += 1

    def finish_food(self,tick,reason):
        if self.food_trip is not None:
            self.stats["affect_food_trip_"+reason] += 1
        self.food_trip = None
        self.next_food_at = tick+12

    def transition(self,before,action,after):
        if isinstance(before,ReflectionPerception) and isinstance(after,ReflectionPerception) and before.awake and after.tick == before.tick+1:
            injured = after.injury > before.injury+1e-8
            direct = injured or after.noticed_threat is not None
            if after.awake or injured:
                cell = after.position
                self.geometry.update(after.cover_scores)
                if (injured or after.tick-self.last_sample.get(cell,-100) >= 8):
                    key = "danger" if direct else "calm"
                    self.exposure.setdefault(cell,Counter())[key] += 1
                    self.contexts.setdefault(self.context_at(cell),Counter())[key] += 1
                    self.social_contexts.setdefault((self.context_at(cell),after.companion_position is not None),Counter())[key] += 1
                    self.last_sample[cell] = after.tick
                    self.stats["affect_observed_"+key+"_samples"] += 1
                if injured:
                    loss = max(0.,before.health-after.health)
                    self.injury_samples += 1
                    self.injury_cost += (loss-self.injury_cost)/self.injury_samples
                if action in (4,5,REST) and not injured and not after.micro_path:
                    need = action-4
                    relief = before.needs[need]-after.needs[need]
                    if relief > .005:
                        count,total = self.consumption.get(need,(0,0.))
                        self.consumption[need] = (count+1,total+relief)
            if self.food_trip is not None and self.last_decision_mode == "affect_food":
                trip = self.food_trip
                if after.micro_path or injured:
                    self.finish_food(after.tick,"interrupted")
                elif action == DROP and before.carrying_food and not after.carrying_food:
                    actual = next((n for cell,n,_ in after.piles if cell == trip["cache"]),0)
                    previous = next((n for cell,n,_ in before.piles if cell == trip["cache"]),0)
                    observed = min(before.carrying_food,max(0,actual-previous))
                    if observed:
                        self.stats["affect_food_portions_confirmed"] += observed
                        self.finish_food(after.tick,"completed")
                    else:
                        self.finish_food(after.tick,"unconfirmed")
                elif (before.position != after.position or before.carrying_food != after.carrying_food):
                    trip["progress"] = after.tick
            if self.last_comparison.get("tick") == before.tick and self.last_comparison.get("applied"):
                self.last_comparison["observed_first_step"] = {
                    "position":list(after.position),"needs":list(after.needs),
                    "health_change":after.health-before.health,"injury_increased":injured,
                    "reflex_movement":bool(after.micro_path)}
                self.stats["affect_comparison_feedback"] += 1
        super().transition(before,action,after)

    def mean_relief(self,need):
        count,total = self.consumption.get(need,(0,0.))
        return total/count if count else 0.

    def affect_snapshot(self):
        return {"tick":self.affect_tick,"position":list(self.perceived_position) if self.perceived_position else None,
                "acute_fear":self.acute,"anticipated_fear":self.anticipated,"subjective_safety":self.safety,
                "relief":self.relief,"peak_anticipated_fear":self.peak_anticipated,"peak_safety":self.peak_safety,
                "observed_exposures":[{"cell":list(c),**dict(e)} for c,e in sorted(self.exposure.items())],
                "context_exposures":[{"enclosure_band":c,**dict(e)} for c,e in sorted(self.contexts.items())],
                "social_context_exposures":[{"enclosure_band":c,"companion_visible":p,**dict(e)} for (c,p),e in sorted(self.social_contexts.items())],
                "injury_samples":self.injury_samples,"observed_mean_health_loss":self.injury_cost,
                "observed_need_relief":[{"need":n,"samples":c,"mean":t/c} for n,(c,t) in sorted(self.consumption.items())],
                "last_comparison":dict(self.last_comparison),
                "food_trip":{k:list(v) if isinstance(v,tuple) else v for k,v in self.food_trip.items()} if self.food_trip else None,
                "counters":{k:v for k,v in self.stats.items() if k.startswith("affect_")}}

    def snapshot(self):
        return super().snapshot() | {"affect":self.affect_snapshot()}


class AffectLearner(StrategyLearner):
    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session = AffectSession()

    def compare_consequences(self,state,view,session):
        if not session.site_encounters or not session.injury_samples or max(self.rate_samples[:2]) < 6:
            return None
        paths = session.paths(view)
        current_risk = session.perceived_risk(view,view.position)
        horizon = 24
        weights = (.8,1.,.55)
        def option(goal,route,kind):
            travel = session.travel_ticks(view,route)
            duration = travel+1
            if duration > horizon or not self.safe_route(view,route):
                return None
            cell = goal.cell
            exposure = session.route_exposure(view,route)
            terminal_risk = session.perceived_risk(view,cell)
            risks = (exposure*travel+terminal_risk*(horizon-travel))/horizon
            needs = list(self.forecast(view.needs,horizon))
            if kind == "need":
                i = goal.action-4
                needs[i] = max(0.,needs[i]-session.mean_relief(i))
            health_risk = min(1.,risks*session.injury_cost*(horizon/10.))
            strain = sum(w*n*n for w,n in zip(weights,needs))
            score = strain+2.5*health_risk+.006*duration+.10*risks
            return {"kind":kind,"target":list(cell),"expected_needs":needs,"route_ticks":travel,
                    "risk_index":risks,"estimated_health_loss":health_risk,"score":score},goal,route
        wait = option(Goal(view.position,"wait",REST,"affect_wait"),(),"wait")
        if wait is None:
            return None
        candidates = [wait]
        for need in range(2):
            if view.needs[need] < .20 or session.mean_relief(need) <= 0. or self.rate_samples[need] < 6:
                continue
            choice = self.choose_goal(state,view,session,False,(need+4,))
            if choice is None:
                continue
            _,goal,route = choice
            if goal.action != need+4 or (not route and session.blocked(view,goal.action)):
                continue
            candidate = option(goal,route,"need")
            if candidate is not None:
                candidates.append(candidate)
        for cell,(cost,route) in sorted(paths.items(),key=lambda p:(p[1][0],p[0]))[:24]:
            if cell == view.position or session.security_at(cell) < .20 or session.perceived_risk(view,cell) >= current_risk-.08:
                continue
            goal = Goal(cell,"observed_safety",REST,"affect_refuge")
            if goal not in session.cooldowns:
                candidate = option(goal,route,"refuge")
                if candidate is not None:
                    candidates.append(candidate)
        if len(candidates) < 2:
            return None
        best = min(candidates,key=lambda x:(x[0]["score"],x[0]["kind"],x[1].cell))
        if max(view.needs) >= .78 and best[0]["kind"] == "wait":
            return None
        session.last_comparison = {"tick":view.tick,"horizon_ticks":horizon,
            "alternatives":[o[0] for o in candidates],"preferred":best[0],"wait":wait[0],"applied":False}
        session.stats["affect_counterfactual_comparisons"] += 1
        if best[0]["kind"] == "wait":
            if session.anticipated < .25 or session.safety < .28 or max(view.needs) > .62:
                return None
            session.next_comparison_at = view.tick+5
        elif wait[0]["score"]-best[0]["score"] < .035:
            return None
        session.last_comparison["applied"] = True
        session.stats["affect_selected_"+best[0]["kind"]] += 1
        return best[1],best[2],"affect_"+best[0]["kind"]

    def food_plan(self,state,view,session):
        if (not self.knows_storage_actions(state,view) or session.mean_relief(0) <= 0.
                or not session.site_encounters or self.rate_samples[0] < 6):
            return None
        horizon = self.planning_horizon(session,view)
        future,thirst,_ = self.forecast(view.needs,horizon)
        if future < .40 or (not view.carrying_food and thirst > future+.15):
            return None
        paths = session.paths(view)
        piles = {c:n for c,n,_ in view.piles if n}
        options = []
        for _,cache,strength in self.suitable_caches(view,session,paths):
            need = max(0.,future-.30-piles.get(cache,0)*session.mean_relief(0))
            if need < .12:
                continue
            back = session.paths(replace(view,position=cache))
            sources = [view.position] if view.carrying_food else [c for c in piles if c in paths and c != cache]
            for source in sources:
                if source not in back or source == cache:
                    continue
                if not view.carrying_food and state[23]:
                    continue
                _,route = paths[source]
                if not self.safe_route(view,route):
                    continue
                travel = session.travel_ticks(view,route)+session.travel_ticks(view,back[source][1])+2
                if travel > 45 or max(self.forecast(view.needs,travel)) > .76:
                    continue
                risk_reduction = session.perceived_risk(view,source)-session.perceived_risk(view,cache)
                if risk_reduction < .08:
                    continue
                benefit = min(need,session.mean_relief(0))+.55*risk_reduction
                score = benefit+.12*strength-.012*(paths[source][0]+back[source][0]+2)
                if score > .10:
                    options.append((score,cache,source,travel,need))
        if not options:
            return None
        score,cache,source,travel,need = max(options)
        return {"cache":cache,"source":source,"start":view.tick,"progress":view.tick,
                "expected_trip_ticks":travel,"estimated_unmet_need":need,"score":score}

    def continue_food(self,view,session):
        trip = session.food_trip
        if view.tick-trip["start"] > 80 or view.tick-trip["progress"] > 15:
            session.finish_food(view.tick,"expired")
            return None
        paths = session.paths(view)
        if view.carrying_food:
            cell,action = trip["cache"],DROP
        else:
            cell,action = trip["source"],GATHER
            if view.held_cue or not any(c == cell and n for c,n,_ in view.piles):
                session.finish_food(view.tick,"unavailable")
                return None
        if cell not in paths:
            session.finish_food(view.tick,"unreachable")
            return None
        _,route = paths[cell]
        if not self.safe_route(view,route) or (not route and session.blocked(view,action)):
            session.finish_food(view.tick,"blocked")
            return None
        return Goal(cell,"learned_food_transfer",action,"affect_food"),route

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session = self.session if session is None else session
        if isinstance(view,ReflectionPerception) and isinstance(session,AffectSession):
            session.perceive(view)
            calm = (view.awake and not view.elevated and view.energy > .10
                    and view.noticed_threat is None and view.fear < CAUTION_THRESHOLD
                    and session.pending_sequence is None and self.drives.survival > 0)
            if not calm or max(view.needs) >= .76:
                if session.food_trip:
                    session.finish_food(view.tick,"interrupted")
            elif session.trip is None:
                if max(view.needs) < .65 and session.food_trip is None and view.tick >= session.next_food_at:
                    session.food_trip = self.food_plan(state,view,session)
                    session.next_food_at = view.tick+12
                    if session.food_trip:
                        session.stats["affect_food_trip_started"] += 1
                if session.food_trip:
                    choice = self.continue_food(view,session)
                    if choice:
                        return self.select(session,*choice,"affect_food")
                continuing = session.goal is not None and session.last_decision_mode in ("affect_need","affect_refuge") and bool(session.route)
                if (continuing or view.tick >= session.next_comparison_at) and (session.anticipated >= .15 or max(view.needs[:2]) >= .45):
                    session.next_comparison_at = view.tick+4
                    choice = self.compare_consequences(state,view,session)
                    if choice:
                        goal,route,mode = choice
                        return self.select(session,goal,route,mode)
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def affect_stats(self):
        return self.session.affect_snapshot()

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v30-affect","affect":self.affect_stats()}
