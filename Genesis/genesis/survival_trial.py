from collections import Counter
from dataclasses import dataclass, field, replace

from .causal_trial import CausalHabitat
from .defense_trial import DefenseHabitat, DefenseLearner, DefensePerception, DefenseSession, VIGILANCE, wall_blocks
from .experiment import ROCK
from .fauna import SHELTER, DOOR_IN, DOOR_OUT
from .fear_trial import CAUTION_THRESHOLD, distance
from .learning import TURN_LEFT, TURN_RIGHT, clip, local_cells
from .planning import neighbor
from .rest_trial import REST

CELL_METRES = 2.
ENCOUNTER_SECONDS = 4.
SUBSTEP_SECONDS = .5
SUBSTEPS = int(ENCOUNTER_SECONDS/SUBSTEP_SECONDS)
HUMAN_SPEED = 4.
LION_SPEED = 6.
CAT_SPEED = 5.
SPRINT_FATIGUE_PER_CELL = .012
SPRINT_THIRST_PER_CELL = .0008
CAUTION_DECAY = .96
BOULDER_MASS = 4500.
BOULDER_HEIGHT = 2.4


def crosses_boulder(origin, target, cell):
    enter, leave = 0., 1.
    for a,b,c in zip(origin,target,cell):
        delta = b-a
        lo,hi = c-.5+1e-8,c+.5-1e-8
        if not delta:
            if not lo < a < hi:
                return False
            continue
        t1,t2 = sorted(((lo-a)/delta,(hi-a)/delta))
        enter,leave = max(enter,t1),min(leave,t2)
        if enter >= leave:
            return False
    return enter < leave and leave > 0. and enter < 1.


@dataclass
class SurvivalMemory:
    alert: float = 0.
    last_update: int = -1
    last_danger: tuple | None = None
    last_danger_tick: int = -1
    injury: float = 0.
    walk_credit: float = 0.
    counters: Counter = field(default_factory=Counter)
    boulder_counters: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SurvivalPerception(DefensePerception):
    caution: float
    injury: float
    known_boulder: tuple | None
    known_boulders: tuple
    micro_path: tuple
    movement_limited: bool


