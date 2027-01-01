from collections import Counter
from dataclasses import dataclass, field, replace
from heapq import heappop, heappush
from math import ceil, hypot

from .adaptation_trial import PROTECTION_THRESHOLD
from .experiment import DROP, FOCUS, TAKE
from .fear_trial import CAUTION_THRESHOLD, distance
from .planning import Goal, neighbor
from .reflection_trial import ReflectionHabitat, ReflectionLearner, ReflectionPerception, ReflectionSession
from .survival_trial import CELL_METRES
from .water_trial import DIP, VESSEL


class StrategyHabitat(ReflectionHabitat):
    revision = "29"
    extra_entrances = (((1,2),(1,1)),)
    bed_cell = (1,3)
    start_cells = ((3,3),(3,4))

    def __init__(self,seed,**kwargs):
        super().__init__(seed,**kwargs)
        for i,body in enumerate(self.bodies):
            body.position = self.start_cells[i]
            body.heading = self.bearing(body.position,self.table.cell)
        self.initial_lion_distances = [distance(b.position,self.lion.position)*CELL_METRES for b in self.bodies]
        self.closest_lion_distances = self.initial_lion_distances.copy()
        self.entrance_crossings = [Counter(),Counter()]

    def step(self,actions):
        before = tuple(b.position for b in self.bodies)
        alive = tuple(b.alive for b in self.bodies)
        result = super().step(actions)
        for i,body in enumerate(self.bodies):
            if not alive[i]:
                continue
            trace = (before[i],*self.micro_paths[i],body.position)
            for origin,destination in zip(trace,trace[1:]):
                for name,pair in zip(("east","north"),self.entrances()):
                    if (origin,destination) in (pair,pair[::-1]):
                        self.entrance_crossings[i][name] += 1
        return result

    def contact_summary(self):
        report = super().contact_summary()
        report["shelter_entrances"] = [[list(a),list(b)] for a,b in self.entrances()]
        report["strategy_trial"] = {
            "initial_human_cells":[list(c) for c in self.start_cells],
            "entrances":[{"side":name,"inside":list(a),"outside":list(b),
                          "width_m":2*self.door_half_width_cells*CELL_METRES}
                         for name,(a,b) in zip(("east","north"),self.entrances())],
            "individual_crossings":[dict(c) for c in self.entrance_crossings],
            "observed_entrances":[[[list(a),list(b)] for a,b in sorted(seen)]
                                  for seen in self.observed_entrances]}
        return report


