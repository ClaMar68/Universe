from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
from math import hypot

from .affect_trial import AffectHabitat, AffectLearner, AffectSession, clamp
from .community_trial import GATHER
from .discovery import WATCH_PEER
from .fear_trial import CAUTION_THRESHOLD
from .experiment import FRUIT, NUT, LOOSE_FOOD
from .fauna import MEAT
from .learning import ORIENT, SIGNAL
from .planning import Goal, neighbor
from .reflection_trial import ReflectionPerception
from .rest_trial import REST, TIRED_ENERGY
from .sequence_trial import public_context
from .water_trial import DIP

SHOW_ACTIONS = (4, 5, GATHER, DIP)


@dataclass(frozen=True)
class SocialPerception(ReflectionPerception):
    heard_signal: bool
    peer_attentive: bool
    attachment_need: float


class SocialHabitat(AffectHabitat):
    revision = "31"

    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.last_signal = [-1, -1]
        self.group_observations = Counter()
        self.separation_ticks = 0

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        visible = view.companion_position is not None
        peer = 1-index
        return SocialPerception(**vars(view),
            heard_signal=bool(view.awake and self.last_signal[peer] == self.ticks
                              and self.contact(index)[2] != 4),
            peer_attentive=bool(visible and not self.bodies[peer].sleeping
                                and self.detailed_peer_visible(peer)),
            attachment_need=self.bodies[index].attachment_need)

    def step(self, actions):
        tick = self.ticks
        result = super().step(actions)
        if self.ticks == tick:
            return result
        self.last_signal = [self.ticks if a == SIGNAL and b.alive and b.signaling else -1
                            for a,b in zip(actions,self.bodies)]
        a,b = self.bodies
        if a.alive and b.alive:
            d = hypot(a.position[0]-b.position[0], a.position[1]-b.position[1])
            counts = self.group_observations
            counts["both_alive_ticks"] += 1
            counts["distance_sum_cells"] += d
            counts["same_shelter_ticks"] += int(a.position in self.shelter and b.position in self.shelter)
            if d <= 2:
                counts["near_ticks"] += 1
                counts["reunions_after_separation"] += int(self.separation_ticks >= 6)
                self.separation_ticks = 0
            else:
                self.separation_ticks += 1
                counts["longest_separation_ticks"] = max(counts["longest_separation_ticks"],self.separation_ticks)
        return result

    def contact_summary(self):
        counts = dict(self.group_observations)
        ticks = counts.get("both_alive_ticks",0)
        counts["mean_distance_cells"] = counts.get("distance_sum_cells",0)/max(1,ticks)
        return super().contact_summary() | {"social_group_observer":counts}


