from collections import Counter
from dataclasses import dataclass, field, replace
from math import hypot

from .causal_trial import CausalHabitat
from .fauna import SHELTER, clear_line
from .fear_trial import CAUTION_THRESHOLD, distance
from .foresight_trial import ForesightHabitat, ForesightLearner, ForesightPerception, ForesightSession
from .learning import SIZE, DIRECTIONS, clip
from .planning import Goal, neighbor
from .rest_trial import REST

DEFENSE_ACTIONS = ForesightHabitat.action_names + ("freeze", "hide", "vigilance", "defend")
FREEZE, HIDE, VIGILANCE, DEFEND = range(len(ForesightHabitat.action_names), len(DEFENSE_ACTIONS))
COVER_QUIET_TICKS = 3
REACTION_MOVE_COST = .0015
BRACE_COST = .004


def inside(cell, size=SIZE):
    return all(0 <= v < size for v in cell)


def wall_blocks(origin, target, edges):
    dx,dy = target[0]-origin[0],target[1]-origin[1]
    for a,b in edges:
        if a >= b:
            continue
        if a[0] != b[0] and dx:
            t = ((a[0]+b[0])/2-origin[0])/dx
            if 0 < t < 1 and abs(origin[1]+t*dy-a[1]) <= .5:
                return True
        if a[1] != b[1] and dy:
            t = ((a[1]+b[1])/2-origin[1])/dy
            if 0 < t < 1 and abs(origin[0]+t*dx-a[0]) <= .5:
                return True
    return False


def enclosure(cell, edges):
    return sum(wall_blocks(cell,(cell[0]+3*dx,cell[1]+3*dy),edges)
               for dx,dy in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)))/8.


@dataclass
class CoverMemory:
    edges: set = field(default_factory=set)
    attacks: Counter = field(default_factory=Counter)
    quiet: Counter = field(default_factory=Counter)
    pending: tuple | None = None
    counters: Counter = field(default_factory=Counter)


@dataclass(frozen=True)
class DefensePerception(ForesightPerception):
    cover_edges: tuple
    cover_scores: tuple
    cover_experience: tuple
    regional_risk: tuple
    posture: str
    reaction_move: tuple | None