@dataclass
class StrategySession(ReflectionSession):
    site_encounters: Counter = field(default_factory=Counter)
    site_last_seen: dict = field(default_factory=dict)
    site_injuries: Counter = field(default_factory=Counter)
    peer_visits: Counter = field(default_factory=Counter)
    strategy_observed_tick: int = -1
    next_strategy_at: int = -1
    trip: dict | None = None
    last_strategy: dict = field(default_factory=dict)
    path_cache: dict = field(default_factory=dict)
    cache_tick: int = -1

    def perceive(self,view):
        super().perceive(view)
        if not isinstance(view,ReflectionPerception) or not view.awake or view.tick <= self.strategy_observed_tick:
            return
        self.strategy_observed_tick = view.tick
        self.path_cache.clear()
        if view.noticed_threat is not None:
            site = view.noticed_threat
            if view.tick-self.site_last_seen.get(site,-1000) > 8:
                self.site_encounters[site] += 1
                self.stats["strategy_independent_threat_observations"] += 1
            self.site_last_seen[site] = view.tick
        if view.companion_position is not None:
            self.peer_visits[view.companion_position] += 1

    def risk(self,cell,tick):
        base = super().risk(cell,tick)
        local = 0.
        for point,weight in ((cell,1.),*((neighbor(cell,a),.55) for a in range(4))):
            count = self.site_encounters[point]
            injuries = self.site_injuries[point]
            if not (count or injuries):
                continue
            age = max(0,tick-self.site_last_seen.get(point,-10000))
            recent = max(0.,1.-age/72.) if count else 0.
            local = max(local,weight*min(1.,.55*count/(count+2.)+.40*recent
                                            +.45*injuries/(injuries+1.)))
        return min(1.,max(.65*base,local))

    def paths(self,view):
        if not isinstance(view,ReflectionPerception):
            return super().paths(view)
        if view.tick != self.cache_tick:
            self.cache_tick = view.tick
            self.path_cache.clear()
        key = (view.position,view.elevated,view.injury,view.dangers,view.protection)
        if key in self.path_cache:
            return self.path_cache[key]
        paths = {view.position:(0.,())}
        if view.elevated:
            return paths
        hazard = dict(view.dangers)
        protection = {cell:physical for cell,_,physical,_,_ in view.protection}
        delay = 1./max(.15,self.mobility(view))
        heap = [(0.,view.position)]
        risk_cache = {}
        while heap:
            cost,cell = heappop(heap)
            if cost != paths[cell][0]:
                continue
            route = paths[cell][1]
            arrival = view.tick+ceil((len(route)+1)*delay)
            for action in range(4):
                destination = neighbor(cell,action)
                edge = cell,destination
                if destination not in self.cells or edge in self.walls or edge in self.temporary_blocks:
                    continue
                rk = (destination,arrival)
                if rk not in risk_cache:
                    risk_cache[rk] = self.risk(destination,arrival)
                risk = risk_cache[rk]*(1.-.75*protection.get(destination,0.))
                new = cost+delay*(1.+.8*hazard.get(destination,0.)+4.*risk)+(0. if edge in self.traversed else .25)
                if destination not in paths or new < paths[destination][0]:
                    paths[destination] = new,route+(action,)
                    heappush(heap,(new,destination))
        self.path_cache[key] = paths
        return paths

    def finish_trip(self,tick,reason):
        if self.trip is not None:
            self.stats["strategy_trip_"+reason] += 1
        self.trip = None
        self.next_strategy_at = tick+6

    def transition(self,before,action,after):
        if isinstance(before,ReflectionPerception) and isinstance(after,ReflectionPerception):
            if after.injury > before.injury+1e-8 and not after.micro_path:
                self.site_injuries[after.position] += 1
            if self.trip is not None and self.last_decision_mode == "strategic_water":
                plan = self.trip
                if (action == DROP and before.position == after.position == plan["cache"]
                        and before.held_vessel == plan["vessel"] and before.held_water and after.held_vessel is None):
                    location = next(((cell,amount) for oid,cell,amount,broken in after.vessels
                                     if oid == plan["vessel"] and distance(cell,plan["cache"]) <= 1.5 and not broken),None)
                    deposited = location[1] if location is not None else 0
                    if deposited:
                        self.last_strategy["deposited_cell"] = list(location[0])
                        self.last_strategy["deposited_ml"] = min(before.held_water,deposited)
                        self.stats["strategy_water_deposits_ml"] += min(before.held_water,deposited)
                        self.finish_trip(after.tick,"completed")
                    else:
                        self.finish_trip(after.tick,"failed")
                elif (before.position != after.position or before.held_id != after.held_id
                      or before.held_water != after.held_water or before.selected_id != after.selected_id):
                    plan["progress"] = after.tick
        super().transition(before,action,after)

    def strategy_snapshot(self):
        return {"site_encounters":[{"cell":list(c),"episodes":n,"last_seen_tick":self.site_last_seen[c]}
                                  for c,n in sorted(self.site_encounters.items())],
                "injury_sites":[{"cell":list(c),"observed_increases":n} for c,n in sorted(self.site_injuries.items())],
                "peer_observations":[{"cell":list(c),"samples":n} for c,n in sorted(self.peer_visits.items())],
                "active_trip":{k:list(v) if isinstance(v,tuple) else v for k,v in self.trip.items()}
                              if self.trip is not None else None,
                "last_strategy":dict(self.last_strategy)}

    def snapshot(self):
        return super().snapshot() | {"strategy":self.strategy_snapshot()}