@dataclass
class SocialSession(AffectSession):
    movement_samples: int = 0
    movement_cost: float = 0.
    stationary_samples: int = 0
    stationary_cost: float = 0.
    recovery_samples: dict = field(default_factory=dict)
    health_samples: dict = field(default_factory=dict)
    own_skills: Counter = field(default_factory=Counter)
    peer_skills: Counter = field(default_factory=Counter)
    shown_contexts: dict = field(default_factory=dict)
    demonstration: tuple | None = None
    attending_until: int = -1
    next_social_at: int = 0
    last_social_witness: int = -1
    invitation_witness: tuple | None = None
    last_social_event: dict = field(default_factory=dict)
    last_peer_position: tuple | None = None
    last_peer_tick: int = -1
    next_reunion_at: int = 0
    reunion_target: tuple | None = None

    @staticmethod
    def successful(before, action, after):
        if action in (4,5):
            return before.needs[action-4]-after.needs[action-4] > .005
        if action == GATHER:
            return after.carrying_food > before.carrying_food
        if action == DIP:
            return before.held_id is not None and before.held_id == after.held_id and after.held_water > before.held_water
        return False

    def perceive(self, view):
        super().perceive(view)
        if not isinstance(view,SocialPerception) or not view.awake:
            return
        if view.companion_position is not None:
            self.last_peer_position = view.companion_position
            self.last_peer_tick = view.tick
        sample = view.witnessed_transition
        if sample is not None and sample.tick == view.tick and sample.tick > self.last_social_witness:
            self.last_social_witness = sample.tick
            self.peer_skills[(sample.action,sample.before)] += 1
            if view.tick <= self.attending_until:
                self.stats["social_invited_observations"] += 1
                self.invitation_witness = (sample.action,sample.before,view.tick)
                self.last_social_event = {"tick":view.tick,"kind":"observed_after_signal","action":sample.action}
                self.attending_until = -1

    def transition(self, before, action, after):
        if isinstance(before,SocialPerception) and isinstance(after,SocialPerception) and before.awake and after.tick == before.tick+1:
            clean = not after.micro_path and after.injury <= before.injury+1e-8
            if clean:
                loss = max(0.,before.energy-after.energy)
                if action < 4 and after.position == neighbor(before.position,action):
                    self.movement_samples += 1
                    self.movement_cost += (loss-self.movement_cost)/self.movement_samples
                elif action >= 4 and action != REST and before.position == after.position:
                    self.stationary_samples += 1
                    self.stationary_cost += (loss-self.stationary_cost)/self.stationary_samples
                if action == REST and after.resting_on is not None:
                    gain = after.energy-before.energy
                    if gain > .001:
                        key = ("surface:"+after.resting_on,not after.awake)
                        n,total = self.recovery_samples.get(key,(0,0.))
                        self.recovery_samples[key] = (n+1,total+gain)
                dominant = max(range(3),key=lambda i:after.needs[i])
                band = min(9,int(after.needs[dominant]*10))
                key = dominant,band
                n,total = self.health_samples.get(key,(0,0.))
                self.health_samples[key] = (n+1,total+max(0.,before.health-after.health))
                success = action in SHOW_ACTIONS and before.position == after.position and self.successful(before,action,after)
                if success:
                    key = action,public_context(before)
                    self.own_skills[key] += 1
                    if self.invitation_witness is not None:
                        a,ctx,tick = self.invitation_witness
                        if key == (a,ctx) and 0 <= before.tick-tick <= 144:
                            self.stats["social_observed_then_reproduced"] += 1
                            self.invitation_witness = None
                    if self.last_decision_mode == "social_demonstrate":
                        self.stats["social_successful_demonstrations"] += 1
                        self.stats["social_demonstrated_to_attentive_peer"] += int(before.peer_attentive and after.peer_attentive)
                        self.last_social_event = {"tick":after.tick,"kind":"performed_known_action","action":action,
                                                  "peer_attentive_before_and_after":before.peer_attentive and after.peer_attentive}
            if self.last_decision_mode == "social_demonstrate" and (not clean or not self.successful(before,action,after)):
                self.stats["social_failed_demonstrations"] += 1
        super().transition(before,action,after)

    def rest_gain(self,cue,sleep):
        n,total = self.recovery_samples.get((cue,sleep),(0,0.))
        if n < 3 and sleep:
            n,total = self.recovery_samples.get((cue,False),(0,0.))
        return total/n if n >= 3 else 0.

    def health_loss(self,needs):
        i = max(range(3),key=lambda j:needs[j])
        band = min(9,int(needs[i]*10))
        n,total = self.health_samples.get((i,band),(0,0.))
        return total/n if n else 0.

    def social_snapshot(self):
        return {"counters":{k:v for k,v in self.stats.items() if k.startswith(("social_","body_"))},
                "own_successful_skills":[{"action":a,"context":list(c),"samples":n} for (a,c),n in self.own_skills.items()],
                "observed_peer_skills":[{"action":a,"context":list(c),"samples":n} for (a,c),n in self.peer_skills.items()],
                "movement_energy_cost":self.movement_cost,"movement_samples":self.movement_samples,
                "stationary_energy_cost":self.stationary_cost,"stationary_samples":self.stationary_samples,
                "observed_rest_gain":[{"surface":cue,"sleep":sleep,"samples":n,"mean":total/n}
                                      for (cue,sleep),(n,total) in sorted(self.recovery_samples.items())],
                "observed_health_loss":[{"dominant_need":i,"need_band":band,"samples":n,"mean":total/n}
                                        for (i,band),(n,total) in sorted(self.health_samples.items())],
                "last_social_event":dict(self.last_social_event),
                "last_body_comparison":deepcopy(self.last_comparison)}

    def snapshot(self):
        return super().snapshot() | {"social_v31":self.social_snapshot()}