class DefenseHabitat(ForesightHabitat):
    action_names = DEFENSE_ACTIONS

    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.defense = [CoverMemory(),CoverMemory()]
        self.geometry_cache = {}
        self.cover_cache = [{},{}]
        self.postures = ["active","active"]
        self.reaction_moves = [None,None]
        self.step_origins = [b.position for b in self.bodies]
        self.lion_tracked = None

    def remember_cover(self,index):
        body = self.bodies[index]
        if not body.alive or body.sleeping:
            return
        key = body.position, body.heading
        if key not in self.geometry_cache:
            edges = set()
            for cell,_ in self.visible_cells(*key)[0]:
                for direction in range(4):
                    dest = neighbor(cell,direction)
                    if not self.inside(dest) or self.neighbor(cell,direction) != cell:
                        continue
                    midpoint = ((cell[0]+dest[0])/2,(cell[1]+dest[1])/2)
                    if self.line_clear(body.position,midpoint):
                        edges.update(((cell,dest),(dest,cell)))
            self.geometry_cache[key] = frozenset(edges)
        memory = self.defense[index]
        new = self.geometry_cache[key]-memory.edges
        memory.counters["observed_wall_edges"] += len(new)//2
        if new:
            self.cover_cache[index].clear()
            memory.edges.update(new)

    def observe(self,index):
        state = super().observe(index)
        self.remember_cover(index)
        return state

    def learn_threat(self,index,species,position,direct):
        super().learn_threat(index,species,position,direct)
        memory = self.defense[index]
        memory.attacks[position] += 2 if direct else 1
        memory.counters["experienced_risk_sites"] += 1
        memory.pending = None

    def risk_at(self,index,cell):
        return min(4.,sum(value/(1.+distance(cell,site))**2 for site,value in self.defense[index].attacks.items()
                          if distance(cell,site) <= 2.5))

    def planning_perception(self,index,state):
        view = super().planning_perception(index,state)
        memory = self.defense[index]
        edges = tuple(sorted(memory.edges))
        cells = view.cells | {view.position}
        cache = self.cover_cache[index]
        for cell in cells-cache.keys():
            cache[cell] = enclosure(cell,edges)
        risks = tuple((cell,self.risk_at(index,cell)) for cell in sorted(cells)) if memory.attacks else ()
        dangers = dict(view.dangers)
        for cell,risk in risks:
            if risk:
                dangers[cell] = max(dangers.get(cell,0.),risk)
        return DefensePerception(**(vars(view)|{"dangers":tuple(sorted(dangers.items()))}),
                                 cover_edges=edges,
                                 cover_scores=tuple((cell,score) for cell in sorted(cells)
                                                    if (score:=cache[cell]) > 0),
                                 cover_experience=tuple(sorted(memory.quiet.items())),
                                 regional_risk=risks,posture=self.postures[index],
                                 reaction_move=self.reaction_moves[index])

    def apply_object_action(self,index,action):
        if action not in (FREEZE,HIDE,VIGILANCE,DEFEND):
            return super().apply_object_action(index,action)
        body,memory = self.bodies[index],self.defense[index]
        self.postures[index] = DEFENSE_ACTIONS[action]
        memory.counters[DEFENSE_ACTIONS[action]+"_actions"] += 1
        if action == VIGILANCE:
            fear = self.fear_memory[index]
            sound = self.sound_cues[index]
            direction = self.bearing(body.position,fear.threat_cell) if fear.threat_cell is not None else (
                sound[1] if sound is not None and self.ticks-sound[0] <= 2 else 4)
            if direction < 4:
                body.heading = direction
        elif action == DEFEND:
            body.fatigue = clip(body.fatigue+BRACE_COST)

    def human_or_cat_prey(self):
        lion = self.lion
        candidates = [(b,i) for i,b in enumerate(self.bodies) if b.alive and self.elevation[i] <= 1.5]
        if self.cat.alive:
            candidates.append((self.cat,None))
        visible = []
        for prey,i in candidates:
            d = distance(lion.position,prey.position)
            if (d > 4. or not self.line_clear(lion.position,prey.position)
                    or self.ticks < self.lion_avoid_passage_until and prey.position in self.shelter):
                continue
            tracked = self.lion_tracked is not None and self.lion_tracked[0] == i and self.ticks-self.lion_tracked[1] <= 3
            if i is not None and self.postures[i] in ("freeze","hide") and not tracked and d > 2.5:
                self.defense[i].counters["reduced_detection_opportunities"] += 1
                continue
            visible.append((prey,i))
        target = min(visible,key=lambda pi:distance(lion.position,pi[0].position)) if visible else None
        if target is not None:
            self.lion_tracked = target[1],self.ticks
            self.lion_last_seen = target[0].position,self.ticks
        return target

    def lion_damage(self,prey,index):
        damage = super().lion_damage(prey,index)
        if index is not None and self.postures[index] == "defend" and not prey.sleeping:
            self.defense[index].counters["braced_contacts"] += 1
            return damage*.8
        return damage

    def reaction(self,index,estimated_threat,was_asleep,lead):
        body,memory = self.bodies[index],self.defense[index]
        if (not body.alive or body.sleeping or self.elevation[index] > 0
                or self.reaction_moves[index] is not None or body.position != self.step_origins[index]
                or body.energy <= .035 or body.drives.survival <= 0):
            return
        if was_asleep and lead < 1.4 and body.energy < .20:
            memory.counters["wake_too_late_to_react"] += 1
            return
        origin = body.position
        before = distance(origin,estimated_threat)
        edges = memory.edges
        options = []
        for direction in range(4):
            cell = self.neighbor(origin,direction)
            if cell == origin or (not self.shared_human_cells and self.bodies[1-index].alive and cell == self.bodies[1-index].position):
                continue
            gain = distance(cell,estimated_threat)-before
            new_cover = wall_blocks(estimated_threat,cell,edges) and not wall_blocks(estimated_threat,origin,edges)
            if gain > .1 or new_cover:
                score = gain+1.5*new_cover-.25*self.risk_at(index,cell)
                options.append((score,direction,cell))
        memory.counters["rapid_reaction_opportunities"] += 1
        if not options:
            self.postures[index] = "defend" if before <= 1.5 else "freeze"
            if self.postures[index] == "defend":
                body.fatigue = clip(body.fatigue+BRACE_COST)
            memory.counters["rapid_"+self.postures[index]] += 1
            return
        _,direction,cell = max(options)
        self.reaction_moves[index] = (origin,cell)
        body.position,body.heading = cell,direction
        body.fatigue = clip(body.fatigue+REACTION_MOVE_COST)
        body.resting_on = None
        self.postures[index] = "active"
        self.wake_guard[index] = True
        held = self.held(index)
        if held is not None:
            held.cell = cell
            self.experiments[index]["carried_steps"] += 1
        if cell in self.shelter and origin not in self.shelter:
            self.fauna_contacts[index]["shelter_entries"] += 1
        memory.counters["rapid_retreat_steps"] += 1
        self.event("defensive_reaction_step",index)
        self.events[-1].update(tick=self.ticks,origin=list(origin),destination=list(cell))
        self.remember_cover(index)

    def move_animal(self,animal,target):
        origin = animal.position
        sleepers = [b.sleeping for b in self.bodies]
        blocked = animal.counters["blocked_passage_attempts"]
        CausalHabitat.move_animal(self,animal,target)
        if origin == animal.position:
            if animal.counters["blocked_passage_attempts"] > blocked:
                self.emit_sound(origin,1.3)
            return
        strength = 1. if animal.species == "lion" else .25
        self.emit_sound(origin,strength)
        if animal.species == "lion":
            for i,body in enumerate(self.bodies):
                lead = distance(body.position,origin)
                if (not body.alive or lead > 2.5 or distance(body.position,animal.position) >= lead):
                    continue
                visible = not sleepers[i] and origin in dict(self.visible_cells(body.position,body.heading)[0])
                audible = strength/(1.+.4*lead*lead) * (1. if self.line_clear(body.position,origin) else .3)
                if not visible and audible < .4:
                    continue
                if visible:
                    estimated = origin
                else:
                    direction = self.bearing(body.position,origin)
                    if direction == 4:
                        continue
                    dx,dy = DIRECTIONS[direction]
                    estimated = (body.position[0]+dx,body.position[1]+dy)
                learned = self.fear_memory[i].associations.get(animal.species,0.) if visible else self.fear_memory[i].level
                if (visible and (learned >= CAUTION_THRESHOLD or lead <= 1.5)
                        or audible >= .55 and (learned >= CAUTION_THRESHOLD or lead <= 1.5)
                        or self.postures[i] == "vigilance" and audible >= .4):
                    self.reaction(i,estimated,sleepers[i],lead)
        self.emit_sound(animal.position,strength)

    def step(self,actions):
        self.step_origins = [b.position for b in self.bodies]
        self.reaction_moves = [None,None]
        self.postures = ["active","active"]
        prior = [(b.position,self.fear_memory[i].threat_cell,self.fear_memory[i].level,
                  self.fauna_contacts[i]["lion_attacks"]) for i,b in enumerate(self.bodies)]
        result = super().step(actions)
        for i,body in enumerate(self.bodies):
            if not body.alive:
                continue
            self.remember_cover(i)
            memory = self.defense[i]
            origin,threat,level,attacks = prior[i]
            if self.fauna_contacts[i]["lion_attacks"] != attacks:
                memory.pending = None
                continue
            if (threat is not None and level >= CAUTION_THRESHOLD and body.position != origin
                    and not wall_blocks(threat,origin,memory.edges)
                    and wall_blocks(threat,body.position,memory.edges)):
                memory.pending = (body.position,0)
                memory.counters["cover_crossings"] += 1
            if memory.pending is not None:
                cell,quiet = memory.pending
                if distance(cell,body.position) > 1. or body.sleeping:
                    memory.pending = None
                elif self.fear_memory[i].source in ("sight","sound","contact","alarm_and_sight","witnessed_attack"):
                    memory.pending = (cell,0)
                else:
                    quiet += 1
                    if quiet >= COVER_QUIET_TICKS:
                        memory.quiet[cell] += 1
                        memory.counters["quiet_cover_episodes"] += 1
                        memory.pending = None
                    else:
                        memory.pending = (cell,quiet)
        return result

    def defense_stats(self,index):
        memory = self.defense[index]
        return {"posture":self.postures[index],"counters":dict(memory.counters),
                "observed_wall_edges":[[list(a),list(b)] for a,b in sorted(memory.edges) if a < b],
                "attack_sites":[{"cell":list(c),"evidence":v} for c,v in sorted(memory.attacks.items())],
                "quiet_cover_sites":[{"cell":list(c),"episodes":v} for c,v in sorted(memory.quiet.items())]}

    def contact_summary(self):
        return super().contact_summary()|{"defense_trial":{"individuals":[self.defense_stats(i) for i in range(2)],
                "max_reaction_cells_per_tick":1,"reaction_requires_no_primary_move":True,
                "brace_damage_multiplier":.8,"quiet_cover_ticks":COVER_QUIET_TICKS}}