class SurvivalHabitat(DefenseHabitat):
    boulder_targets = ((5,5),)

    def boulder_placement_bounds(self, index):
        return self.min_cell, self.size

    def boulder_exclusions(self):
        return ()

    def __init__(self,seed,**kwargs):
        self.boulder = None
        self.boulders = ()
        self.boulder_cells = frozenset()
        self.survival = [SurvivalMemory(),SurvivalMemory()]
        self.survival_views = {}
        self.survival_lines = {}
        self.micro_paths = [[],[]]
        self.movement_limited = [False,False]
        self.encounter_tick = -1
        self.encounter_count = 0
        self.encounter_substeps = 0
        self.lion_burst_cells = 0
        self.cat_burst_cells = 0
        super().__init__(seed,**kwargs)
        occupied = (set(self.food)|set(self.water)|set(self.boulder_exclusions())|set(self.shelter)|{outside for _,outside in self.entrances()}|{obj.cell for obj in self.objects.values()}
                    |{b.position for b in self.bodies}|{a.position for a in self.animals})
        boulders = []
        for i,target in enumerate(self.boulder_targets):
            base, size = self.boulder_placement_bounds(i)
            candidates = [(x,y) for x in range(base+1,base+size-1) for y in range(base+1,base+size-1)
                          if (x,y) not in occupied and distance((x,y),self.water_cell)>1. and all(distance((x,y),outside)>1. for _,outside in self.entrances())]
            if not candidates:
                candidates = [(x,y) for x in range(base,base+size) for y in range(base,base+size)
                              if (x,y) not in occupied and distance((x,y),self.water_cell)>1. and all(distance((x,y),outside)>1. for _,outside in self.entrances())]
            if not candidates:
                raise RuntimeError("No unobstructed cell for the boulder")
            cell = min(candidates,key=lambda c:(distance(c,target),c))
            boulders.append(self.add(ROCK,cell,BOULDER_MASS,.96,portable=False))
            occupied.add(cell)
        self.boulders = tuple(boulders)
        self.boulder = self.boulders[0]
        self.boulder_cells = frozenset(rock.cell for rock in self.boulders)
        self.survival_views.clear()
        self.survival_lines.clear()
        self.geometry_cache.clear()

    def neighbor(self,position,direction):
        dest = super().neighbor(position,direction)
        return position if dest in self.boulder_cells else dest

    def line_clear(self,origin,destination):
        key = origin,destination
        if key not in self.survival_lines:
            self.survival_lines[key] = (super().line_clear(origin,destination)
                and not any(crosses_boulder(origin,destination,rock.cell) for rock in self.boulders))
        return self.survival_lines[key]

    def visible_cells(self,position,heading):
        key = position,heading
        if key not in self.survival_views:
            visible,smell = local_cells(position,heading,self.size,self.min_cell)
            def visible_rock(cell):
                return (cell in self.boulder_cells
                        and super(SurvivalHabitat,self).line_clear(position,cell)
                        and not any(rock.cell != cell and crosses_boulder(position,cell,rock.cell)
                                    for rock in self.boulders))
            entries = tuple((cell,d) for cell,d in visible
                            if self.line_clear(position,cell) or visible_rock(cell))
            self.survival_views[key] = entries,smell
        return self.survival_views[key]

    def remember_cover(self,index):
        super().remember_cover(index)
        b = self.bodies[index]
        if not b.alive or b.sleeping:
            return
        visible = dict(self.visible_cells(b.position,b.heading)[0])
        memory = self.defense[index]
        edges = set()
        for rock in self.boulders:
            if rock.cell not in visible:
                continue
            adjacent = [neighbor(rock.cell,direction) for direction in range(4)]
            edges.update((a,rock.cell) for a in adjacent if self.inside(a))
        edges |= {e[::-1] for e in edges}
        new = edges-memory.edges
        if new:
            memory.edges.update(new)
            memory.counters["observed_wall_edges"] += len(new)//2
            self.cover_cache[index].clear()

    def animal_cue(self,index,animal,visible):
        if animal.position not in visible and not self.line_clear(self.bodies[index].position,animal.position):
            return 4,4
        return super().animal_cue(index,animal,visible)

    def update_fear(self,index):
        fear = super().update_fear(index)
        if not hasattr(self,"fear_memory"):
            return fear
        m = self.survival[index]
        if m.last_update != self.ticks:
            m.alert *= CAUTION_DECAY**max(1,self.ticks-m.last_update)
            m.last_update = self.ticks
        if fear.source in ("sight","sound","contact","witnessed_attack","alarm_and_sight") and fear.threat_cell is not None:
            m.alert = max(m.alert,fear.level)
            m.last_danger,m.last_danger_tick = fear.threat_cell,self.ticks
        return fear

    def learn_threat(self,index,species,position,direct):
        super().learn_threat(index,species,position,direct)
        m = self.survival[index]
        m.alert = max(m.alert,1. if direct else .65)
        m.last_danger,m.last_danger_tick = position,self.ticks

    def planning_perception(self,index,state):
        v = super().planning_perception(index,state)
        m = self.survival[index]
        rock = self.boulder.cell if self.boulder.id in self.known[index] else None
        rocks = tuple(r.cell for r in self.boulders if r.id in self.known[index])
        cells = v.cells-set(rocks)
        risks = dict(v.regional_risk)
        dangers = dict(v.dangers)
        if m.last_danger is not None and m.alert>.05:
            for cell in cells:
                r = 1.5*m.alert/(1.+distance(cell,m.last_danger))**2
                risks[cell] = max(risks.get(cell,0.),r)
                dangers[cell] = max(dangers.get(cell,0.),r)
        values = vars(v)|{"cells":frozenset(cells),"dangers":tuple(sorted(dangers.items())),
                         "regional_risk":tuple(sorted(risks.items())),
                         "cover_scores":tuple((cell,s) for cell,s in v.cover_scores if cell not in rocks)}
        return SurvivalPerception(**values,caution=m.alert,injury=m.injury,known_boulder=rock,known_boulders=rocks,
                                  micro_path=tuple(self.micro_paths[index]),movement_limited=self.movement_limited[index])

    def apply_object_action(self,index,action):
        if action == VIGILANCE:
            self.postures[index] = "vigilance"
            self.defense[index].counters["vigilance_actions"] += 1
            self.survival[index].counters["scans"] += 1
            return
        super().apply_object_action(index,action)

    def mobility(self,index):
        body = self.bodies[index]
        return max(.25,1.-.75*self.survival[index].injury)*min(1.,.55+body.energy*1.5)

    def can_move(self,index):
        if not super().can_move(index):
            return False
        m = self.survival[index]
        if m.injury <= .02:
            m.walk_credit = 0.
            return True
        m.walk_credit += max(.25,1.-.75*m.injury)
        if m.walk_credit >= 1.-1e-12:
            m.walk_credit -= 1.
            return True
        m.counters["injury_limited_moves"] += 1
        self.movement_limited[index] = True
        return False

    def lion_attack(self,prey,index,feedback):
        old = self.lion.counters["attacks"]
        health = prey.health
        super().lion_attack(prey,index,feedback)
        if index is not None and self.lion.counters["attacks"]>old:
            m = self.survival[index]
            delta = health-prey.health
            m.injury = clip(m.injury+1.6*delta)
            m.counters["injury_events"] += 1
            self.events.append(dict(tick=self.ticks,kind="injury",actor=index,target=None,severity=m.injury))

    def sensed_lion(self,index,heard):
        b = self.bodies[index]
        m = self.survival[index]
        d = distance(b.position,self.lion.position)
        if self.lion.position in dict(self.visible_cells(b.position,b.heading)[0]):
            if d <= 2.5 or m.alert>=CAUTION_THRESHOLD or self.fear_memory[index].associations.get("lion",0.)>=CAUTION_THRESHOLD:
                return self.lion.position
        sound = (1./(1.+.4*d*d))*(1. if self.line_clear(b.position,self.lion.position) else .3)
        if heard and d<=2.5 and sound>=.4 and (d<=1.5 or m.alert>=.25 or self.postures[index]=="vigilance"):
            direction = self.bearing(b.position,self.lion.position)
            return neighbor(b.position,direction) if direction<4 else b.position
        return None

    def can_enter_sprint_cell(self,index,cell):
        return True

    def sprint_step(self,index,threat,phase):
        b = self.bodies[index]
        m = self.survival[index]
        origin = b.position
        best = []
        edges = self.defense[index].edges
        for direction in range(4):
            cell = self.neighbor(origin,direction)
            if cell == origin or (not self.shared_human_cells and self.bodies[1-index].alive and cell == self.bodies[1-index].position):
                continue
            gain = distance(cell,threat)-distance(origin,threat)
            cover = wall_blocks(threat,cell,edges) and not wall_blocks(threat,origin,edges)
            if gain > .1 or cover:
                score = gain+1.35*cover-.15*self.risk_at(index,cell)-.45*(cell in self.micro_paths[index])
                best.append((score,direction,cell))
        if not best:
            if distance(origin,threat)<=1.5:
                self.postures[index]="defend"
            m.counters["sprint_blocked"] += 1
            return False
        _,direction,cell = max(best)
        if not self.can_enter_sprint_cell(index,cell):
            return False
        if not self.micro_paths[index]:
            self.micro_paths[index].append(origin)
            m.counters["sprint_bursts"] += 1
        self.micro_paths[index].append(cell)
        self.reaction_moves[index] = (self.micro_paths[index][0],cell)
        b.position,b.heading = cell,direction
        b.fatigue = clip(b.fatigue+SPRINT_FATIGUE_PER_CELL*(1.+m.injury))
        b.thirst = clip(b.thirst+SPRINT_THIRST_PER_CELL)
        b.resting_on = None
        self.wake_guard[index] = True
        self.postures[index] = "sprint"
        held = self.held(index)
        if held is not None:
            held.cell = cell
            self.experiments[index]["carried_steps"] += 1
        if cell in self.shelter and origin not in self.shelter:
            self.fauna_contacts[index]["shelter_entries"] += 1
        m.counters["sprint_steps"] += 1
        self.defense[index].counters["rapid_retreat_steps"] += 1
        self.events.append(dict(tick=self.ticks,kind="sprint_step",actor=index,target=None,
                                encounter_second=phase*SUBSTEP_SECONDS,origin=list(origin),destination=list(cell)))
        self.remember_cover(index)
        return True

    def move_animal(self,animal,target):
        if animal.species=="lion" and animal.behavior=="hunting" and self.encounter_tick==self.ticks:
            return
        if animal.species!="lion" or animal.behavior!="hunting":
            origin = animal.position
            blocked = animal.counters["blocked_passage_attempts"]
            CausalHabitat.move_animal(self,animal,target)
            if origin!=animal.position:
                self.emit_sound(animal.position,1. if animal.species=="lion" else .25)
            elif animal.counters["blocked_passage_attempts"]>blocked:
                self.emit_sound(origin,1.3)
            return
        self.encounter_tick = self.ticks
        self.encounter_count += 1
        prey = next((b for b in self.bodies if b.alive and b.position==target),None)
        if prey is None and self.cat.alive and self.cat.position==target:
            prey=self.cat
        heard = False
        human_credit = [0.,0.]
        cat_credit, lion_credit = 0.,0.
        noticed = [None,None]
        sleepers = [b.sleeping for b in self.bodies]
        threats = [None,None]
        for phase in range(SUBSTEPS):
            self.encounter_substeps += 1
            if prey is not None and prey.position==animal.position:
                break
            for i,b in enumerate(self.bodies):
                if not b.alive or b.sleeping or self.elevation[i]>0 or b.energy<=.08 or b.drives.survival<=0:
                    continue
                estimate = self.sensed_lion(i,heard)
                if estimate is not None:
                    threats[i]=estimate
                    if noticed[i] is None:
                        noticed[i]=phase
                        self.survival[i].counters["encounter_perceptions"] += 1
                elif threats[i] is not None and wall_blocks(threats[i],b.position,self.defense[i].edges):
                    threats[i]=None
                    human_credit[i]=0.
                if threats[i] is None or noticed[i] is None or phase-noticed[i] < (2 if sleepers[i] else 1):
                    continue
                human_credit[i] += HUMAN_SPEED*self.mobility(i)*SUBSTEP_SECONDS/CELL_METRES
                if human_credit[i] >= 1.-1e-12:
                    human_credit[i]-=1.
                    self.sprint_step(i,threats[i],phase)
            if self.cat.alive and self.cat.position not in self.shelter and self.cat_perceives_threat(self.cat):
                cat_credit += CAT_SPEED*SUBSTEP_SECONDS/CELL_METRES
                if cat_credit>=1.:
                    cat_credit-=1.
                    old = self.cat.position
                    if self.cat.memory_shelter:
                        dest=self.nearest_entrance(self.cat.position)[0]
                    else:
                        choices=list(self.animal_neighbors(self.cat,old))
                        dest=max((c for _,c in choices),key=lambda c:distance(c,animal.position),default=old)
                    CausalHabitat.move_animal(self,self.cat,dest)
                    if old!=self.cat.position:
                        self.cat_burst_cells+=1
                        self.cat.behavior="fleeing"
            if prey is not None and self.line_clear(animal.position,prey.position) and distance(animal.position,prey.position)<=4.:
                target = prey.position
                self.lion_last_seen = target,self.ticks
            lion_credit += LION_SPEED*max(.35,1.-.5*animal.fatigue)*SUBSTEP_SECONDS/CELL_METRES
            reached = False
            while lion_credit >= 1.:
                lion_credit -= 1.
                origin = animal.position
                blocked = animal.counters["blocked_passage_attempts"]
                CausalHabitat.move_animal(self,animal,target)
                if animal.position==origin:
                    if animal.counters["blocked_passage_attempts"]>blocked:
                        self.emit_sound(origin,1.3)
                    reached=True
                    break
                self.lion_burst_cells += 1
                heard=True
                self.emit_sound(animal.position,1.)
                if prey is not None and prey.position==animal.position:
                    reached=True
                    break
                if animal.position==target:
                    reached=True
                    break
            if reached:
                break

    def injury_recovery(self,index):
        b = self.bodies[index]
        return .0006 if b.sleeping or b.resting_on else .00015

    def step(self,actions):
        self.micro_paths = [[],[]]
        self.movement_limited = [False,False]
        result = super().step(actions)
        for i,b in enumerate(self.bodies):
            m = self.survival[i]
            if not b.alive:
                m.alert=0.
                continue
            if m.alert>=CAUTION_THRESHOLD:
                m.counters["cautious_ticks"]+=1
            if m.injury>0. and max(b.hunger,b.thirst)<.65 and not self.micro_paths[i]:
                rate = self.injury_recovery(i)
                healed=min(rate,m.injury)
                m.injury-=healed
                if healed:
                    m.counters["recovery_ticks"]+=1
            near_any, occluded_any, hiding_any = False, False, False
            for rock in self.boulders:
                if distance(b.position,rock.cell)>1.5:
                    continue
                counters = m.boulder_counters.setdefault(rock.id, Counter())
                counters["near_ticks"] += 1
                near_any = True
                if self.lion.alive and distance(b.position,self.lion.position)<=4. and crosses_boulder(self.lion.position,b.position,rock.cell):
                    counters["occluded_lion_ticks"] += 1
                    occluded_any = True
                    if self.postures[i] == "hide":
                        counters["hiding_ticks"] += 1
                        hiding_any = True
            if near_any:
                m.counters["near_boulder_ticks"] += 1
            if occluded_any:
                m.counters["boulder_occluded_lion_ticks"] += 1
            if hiding_any:
                m.counters["boulder_hiding_ticks"] += 1
        return result

    def survival_stats(self,index):
        m = self.survival[index]
        return {"caution":m.alert,"injury":m.injury,"mobility":self.mobility(index),
                "last_danger_cell":list(m.last_danger) if m.last_danger is not None else None,
                "last_danger_tick":m.last_danger_tick,"counters":dict(m.counters),
                "sprint_distance_m":m.counters["sprint_steps"]*CELL_METRES,
                "last_micro_path":[list(p) for p in self.micro_paths[index]],
                "boulder_usage":[{"id":r.id,"cell":list(r.cell),"counters":dict(m.boulder_counters.get(r.id,{}))} for r in self.boulders]}

    def contact_summary(self):
        data=super().contact_summary()
        data["defense_trial"].update(max_reaction_cells_per_tick=SUBSTEPS,reaction_requires_no_primary_move=False)
        data["survival_trial"]={"boulder":{"id":self.boulder.id,"cell":list(self.boulder.cell),
            "height_m":BOULDER_HEIGHT,"footprint_m":[CELL_METRES,CELL_METRES],"mass_kg":BOULDER_MASS},
            "encounter_seconds":ENCOUNTER_SECONDS,"substep_seconds":SUBSTEP_SECONDS,"encounters":self.encounter_count,
            "substeps":self.encounter_substeps,"lion_burst_cells":self.lion_burst_cells,"cat_burst_cells":self.cat_burst_cells,
            "max_sprint_m_s":HUMAN_SPEED,"max_lion_burst_m_s":LION_SPEED,"caution_retention_per_tick":CAUTION_DECAY,
            "individuals":[self.survival_stats(i) for i in range(2)]}
        data["survival_trial"]["boulders"] = [{"id":r.id,"cell":list(r.cell),"height_m":BOULDER_HEIGHT,
                "footprint_m":[CELL_METRES,CELL_METRES],"mass_kg":BOULDER_MASS} for r in self.boulders]
        return data