class StrategyLearner(ReflectionLearner):
    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session = StrategySession()
        self.water_relief_samples = 0
        self.water_relief_per_ml = 0.

    def record_experience(self,before,action,after,effects=()):
        super().record_experience(before,action,after,effects)
        if (action != 5 or not isinstance(before,ReflectionPerception) or before.source_reachable
                or not before.awake or after.micro_path or after.injury > before.injury+1e-8):
            return
        if before.held_vessel is not None and before.held_vessel == after.held_vessel:
            consumed = before.held_water-after.held_water
        elif before.selected_vessel is not None and before.selected_vessel == after.selected_vessel:
            consumed = before.selected_water-after.selected_water
        else:
            return
        relief = before.needs[1]-after.needs[1]
        if consumed > 0 and relief > .005:
            self.water_relief_samples += 1
            self.water_relief_per_ml += (relief/consumed-self.water_relief_per_ml)/self.water_relief_samples

    def planning_horizon(self,session,view):
        relevant = max((session.risk(cell,view.tick) for cell in view.source_sites),default=0.)
        return 72+int(108*relevant)

    def suitable_caches(self,view,session,paths):
        geometry = dict(view.cover_scores)
        protection = {c:(s,p) for c,s,p,*_ in view.protection}
        options = []
        for cell,(cost,route) in paths.items():
            confidence,physical = protection.get(cell,(0.,0.))
            inferred = .25*geometry.get(cell,0.) if session.visits[cell] and geometry.get(cell,0.) >= .75 else 0.
            strength = max(confidence,inferred)
            risk = session.risk(cell,view.tick)*(1.-physical)
            if strength < .18 or risk > .55 or not self.safe_route(view,route):
                continue
            options.append((strength-risk-.035*cost,cell,strength))
        return sorted(options,reverse=True)[:3]

    def water_target(self,view,session,cache,horizon):
        if self.rate_samples[1] < 6 or not self.water_relief_samples or self.water_relief_per_ml <= 0.:
            return 0.
        expected = max(0.,self.rates[1]*horizon+max(0.,view.needs[1]-.30))
        peer_factor = 1.+.5*min(1.,session.peer_visits[cache]/3.)
        return min(1500.,expected*peer_factor/self.water_relief_per_ml)

    def new_water_trip(self,state,view,session):
        if (not self.water_relief_samples or not self.knows("vessel_filled")
                or not self.knows("vessel_water_drunk")
                or not any(e[0] == DROP and e[4] == VESSEL and e[-1] == "released"
                           for e in self.experiences.keys() | self.demonstrations.keys())
                or max(view.needs) >= .65 or not view.source_sites):
            return None
        if view.held_vessel is None and state[23]:
            return None
        horizon = self.planning_horizon(session,view)
        if self.forecast(view.needs,horizon)[1] < .4:
            return None
        paths = session.paths(view)
        vessels = {oid:(cell,amount,broken) for oid,cell,amount,broken in view.vessels}
        options = []
        for _,cache,strength in self.suitable_caches(view,session,paths):
            stock_cells = {cache} | {c for c,s,*_ in view.protection if s >= PROTECTION_THRESHOLD and distance(c,cache) <= 2.}
            stock = sum(amount for cell,amount,broken in vessels.values() if cell in stock_cells and not broken)
            target = self.water_target(view,session,cache,horizon)
            missing = target-stock
            if missing < 150.:
                continue
            cache_paths = session.paths(replace(view,position=cache))
            sources = [c for c in view.source_sites if c in cache_paths]
            if view.source_reachable and view.position in cache_paths:
                sources = list(set(sources+[view.position]))
            if not sources:
                continue
            if view.held_vessel is not None:
                candidates = [(view.held_vessel,view.position,view.held_water)]
            else:
                candidates = [(oid,cell,amount) for oid,(cell,amount,broken) in vessels.items()
                              if not broken and cell in paths and not (cell in stock_cells and amount)]
            for oid,cell,amount in candidates:
                cost,route = paths[cell]
                if not self.safe_route(view,route):
                    continue
                if amount:
                    if cell not in cache_paths:
                        continue
                    source = None
                    trip_cost = cost+cache_paths[cell][0]+2.
                    ticks = session.travel_ticks(view,route)+session.travel_ticks(view,cache_paths[cell][1])+2
                else:
                    source_paths = paths if cell == view.position else session.paths(replace(view,position=cell))
                    available = [c for c in sources if c in source_paths]
                    if not available:
                        continue
                    source = min(available,key=lambda c:(source_paths[c][0]+cache_paths[c][0],c))
                    trip_cost = cost+source_paths[source][0]+cache_paths[source][0]+3.
                    ticks = (session.travel_ticks(view,route)+session.travel_ticks(view,source_paths[source][1])
                             +session.travel_ticks(view,cache_paths[source][1])+3)
                if ticks > 55 or max(self.forecast(view.needs,ticks)) >= .78:
                    continue
                benefit = min(1.,missing*self.water_relief_per_ml)
                score = benefit+strength-.025*trip_cost
                if score > .10:
                    options.append((score,cache,oid,source,stock,target,ticks))
        if not options:
            return None
        score,cache,oid,source,stock,target,ticks = max(options,key=lambda o:(o[0],o[1],-o[2]))
        return {"cache":cache,"vessel":oid,"source":source,"start":view.tick,"progress":view.tick,
                "initial_stock_ml":stock,"estimated_target_ml":target,"estimated_trip_ticks":ticks,
                "horizon_ticks":horizon,"score":score}

    def continue_water_trip(self,view,session):
        plan = session.trip
        if plan is None:
            return None
        if view.tick-plan["start"] > 100 or view.tick-plan["progress"] > 15:
            session.finish_trip(view.tick,"expired")
            return None
        oid,cache = plan["vessel"],plan["cache"]
        if view.held_vessel is not None:
            if view.held_vessel != oid:
                session.finish_trip(view.tick,"changed")
                return None
            if view.held_water:
                target,action = cache,DROP
            else:
                target,action = (view.position if view.source_reachable else plan["source"]),DIP
        else:
            info = next(((cell,amount,broken) for other,cell,amount,broken in view.vessels if other == oid),None)
            if info is None or info[2] or view.held_cue:
                session.finish_trip(view.tick,"unavailable")
                return None
            target = info[0]
            action = FOCUS if target == view.position and view.selected_vessel != oid else TAKE
        paths = session.paths(view)
        if target is None or target not in paths:
            session.finish_trip(view.tick,"unreachable")
            return None
        _,route = paths[target]
        if not self.safe_route(view,route):
            return None
        if not route and session.blocked(view,action):
            session.finish_trip(view.tick,"blocked")
            return None
        goal = Goal(target,"strategic_water",action,"strategic_water")
        session.last_strategy = {"tick":view.tick,"kind":"water_reserve","stage":self.action_names[action],
                                 "target":list(target),"cache":list(cache),"vessel":oid,
                                 "horizon_ticks":plan["horizon_ticks"],"initial_stock_ml":plan["initial_stock_ml"],
                                 "estimated_target_ml":plan["estimated_target_ml"],"remaining_route_steps":len(route),
                                 "route_exposure":session.route_exposure(view,route)}
        return goal,route

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session = self.session if session is None else session
        if isinstance(view,ReflectionPerception) and isinstance(session,StrategySession):
            session.perceive(view)
            if session.trip is not None and view.tick-session.trip["start"] > 100:
                session.finish_trip(view.tick,"expired")
            calm = (view.awake and not view.elevated and view.energy > .10
                    and view.fear < CAUTION_THRESHOLD and self.drives.survival > 0
                    and (view.noticed_threat is None or distance(view.position,view.noticed_threat) > 2.5)
                    and session.pending_sequence is None)
            if calm:
                if max(view.needs) < .70:
                    if session.trip is None and view.tick >= session.next_strategy_at:
                        session.trip = self.new_water_trip(state,view,session)
                        session.next_strategy_at = view.tick+8
                        if session.trip is not None:
                            session.stats["strategy_trip_started"] += 1
                    if session.trip is not None:
                        choice = self.continue_water_trip(view,session)
                        if choice is not None:
                            return self.select(session,*choice,"strategic_water")
                if session.site_encounters and session.trip is None and max(view.needs) < .82:
                    horizon = self.planning_horizon(session,view)
                    future = self.forecast(view.needs,horizon)
                    for need in sorted(range(2),key=lambda j:future[j],reverse=True):
                        if not (.30 <= view.needs[need] < .68 and future[need] >= .72
                                and view.needs[2] < .70):
                            continue
                        choice = self.choose_goal(state,view,session,False,(need+4,))
                        if choice is not None and self.safe_route(view,choice[2]):
                            _,goal,route = choice
                            if not route and session.blocked(view,goal.action):
                                continue
                            session.last_strategy = {"tick":view.tick,"kind":"early_need",
                               "need":("hunger","thirst")[need],"current":view.needs[need],
                               "predicted":future[need],"horizon_ticks":horizon,"target":list(goal.cell),
                               "route_exposure":session.route_exposure(view,route)}
                            return self.select(session,goal,route,"strategic_early_need")
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def strategy_stats(self):
        return self.session.strategy_snapshot() | {
            "measured_water_relief_samples":self.water_relief_samples,
            "measured_water_relief_per_ml":self.water_relief_per_ml,
            "counters":{k:v for k,v in self.session.stats.items() if k.startswith("strateg")}}

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v29-strategy",
                                     "strategy":self.strategy_stats()}
