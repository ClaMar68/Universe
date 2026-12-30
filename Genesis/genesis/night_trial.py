from collections import Counter
from dataclasses import dataclass
from math import cos, pi, sqrt
from random import Random

from .climate_trial import ClimateHabitat, ClimateLearner, ClimateSession, Flame, FIRE, DAY_TICKS
from .experiment import PhysicalObject, KINDS, TAKE, DROP, THROW
from .food_chain_trial import Sheep
from .learning import clip
from .planning import neighbor
from .survival_trial import SurvivalHabitat

DEADWOOD = 17
KINDS[DEADWOOD] = "deadwood"


@dataclass
class NightFlame(Flame):
    ember: bool = False

    @property
    def material_cue(self):
        return "glowing:warm" if self.ember else "glowing:hot"

    def snapshot(self):
        return super().snapshot() | {"ember": self.ember}


class NightHabitat(ClimateHabitat):
    revision = "35"

    def __init__(self, seed, **kwargs):
        self.night_rng = Random(seed ^ 0x35D11)
        self.night_counts = Counter()
        self.touch_edges = [set(), set()]
        self.tree_contact = [set(), set()]
        self.contact_credit = [None, None]
        self.dark_walk_credit = [0, 0]
        self.animal_edges = {}
        self.animal_tree_contact = {}
        self.animal_contact_credit = {}
        self.deadwood_initial_kg = 0.
        self.deadwood_loaded_kg = 0.
        self.carried_fires = {}
        super().__init__(seed, **kwargs)
        cells = sorted(self.forest_cells-self.tree_cells-self.boulder_cells)
        near = [c for c in cells if any(self.distance(c,t)<=1. for t in self.tree_cells)]
        for cell in self.night_rng.sample(near, min(32,len(near))):
            mass = self.night_rng.uniform(.6, 2.4)
            self.add(DEADWOOD,cell,mass,.35,portable=False)
            self.deadwood_initial_kg += mass

    def conditions(self):
        state = super().conditions()
        if "moonlight" not in state:
            day = self.ticks / DAY_TICKS
            phase = .5-.5*cos(2*pi*(day+4.)/29.53)
            hour = state["hour"]
            twilight = max(0.,1.-min(abs(hour-state["sunrise"]),abs(hour-state["sunset"]))/0.75)
            state["moonlight"] = .045*phase*(1.-state["rain"])*(1.-state["daylight"])
            state["twilight"] = .10*twilight
            state["outdoor_light"] = max(state["daylight"]*(1.-.45*state["rain"]),state["twilight"],state["moonlight"])
        return state

    def refresh_weather(self):
        previous = self.weather_day
        super().refresh_weather()
        if self.weather_day != previous and self.lightning_tick is not None:
            self.lightning_tick = self.weather_day*DAY_TICKS+self.weather_rng.randrange(DAY_TICKS)

    def exterior_light(self,cell):
        light = self.conditions()["outdoor_light"]
        if cell in self.shelter:
            doors = [a for a,b in self.entrances() if self.line_clear(cell,b)]
            if not doors:
                return 0.
            return light*.24/(1.+min(self.distance(cell,a) for a in doors)**2)
        return light

    def all_fires(self):
        return tuple(self.flames.values())+tuple(self.carried_fires.values())

    def fire_strength(self,fire):
        return min(1.,fire.fuel_kg/.24)*(.13 if getattr(fire,"ember",False) else 1.)

    def heat_at(self,cell):
        return sum(min(35.,f.fuel_kg*65.)*(.25 if getattr(f,"ember",False) else 1.)
                   /(1.+2.*self.distance(cell,f.cell)**2)
                   for f in self.all_fires() if self.line_clear(cell,f.cell))

    def perceived_light(self,cell):
        return min(1.,self.exterior_light(cell)+sum(self.fire_strength(f)/(1.+.7*self.distance(cell,f.cell)**2)
                   for f in self.all_fires() if self.distance(cell,f.cell)<=6. and self.line_clear(cell,f.cell)))

    def vision_range(self,cell,species="human"):
        gain = {"human":1.,"sheep":2.4,"lion":5.,"cat":5.}.get(species,1.)
        light = min(1.,self.perceived_light(cell)*gain)
        return 6.*sqrt(light) if light>=.018 else 0.

    def visible_cells(self,position,heading):
        visible, nearby = SurvivalHabitat.visible_cells(self,position,heading)
        limit = self.vision_range(position)
        fires = self.all_fires()
        return tuple((cell,d) for cell,d in visible
                     if (limit>0. and d<=limit) or
                     any(f.cell==cell and not getattr(f,"ember",False) and d<=6. for f in fires)),nearby

    def contact(self,index):
        seen,band,heard = super().contact(index)
        b,p = self.bodies[index],self.bodies[1-index]
        if b.position==p.position and self.vision_range(b.position)==0.:
            direction = 1 if index==0 else 3
            return 4,3,direction if p.alive and (p.signaling or not p.sleeping) else heard
        return seen,band,heard

    def local_targets(self,index):
        targets = super().local_targets(index)
        b = self.bodies[index]
        if self.vision_range(b.position)==0.:
            return [o for o in targets if self.reachable(index,o)]
        return targets

    def perceived_walls(self,index):
        b = self.bodies[index]
        pos = b.position
        if b.sleeping:
            return 0
        visible = dict(self.visible_cells(pos,b.heading)[0])
        return sum(1<<d for d in range(4) if self.neighbor(pos,d)==pos and
                   ((pos,neighbor(pos,d)) in self.touch_edges[index] or
                    (pos,neighbor(pos,d)) in self.defense[index].edges or
                    (self.vision_range(pos)>=1. and (d==b.heading or neighbor(pos,d) in visible))))

    def remember_cover(self,index):
        b = self.bodies[index]
        if not b.alive or b.sleeping:
            return
        memory = self.defense[index]
        edges = set(self.touch_edges[index])
        visible = dict(self.visible_cells(b.position,b.heading)[0])
        if self.vision_range(b.position)>=1.:
            for cell in visible:
                if self.distance(b.position,cell)>self.vision_range(b.position):
                    continue
                for d in range(4):
                    dest = neighbor(cell,d)
                    if self.neighbor(cell,d)!=cell:
                        continue
                    midpoint = ((cell[0]+dest[0])/2,(cell[1]+dest[1])/2)
                    if (cell!=b.position or d==b.heading or dest in visible) and self.line_clear(b.position,midpoint):
                        edges.update(((cell,dest),(dest,cell)))
        new = edges-memory.edges
        if new:
            memory.edges.update(new)
            memory.counters["observed_wall_edges"] += len(new)//2
            self.cover_cache[index].clear()

    def touch_obstacle(self,index,destination,kind):
        b = self.bodies[index]
        self.night_counts["human_contact_"+kind] += 1
        self.contacts[index]["dark_contact_"+kind] += 1
        self.event("dark_contact_"+kind,index)
        self.events[-1].update(cell=list(destination))
        b.fatigue = clip(b.fatigue+.002)
        self.movement_limited[index] = True

    def can_move(self,index):
        if not super().can_move(index):
            return False
        b = self.bodies[index]
        origin = b.position
        dest = neighbor(origin,b.heading)
        if self.neighbor(origin,b.heading)==origin:
            if self.vision_range(origin)<1.:
                self.touch_obstacle(index,dest,"solid")
            edge = (origin,dest)
            self.touch_edges[index].update((edge,edge[::-1]))
            self.remember_cover(index)
            return False
        return self.dark_human_step(index,dest)

    def dark_human_step(self,index,cell):
        b = self.bodies[index]
        light = self.vision_range(b.position)
        if light>=1.:
            return True
        if cell in self.tree_cells and cell not in self.tree_contact[index] and cell not in b.memory.cells:
            self.tree_contact[index].add(cell)
            self.touch_obstacle(index,cell,"tree")
            return False
        identity = next((getattr(a,"identity",a.species) for a in self.animals
                         if a.alive and a.position==cell),None)
        if identity is not None and self.contact_credit[index]!=(cell,identity):
            self.contact_credit[index] = (cell,identity)
            self.touch_obstacle(index,cell,"animal")
            return False
        if identity is None:
            self.contact_credit[index] = None
        if cell not in b.memory.cells:
            self.dark_walk_credit[index] += 1
            if self.dark_walk_credit[index]%2==1:
                self.night_counts["human_cautious_steps"] += 1
                self.movement_limited[index] = True
                return False
        return True

    def sprint_step(self,index,threat,phase):
        b = self.bodies[index]
        if self.vision_range(b.position)<1.:
            origin = b.position
            known = self.defense[index].edges | self.touch_edges[index]
            moves = [(self.distance(neighbor(origin,d),threat),d,neighbor(origin,d))
                     for d in range(4) if (origin,neighbor(origin,d)) not in known]
            if moves:
                _,d,dest = max(moves)
                if self.distance(dest,threat)>self.distance(origin,threat) and self.neighbor(origin,d)!=dest:
                    edge = (origin,dest)
                    self.touch_edges[index].update((edge,edge[::-1]))
                    self.touch_obstacle(index,dest,"solid")
                    self.survival[index].injury = clip(self.survival[index].injury+.01)
                    self.remember_cover(index)
                    self.night_counts["dark_sprint_contacts"] += 1
                    return False
        return super().sprint_step(index,threat,phase)

    def can_enter_sprint_cell(self,index,cell):
        return super().can_enter_sprint_cell(index,cell) and self.dark_human_step(index,cell)

    def animal_detects(self,animal,cell,*,sound_range=0.):
        d = self.distance(animal.position,cell)
        return d==0. or self.line_clear(animal.position,cell) and (
            d<=self.vision_range(animal.position,animal.species) or d<=sound_range)

    def lion_active(self):
        c = self.conditions()
        return c["hour"]<=c["sunrise"]+.5 or c["hour"]>=c["sunset"]-.5

    def human_or_cat_prey(self):
        self.lion_sheep_target = None
        if not self.lion_active():
            return None
        lion = self.lion
        candidates = [(b,i) for i,b in enumerate(self.bodies) if b.alive and self.elevation[i]<=1.5]
        if self.cat.alive:
            candidates.append((self.cat,None))
        candidates += [(s,None) for s in self.sheep if s.alive]
        visible = [(p,i) for p,i in candidates if self.distance(lion.position,p.position)<=4.
                   and self.animal_detects(lion,p.position,sound_range=1.)
                   and self.heat_at(p.position)<8.
                   and not (self.ticks<self.lion_avoid_passage_until and p.position in self.shelter)
                   and not (i is not None and self.postures[i] in ("freeze","hide") and self.distance(lion.position,p.position)>2.5)]
        target = min(visible,key=lambda pi:self.distance(lion.position,pi[0].position)-(1.2 if isinstance(pi[0],Sheep) else 0.),default=None)
        if target:
            p,i = target
            self.lion_last_seen = (p.position,self.ticks)
            self.lion_tracked = (i,self.ticks) if not isinstance(p,Sheep) else None
            self.lion_sheep_target = p.uid if isinstance(p,Sheep) else None
        return target

    def lion_attack(self,prey,index,feedback):
        if self.lion_active():
            super().lion_attack(prey,index,feedback)

    def should_wander(self,animal):
        if animal is self.lion and not self.lion_active():
            return False
        return super().should_wander(animal)

    def find_meat(self,animal):
        food = super().find_meat(animal)
        if animal is self.lion and not self.lion_active() and food is not None and food.cell!=animal.position and animal.hunger<.85:
            return None
        return food

    def tick_animal(self,animal,feedback):
        if animal is self.lion and not self.lion_active():
            self.lion_last_seen = self.lion_tracked = self.lion_sheep_target = None
        before = animal.position
        super().tick_animal(animal,feedback)
        if animal is self.lion and animal.alive:
            self.night_counts["lion_"+("night" if self.lion_active() else "day")+"_moves"] += int(before!=animal.position)
            self.night_counts["lion_"+("night" if self.lion_active() else "day")+"_rest_ticks"] += int(animal.behavior=="resting")

    def sheep_threat(self,sheep):
        lion = self.lion
        if lion.alive and self.distance(sheep.position,lion.position)<=3. and self.animal_detects(sheep,lion.position,
                                                                                  sound_range=2. if lion.behavior=="hunting" else 1.):
            return lion.position
        return None

    def sheep_senses_site(self,sheep,cell,limit):
        return self.distance(sheep.position,cell)<=limit and self.animal_detects(sheep,cell,sound_range=1.)

    def sheep_should_rest(self,sheep):
        return (super().sheep_should_rest(sheep) or self.conditions()["daylight"]<.10
                and sheep.hunger<.78 and sheep.thirst<.55 and sheep.mature)

    def tick_sheep(self,sheep):
        before = sheep.position
        super().tick_sheep(sheep)
        if sheep.alive:
            period = "night" if self.conditions()["daylight"]<.1 else "day"
            self.night_counts["sheep_"+period+"_moves"] += int(before!=sheep.position)
            self.night_counts["sheep_"+period+"_rest_ticks"] += int(sheep.behavior=="resting")
            self.night_counts["sheep_"+period+"_grazing_ticks"] += int(sheep.behavior=="grazing")
            self.night_counts["sheep_"+period+"_flee_ticks"] += int(sheep.behavior=="fleeing")

    def animal_identity(self,animal):
        return getattr(animal,"identity",animal.species)

    def unknown_animal_step(self,animal,cell):
        if self.vision_range(animal.position,animal.species)>=1.:
            return True
        key = self.animal_identity(animal)
        known = self.animal_tree_contact.setdefault(key,set())
        if cell in self.tree_cells and cell not in known:
            known.add(cell)
            animal.counters["dark_tree_contacts"] += 1
            return False
        others = [a for a in self.animals if a is not animal and a.alive and a.position==cell]
        contact = next((self.animal_identity(a) for a in others),None)
        if contact is None:
            contact = next(("human_"+str(i) for i,b in enumerate(self.bodies) if b.alive and b.position==cell),None)
        if contact is not None and self.animal_contact_credit.get(key)!=(cell,contact):
            self.animal_contact_credit[key] = (cell,contact)
            animal.counters["dark_body_contacts"] += 1
            if animal.behavior not in ("hunting","fleeing"):
                return False
        elif contact is None:
            self.animal_contact_credit.pop(key,None)
        if self.ticks%2 and animal.behavior not in ("hunting","fleeing"):
            animal.counters["dark_cautious_ticks"] += 1
            return False
        return True

    def can_enter_animal_cell(self,animal,cell):
        return self.unknown_animal_step(animal,cell) and super().can_enter_animal_cell(animal,cell)

    def move_animal(self,animal,target):
        if self.vision_range(animal.position,animal.species)>=1. or target==animal.position or (animal is self.lion and target in self.shelter):
            return super().move_animal(animal,target)
        origin = animal.position
        edges = self.animal_edges.setdefault(self.animal_identity(animal),set())
        directions = sorted(range(4),key=lambda d:(self.distance(neighbor(origin,d),target),d!=animal.heading,d))
        for d in directions:
            dest = neighbor(origin,d)
            if (origin,dest) in edges:
                continue
            if self.neighbor(origin,d)!=dest or animal is self.lion and dest in self.shelter:
                edges.add((origin,dest))
                animal.counters["dark_solid_contacts"] += 1
                return
            if self.can_enter_animal_cell(animal,dest):
                animal.position,animal.heading = dest,d
                animal.fatigue = clip(animal.fatigue+.0015)
                animal.counters["moves"] += 1
                self.emit_sound(dest,1. if animal is self.lion else .25)
            return

    def sheep_options(self,sheep):
        if self.vision_range(sheep.position,"sheep")>=1.:
            return super().sheep_options(sheep)
        edges = self.animal_edges.get(sheep.identity,set())
        return [neighbor(sheep.position,d) for d in range(4) if (sheep.position,neighbor(sheep.position,d)) not in edges]

    def move_sheep(self,sheep,cell):
        if self.vision_range(sheep.position,"sheep")<1. and cell!=sheep.position:
            d = self.bearing(sheep.position,cell)
            if self.neighbor(sheep.position,d)!=cell:
                self.animal_edges.setdefault(sheep.identity,set()).add((sheep.position,cell))
                sheep.counters["dark_solid_contacts"] += 1
                return False
        return super().move_sheep(sheep,cell)

    def fuel_object(self,obj):
        return super().fuel_object(obj) or (obj is not None and obj.kind==DEADWOOD and obj.holder is None)

    def take_fuel(self,obj):
        if obj is not None and obj.kind==DEADWOOD:
            self.deadwood_loaded_kg += obj.mass
        return super().take_fuel(obj)

    def ignite(self,cell,source,index=None):
        fire = super().ignite(cell,source,index)
        if fire is None:
            return None
        fire = NightFlame(**vars(fire))
        self.objects[fire.id] = self.flames[cell] = fire
        self.fire_counts["night_ignitions" if self.conditions()["daylight"]<.1 else "day_ignitions"] += 1
        return fire

    def extinguish(self,fire):
        if fire.id in self.carried_fires:
            self.carried_fires.pop(fire.id)
            if fire.holder is not None and self.hands[fire.holder]==fire.id:
                self.hands[fire.holder] = None
            self.objects.pop(fire.id,None)
            self.fuel_quenched_kg += fire.fuel_kg
            fire.fuel_kg = 0.
            self.fire_counts["extinguished"] += 1
            return
        super().extinguish(fire)

    def settle_fire(self,fire):
        self.carried_fires.pop(fire.id,None)
        fire.height = 0.
        fire.holder = None
        if fire.cell in self.pond_cells:
            self.carried_fires[fire.id] = fire
            self.extinguish(fire)
        elif fire.cell in self.flames:
            other = self.flames[fire.cell]
            other.fuel_kg += fire.fuel_kg
            other.ember = other.ember and fire.ember
            self.objects.pop(fire.id,None)
        else:
            self.flames[fire.cell] = fire
        self.fire_counts["carried_branch_released"] += 1

    def tick_fire(self):
        if self.ticks==self.lightning_tick:
            self.fire_counts["lightning"] += 1
            candidates = sorted({o.cell for o in self.objects.values() if self.fuel_object(o) and o.cell not in self.shelter})
            if candidates:
                self.ignite(self.weather_rng.choice(candidates),"lightning")
        for f in list(self.carried_fires.values()):
            if f.holder is None:
                self.settle_fire(f)
            else:
                f.cell = self.bodies[f.holder].position
        for fire in self.all_fires():
            cell = fire.cell
            if fire.id not in self.carried_fires:
                for obj in list(self.objects.values()):
                    if obj.cell==cell and self.fuel_object(obj):
                        fire.fuel_kg += self.take_fuel(obj)
                        fire.ember = False
            if fire.fuel_kg<.09:
                fire.ember = True
            burned = min(fire.fuel_kg,(.0025 if fire.ember else .009)*(1.+self.wind+2*self.rain))
            fire.fuel_kg -= burned
            self.fuel_consumed_kg += burned
            if fire.fuel_kg<=.001:
                self.extinguish(fire)
                continue
            if self.rain<.2 and self.ticks%6==0 and fire.fuel_kg>.18 and not fire.ember:
                adjacent = sorted({o.cell for o in self.objects.values() if self.fuel_object(o)
                                   and self.distance(cell,o.cell)<=1. and self.line_clear(cell,o.cell)
                                   and o.cell not in self.flames})
                if adjacent and self.weather_rng.random()<.12*self.wind:
                    self.ignite(self.weather_rng.choice(adjacent),"spread")
        self.fire_counts["burning_cell_ticks"] += len(self.flames)
        self.fire_counts["ember_ticks"] += sum(f.ember for f in self.all_fires())
        self.fire_counts["carried_fire_ticks"] += len(self.carried_fires)
        if self.conditions()["daylight"]<.1:
            self.fire_counts["night_burning_ticks"] += len(self.all_fires())

    def apply_object_action(self,index,action):
        held,target = self.held(index),self.refresh_focus(index)
        if action==TAKE and held is None and isinstance(target,NightFlame) and self.reachable(index,target) and target.fuel_kg>.12 and not target.ember:
            mass = min(.18,target.fuel_kg*.4)
            target.fuel_kg -= mass
            branch = NightFlame(self._next_id,FIRE,self.bodies[index].position,mass,.2,holder=index,height=1.,
                                fuel_kg=mass,ignition="transported",created_tick=self.ticks)
            self._next_id += 1
            self.objects[branch.id] = self.carried_fires[branch.id] = branch
            self.hands[index] = branch.id
            self.focus[index] = None
            self.fire_counts["carried_branch_taken"] += 1
            self.experiments[index]["take_attempts"] += 1
            self._effect(index,action,"picked_up",branch)
            return
        if action in (DROP,THROW) and isinstance(held,NightFlame):
            cell = self.bodies[index].position
            if action==THROW:
                cell = self.neighbor(cell,self.bodies[index].heading)
            self.hands[index] = None
            held.cell = cell
            self.settle_fire(held)
            self._effect(index,action,"released",held)
            return
        super().apply_object_action(index,action)

    def step(self,actions):
        before = self.ticks
        origins = [b.position for b in self.bodies]
        result = super().step(actions)
        if self.ticks!=before:
            for i,b in enumerate(self.bodies):
                if not b.alive:
                    continue
                if self.vision_range(b.position)<1.:
                    self.contacts[i]["low_light_ticks"] += 1
                    if b.position!=origins[i]:
                        self.contacts[i]["low_light_moves"] += 1
                        b.memory.remember(b.position,self.food_here(i),self.water_reachable_from(b.position),self.ticks)
        return result

    def contact_summary(self):
        result = super().contact_summary()
        fuel = result["climate_v34"]["fuel"]
        fuel["active_kg"] = sum(f.fuel_kg for f in self.all_fires())
        fuel["conserved"] = abs(fuel["loaded_kg"]-fuel["consumed_kg"]-fuel["quenched_or_residual_kg"]-fuel["active_kg"])<1e-8
        remaining = sum(o.mass for o in self.objects.values() if o.kind==DEADWOOD)
        result["night_v35"] = {"counters":dict(self.night_counts),"fire":dict(self.fire_counts),
                               "carried_flames":[f.snapshot() for f in self.carried_fires.values()],
                               "deadwood":{"initial_kg":self.deadwood_initial_kg,"loaded_kg":self.deadwood_loaded_kg,
                                           "remaining_kg":remaining,"conserved":abs(self.deadwood_initial_kg-self.deadwood_loaded_kg-remaining)<1e-8},
                               "fuel":dict(fuel),
                               "individuals":[{"light":self.perceived_light(b.position),"vision_range_cells":self.vision_range(b.position),
                                               "touched_edges":len(self.touch_edges[i])//2} for i,b in enumerate(self.bodies)]}
        return result


class NightLearner(ClimateLearner):
    def action_weights(self,state):
        weights = super().action_weights(state)
        if state[49].startswith("object:16:") and ":hot:" in state[49] and not state[50]:
            weights[TAKE] = max(weights[TAKE],.35)
        if state[50].startswith("held:16:"):
            weights[DROP] = max(weights[DROP],.35)
        return weights

    def local_options(self,view,session):
        choices = super().local_options(view,session)
        if view.selected_cue.startswith("object:16:") and ":hot:" in view.selected_cue and not view.held_cue and not session.blocked(view,TAKE):
            choices.append(TAKE)
        if view.held_cue.startswith("held:16:") and not session.blocked(view,DROP):
            choices.append(DROP)
        return list(dict.fromkeys(choices))

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v35-night"}