@dataclass
class SurvivalSession(DefenseSession):
    checked: dict = field(default_factory=dict)
    pending_check: tuple | None = None
    scan_wait: int = -1

    def perceive(self,view):
        super().perceive(view)
        if isinstance(view,SurvivalPerception):
            self.cells.difference_update(view.known_boulders)
            if view.known_boulder is not None:
                self.cells.discard(view.known_boulder)
            self.checked = {edge:until for edge,until in self.checked.items() if until>=view.tick}

    def transition(self,before,action,after):
        if not isinstance(after,SurvivalPerception):
            return super().transition(before,action,after)
        if after.micro_path:
            path=(before.position,)+after.micro_path
            for a,b in zip(path,path[1:]):
                if distance(a,b)==1.:
                    self.traversed.update(((a,b),(b,a)))
                    self.cells.update((a,b))
            self.goal,self.route,self.planned_action=None,(),None
            self.stats["reflex_replans"]+=1
            self.pending_check=None
            return
        if self.pending_check is not None:
            origin,direction=self.pending_check
            if origin==after.position and after.heading==direction:
                self.checked[(origin,direction)]=after.tick+3
                self.stats["caution_checks_completed"]+=1
            self.pending_check=None
        if after.movement_limited and action<4:
            self.stats["injury_delayed_moves"]+=1
            return
        super().transition(before,action,after)


class SurvivalLearner(DefenseLearner):
    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session=SurvivalSession()

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session=self.session if session is None else session
        action=super().planning_action(state,view,session=session,training=training,rng=rng)
        if not isinstance(view,SurvivalPerception) or not isinstance(session,SurvivalSession):
            return action
        if action>=4 or view.elevated or view.fear>=CAUTION_THRESHOLD or view.caution<CAUTION_THRESHOLD or max(view.needs)>=.82:
            return action
        target=neighbor(view.position,action)
        risk=dict(view.regional_risk)
        scores=dict(view.cover_scores)
        risky = risk.get(target,0.)>.12 or scores.get(view.position,0.)>scores.get(target,0.)+.12
        if not risky or (view.position,action) in session.checked or view.tick<=session.scan_wait:
            return action
        session.stats["caution_scan_decisions"]+=1
        session.pending_check=(view.position,action)
        session.scan_wait=view.tick+1
        session.last_decision_mode="caution_scan"
        session.planned_action=None
        if view.heading==action:
            return VIGILANCE
        return TURN_RIGHT if (action-view.heading)%4 in (1,2) else TURN_LEFT

    def snapshot(self):
        return super().snapshot()|{"schema":"genesis-feature-q-v17-survival"}