class SocialLearner(AffectLearner):
    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session = SocialSession()

    def compare_consequences(self,state,view,session):
        if min(self.rate_samples) < 6:
            return None
        horizon = 24
        paths = session.paths(view)
        current_risk = session.perceived_risk(view,view.position)
        candidates = []

        def option(goal,route,kind):
            travel = session.travel_ticks(view,route)
            if travel >= horizon or not self.safe_route(view,route):
                return
            needs = list(self.forecast(view.needs,horizon))
            extra_cost = max(0.,session.movement_cost-session.stationary_cost)*travel
            needs[2] = clamp(needs[2]+extra_cost)
            energy = 1.-needs[2]
            if kind == "need":
                i = goal.action-4
                needs[i] = clamp(needs[i]-session.mean_relief(i))
            else:
                gain = session.rest_gain(goal.cue,view.energy <= TIRED_ENERGY)
                duration = max(0.,min(horizon-travel,(.80-max(0.,energy))/max(.001,gain))) if gain else 0.
                needs[2] = clamp(needs[2]-(gain+self.rates[2])*duration)
                energy = 1.-needs[2]
            exposure = session.route_exposure(view,route)
            n = horizon-travel
            risk = (exposure*travel+session.perceived_risk(view,goal.cell)*n)/horizon
            expected_loss = min(1.,risk*session.injury_cost*horizon/10.)
            need_loss = min(1.,session.health_loss(tuple(needs))*horizon)
            strain = sum(w*(v*v+3.*max(0.,v-.70)**2) for w,v in zip((.85,1.,1.),needs))
            score = strain+2.5*(expected_loss+need_loss)+1.2*max(0.,.30-energy)**2+.006*travel+.10*risk
            candidates.append(({"kind":kind,"target":list(goal.cell),"expected_needs":needs,"expected_energy":clamp(energy),
                                "route_ticks":travel,"risk_index":risk,"estimated_health_loss":expected_loss,
                                "estimated_need_health_loss":need_loss,"score":score},goal,route))

        current_cue = "surface:ground" if (view.position,view.surface_cue) in view.occupied_surfaces else view.surface_cue
        option(Goal(view.position,current_cue,REST,"body_wait"),(),"wait")
        if not candidates:
            return None
        wait = candidates[0]
        for need in range(2):
            if view.needs[need] < .20 or session.mean_relief(need) <= 0.:
                continue
            choice = self.choose_goal(state,view,session,False,(need+4,))
            if choice:
                _,goal,route = choice
                if goal.action == need+4 and (route or not session.blocked(view,goal.action)):
                    option(goal,route,"need")
        occupied = set(view.occupied_surfaces)
        sites = {(c,cue) for c,cue in view.sites if cue.startswith("surface:") and (c,cue) not in occupied}
        for cell,(_,route) in sorted(paths.items(),key=lambda p:(p[1][0],p[0]))[:24]:
            if cell == view.position:
                continue
            surfaces = [cue for c,cue in sites if c == cell]
            cue = sorted(surfaces)[0] if surfaces else "surface:ground"
            gain = session.rest_gain(cue,view.energy<=TIRED_ENERGY)
            safer = session.security_at(cell)>=.20 and session.perceived_risk(view,cell)<current_risk-.08
            if not (safer or (gain>0 and view.needs[2]>=.40 and surfaces)):
                continue
            goal = Goal(cell,cue,REST,"body_rest")
            if goal not in session.cooldowns:
                option(goal,route,"rest" if gain>0 else "refuge")
        if len(candidates)<2 and not session.rest_gain(current_cue,view.energy<=TIRED_ENERGY):
            return None
        best = min(candidates,key=lambda x:(x[0]["score"],x[0]["kind"],x[1].cell))
        session.last_comparison = {"tick":view.tick,"horizon_ticks":horizon,"alternatives":[o[0] for o in candidates],
                                   "preferred":best[0],"wait":wait[0],"applied":False}
        session.stats["body_comparisons"] += 1
        if best is wait:
            if view.needs[2] < .40 or max(view.needs[:2]) >= .76 or not session.rest_gain(current_cue,view.energy<=TIRED_ENERGY):
                return None
        elif wait[0]["score"]-best[0]["score"] < .025:
            return None
        session.last_comparison["applied"] = True
        session.stats["body_selected_"+best[0]["kind"]] += 1
        return best[1],best[2],"affect_"+("refuge" if best[0]["kind"] == "rest" else best[0]["kind"])

    def showable(self,view,session):
        context = public_context(view)
        possible = {4: view.needs[0]>=.25 and (view.loose_here or any(view.held_cue.startswith(f"held:{kind}:") and view.held_cue.endswith(":present") for kind in (FRUIT,NUT,LOOSE_FOOD,MEAT))),
                    5: view.needs[1]>=.25 and (view.source_reachable or view.held_water > 0),
                    GATHER: view.loose_here and not view.held_cue,
                    DIP: view.source_reachable and view.held_vessel is not None and view.held_water == 0}
        return [a for a in SHOW_ACTIONS if possible[a] and session.own_skills[(a,context)]>0
                and not session.blocked(view,a) and session.shown_contexts.get((a,context),-1)<=view.tick]

    def social_choice(self,state,view,session,rng):
        if (not view.awake or view.elevated or view.noticed_threat is not None or view.fear>=CAUTION_THRESHOLD
                or view.energy<=.25 or max(view.needs)>=.68 or session.pending_sequence is not None
                or session.food_trip is not None or session.trip is not None):
            if session.demonstration is not None:
                session.stats["social_interrupted_invitations"] += 1
            session.demonstration = None
            session.attending_until = -1
            return None
        if session.demonstration is not None:
            action,context,expiry = session.demonstration
            if view.tick <= expiry and view.companion_position is not None and context == public_context(view) and action in self.showable(view,session):
                if view.peer_attentive:
                    session.demonstration = None
                    session.shown_contexts[(action,context)] = view.tick+144
                    session.stats["social_demonstration_attempts"] += 1
                    return action,"social_demonstrate"
                return REST,"social_wait_attention"
            session.demonstration = None
            session.stats["social_unanswered_invitations"] += 1
        if view.heard_signal and view.tick >= session.next_social_at and rng.random() < min(.95,.25*self.drives.curiosity+.60*self.drives.attachment+.25*view.attachment_need):
            session.attending_until = view.tick+4
            session.next_social_at = view.tick+8
            session.stats["social_accepted_signals"] += 1
            return (WATCH_PEER if view.companion_position is not None else ORIENT),"social_attend"
        if view.tick<=session.attending_until and view.companion_position is not None:
            return WATCH_PEER,"social_attend"
        if view.tick < session.next_social_at or view.companion_position is None:
            return None
        actions = self.showable(view,session)
        if actions and rng.random() < min(.85, self.drives.attachment*(.30+.50*view.attachment_need)+.25*self.drives.curiosity):
            context = public_context(view)
            action = min(actions,key=lambda a:(session.peer_skills[(a,context)],-session.own_skills[(a,context)],a))
            session.demonstration = action,context,view.tick+3
            session.next_social_at = view.tick+24
            session.stats["social_invitations"] += 1
            return SIGNAL,"social_invite"
        return None

    def reunion_choice(self,view,session,rng):
        if (not view.awake or view.elevated or view.noticed_threat is not None or view.fear>=CAUTION_THRESHOLD
                or view.energy<=.45 or max(view.needs)>=.55 or session.trip or session.food_trip
                or session.pending_sequence or view.companion_position is not None
                or session.last_peer_position is None or view.tick-session.last_peer_tick>28
                or self.drives.attachment<=0):
            session.reunion_target = None
            return None
        cell = session.last_peer_position
        continuing = session.reunion_target == cell
        if cell == view.position:
            session.reunion_target = None
            return None
        if not continuing and (view.tick<session.next_reunion_at or rng.random() >= .35*self.drives.attachment*view.attachment_need):
            return None
        session.next_reunion_at = view.tick+8
        paths = session.paths(view)
        if cell not in paths:
            session.reunion_target = None
            return None
        _,route = paths[cell]
        if (not route or len(route)>6 or not self.safe_route(view,route)
                or session.route_exposure(view,route)>.30 or max(self.forecast(view.needs,session.travel_ticks(view,route)+4))>=.65):
            session.reunion_target = None
            return None
        session.reunion_target = cell
        session.stats["social_reunion_searches"] += int(not continuing)
        return Goal(cell,"last_seen_companion",WATCH_PEER,"social_reunion"),route

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session = self.session if session is None else session
        if isinstance(view,SocialPerception) and isinstance(session,SocialSession):
            session.perceive(view)
            calm = (view.awake and not view.elevated and view.energy>.10 and view.noticed_threat is None
                    and view.fear<CAUTION_THRESHOLD and session.pending_sequence is None)
            rr = self.rng if rng is None else rng
            choice = self.social_choice(state,view,session,rr)
            if choice:
                action,mode = choice
                return self.select(session,Goal(view.position,"peer_attention",action,mode),(),mode)
            if calm and self.drives.survival>0 and view.needs[2]>=.40 and view.tick>=session.next_comparison_at:
                session.next_comparison_at = view.tick+4
                choice = self.compare_consequences(state,view,session)
                if choice:
                    session.demonstration = None
                    session.attending_until = -1
                    return self.select(session,*choice)
            reunion = self.reunion_choice(view,session,rr)
            if reunion:
                return self.select(session,*reunion,"social_reunion")
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v31-social","social_v31":self.session.social_snapshot()}