class DefenseSession(ForesightSession):
    def perceive(self,view):
        super().perceive(view)
        self.walls.update(view.cover_edges)

    def transition(self,before,action,after):
        if after.reaction_move is not None:
            origin,destination = after.reaction_move
            self.traversed.update(((origin,destination),(destination,origin)))
            self.cells.update((origin,destination))
            self.goal,self.route,self.planned_action = None,(),None
            self.stats["reflex_replans"] += 1
        elif self.goal is not None and self.goal.mode == "seek_cover" and self.planned_action == action and action >= 4:
            self.stats["cover_posture_actions"] += 1
            self.goal,self.route,self.planned_action = None,(),None
        super().transition(before,action,after)


class DefenseLearner(ForesightLearner):
    action_names = DEFENSE_ACTIONS

    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session = DefenseSession()

    @staticmethod
    def features(state,action):
        if action < FREEZE:
            return ForesightLearner.features(state,action)
        name = DEFENSE_ACTIONS[action]
        return ((name,"bias"),(name,"danger",state[48],state[36]),
                (name,"wall_sensor",state[19]),(name,"fatigue",state[2]),
                (name,"place",state[-1]))

    def action_weights(self,state):
        weights = super().action_weights(state)
        for action in (FREEZE,HIDE,VIGILANCE,DEFEND):
            weights[action] *= .03 if not state[48] else .15
        return weights

    def cover_choice(self,view,session,sleep=False):
        paths = session.paths(view)
        scores = dict(view.cover_scores)
        experience = dict(view.cover_experience)
        risks = dict(view.regional_risk)
        threat = view.threat_cell
        origin = view.position
        edges = view.cover_edges
        def quality(cell):
            directional = 0. if threat is None else float(wall_blocks(threat,cell,edges))
            return .95*scores.get(cell,0.)+1.7*directional+min(.9,.35*experience.get(cell,0))-.5*risks.get(cell,0.)
        candidates = []
        for cell in scores.keys()|experience.keys():
            if cell not in paths:
                continue
            cost,route = paths[cell]
            if cost > 25 or sleep and view.needs[2]+cost*self.rates[2] >= .95:
                continue
            if threat is not None and route:
                first = neighbor(origin,route[0])
                if distance(first,threat) < .75:
                    continue
            score = quality(cell)-.06*cost
            if cell == origin and threat is not None and not wall_blocks(threat,origin,edges):
                continue
            if cell != origin and score < quality(origin)+.10:
                continue
            if score <= .10:
                continue
            action = REST if sleep else HIDE
            goal = Goal(cell,"observed_cover",action,"forecast_sleep" if sleep else "seek_cover")
            if goal not in session.cooldowns:
                candidates.append((score,goal,route))
        if candidates:
            _,goal,route = max(candidates,key=lambda x:(x[0],x[1].cell))
            return goal,route
        return None

    def sleep_choice(self,view,session,future,training):
        if (isinstance(view,DefensePerception) and view.needs[2] >= .45
                and future[2] >= .67 and max(view.needs[:2]) < .78):
            choice = self.cover_choice(view,session,sleep=True)
            if choice is not None:
                return choice
        return super().sleep_choice(view,session,future,training)

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if not isinstance(view,DefensePerception):
            return super().planning_action(state,view,session=session,training=training,rng=rng)
        session.perceive(view)
        if not view.elevated and view.threat_cell is not None and view.fear >= CAUTION_THRESHOLD and self.drives.survival > 0:
            threat = view.threat_cell
            d = distance(view.position,threat)
            if max(view.needs[:2]) < .88 or d < 2.:
                choice = self.cover_choice(view,session)
                if choice is not None:
                    goal,route = choice
                    session.goal,session.route = goal,route
                    action = route[0] if route else HIDE
                    session.planned_action = action
                    session.last_decision_mode = "seek_cover" if route else "hide"
                    session.stats[session.last_decision_mode+"_decisions"] += 1
                    return action
                available = self.escape_options(view,session)
                if not available or max(x for x,_ in available) <= d:
                    action = DEFEND if d <= 1.5 else FREEZE
                    session.goal,session.route,session.planned_action = None,(),None
                    session.last_decision_mode = DEFENSE_ACTIONS[action]
                    session.stats[session.last_decision_mode+"_decisions"] += 1
                    return action
                if (view.threat_source == "sight" and d >= 3. and view.fear < .5
                        and rng.random() < .35*self.drives.survival):
                    session.goal,session.route,session.planned_action = None,(),None
                    session.last_decision_mode = "freeze"
                    session.stats["freeze_decisions"] += 1
                    return FREEZE
                if view.threat_source == "memory" and d > 2. and rng.random() < .35*self.drives.survival:
                    session.goal,session.route,session.planned_action = None,(),None
                    session.last_decision_mode = "vigilance"
                    session.stats["vigilance_decisions"] += 1
                    return VIGILANCE
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def snapshot(self):
        return super().snapshot()|{"schema":"genesis-feature-q-v16-defense"}
