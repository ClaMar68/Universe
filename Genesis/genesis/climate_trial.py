from collections import Counter
from dataclasses import dataclass, field
from math import cos, sin, pi
from random import Random

from .experiment import KINDS, STICK, ROCK, LOOSE_FOOD, FRUIT, PhysicalObject, STRIKE, INSPECT, FOCUS
from .food_chain_trial import FoodChainHabitat, FoodChainLearner, FoodChainSession, FoodChainPerception, DAY_TICKS, CARCASS, Sheep
from .fauna import MEAT
from .water_trial import POUR, Vessel
from .innovation_trial import NaturalPart, MaterialAssembly, WORK
from .learning import clip
from .planning import Goal
from .state_trial import object_cue
from .fear_trial import CAUTION_THRESHOLD

FIRE = 16
KINDS[FIRE] = "flame"
SEASONS = ("spring", "summer", "autumn", "winter")
DAY_LENGTHS = (12., 16., 12., 8.)
TEMPERATURES = ((5., 15.), (16., 28.), (3., 12.), (-8., 2.))


@dataclass(frozen=True)
class ClimateConfig:
    season_days: int = 7

    def __post_init__(self):
        if type(self.season_days) is not int or self.season_days < 1:
            raise ValueError("Season duration must be a positive number of days")

    def snapshot(self, tick):
        day, part = divmod(tick, DAY_TICKS)
        season, offset = divmod(day, self.season_days)
        index = season % 4
        phase = (offset + part / DAY_TICKS) / self.season_days
        blend = .5 - .5 * cos(pi * phase)
        nxt = (index + 1) % 4
        length = DAY_LENGTHS[index] + (DAY_LENGTHS[nxt] - DAY_LENGTHS[index]) * blend
        low, high = (a + (b-a)*blend for a,b in zip(TEMPERATURES[index], TEMPERATURES[nxt]))
        hour = part * 24 / DAY_TICKS
        sunrise, sunset = 12-length/2, 12+length/2
        solar = max(0., sin(pi*(hour-sunrise)/length)) if sunrise < hour < sunset else 0.
        temperature = low + (high-low)*(.5+.5*cos(2*pi*(hour-15)/24))
        return {"year":season//4+1, "day_of_year":day%(4*self.season_days)+1,
                "season":SEASONS[index], "season_day":offset+1, "hour":hour,
                "daylight":solar, "sunrise":sunrise, "sunset":sunset, "temperature_c":temperature}


@dataclass
class Flame(PhysicalObject):
    fuel_kg: float = 0.
    ignition: str = "natural"
    created_tick: int = 0

    @property
    def material_cue(self):
        return "glowing:hot"

    def snapshot(self):
        return super().snapshot() | {"fuel_kg":round(self.fuel_kg,5),"ignition":self.ignition,
                                     "created_tick":self.created_tick}


@dataclass(frozen=True)
class ClimatePerception(FoodChainPerception):
    thermal_discomfort: float
    local_temperature: float
    light_level: float


class ClimateHabitat(FoodChainHabitat):
    revision = "34"

    def __init__(self, seed, *, climate=None, **kwargs):
        self.climate = climate or ClimateConfig()
        self.weather_rng = Random(seed ^ 0x34C11)
        self.weather_day = -1
        self.rain = 0.
        self.wind = 0.
        self.lightning_tick = None
        self.flames = {}
        self.friction = {}
        self.burned_solid_kg = 0.
        self.burned_natural_kg = 0.
        self.fire_counts = Counter()
        self.fuel_loaded_kg = 0.
        self.fuel_consumed_kg = 0.
        self.fuel_quenched_kg = 0.
        self.climate_counts = Counter()
        self.thermal_counts = [Counter(), Counter()]
        self.core_temperatures = [37., 37.]
        self.stored_ages = {}
        self.plant_spoiled = 0
        self.last_growth_day = 0
        super().__init__(seed, **kwargs)
        self.base_capacity = dict(self.natural_capacity)
        choices = sorted(c for c in self.grass if c not in self.natural_food
                         and all(self.distance(c,other)>1. for other in self.natural_food))
        self.summer_sites = tuple(self.weather_rng.sample(choices,min(3,len(choices))))
        for c in self.summer_sites:
            self.base_capacity[c] = 0
            self.natural_capacity[c] = 0
            self.natural_food[c] = 0
        self.refresh_weather()

    def conditions(self):
        key = (self.ticks,self.rain,self.wind)
        if getattr(self,"_condition_key",None)!=key:
            state = self.climate.snapshot(self.ticks)
            state.update(rain=self.rain, wind=self.wind)
            state["temperature_c"] -= 2*self.rain
            self._condition_key,self._condition_state = key,state
        return self._condition_state

    def refresh_weather(self):
        day = self.ticks // DAY_TICKS
        if day == self.weather_day:
            return
        self.weather_day = day
        season = self.climate.snapshot(self.ticks)["season"]
        self.rain = self.weather_rng.uniform(.25, .75) if self.weather_rng.random() < .24 else 0.
        self.wind = self.weather_rng.uniform(.06, .65)
        self.lightning_tick = None
        if season in ("spring", "summer") and self.rain and self.weather_rng.random() < .8:
            self.lightning_tick = day*DAY_TICKS + self.weather_rng.randrange(DAY_TICKS//2, 3*DAY_TICKS//4)
        self.climate_counts["weather_days"] += 1

    def heat_at(self, cell):
        return sum(min(35., f.fuel_kg*65.)/(1.+2.*self.distance(cell,f.cell)**2)
                   for f in self.flames.values() if self.line_clear(cell,f.cell))

    def local_temperature(self, cell):
        c = self.conditions()
        outside = c["temperature_c"]
        if cell in self.shelter:
            outside = .45*outside + .55*15.
        else:
            outside -= 3*c["wind"] + 3*c["rain"]
        return outside + self.heat_at(cell)

    def perceived_light(self, cell):
        ambient = self.conditions()["daylight"]
        fire = min(1., self.heat_at(cell)/10.)
        return max(.06, ambient, fire)

    def visible_cells(self, position, heading):
        visible, nearby = super().visible_cells(position,heading)
        if not hasattr(self,"forest_visibility"):
            return visible,nearby
        light = self.perceived_light(position)
        limit = 1.15 + 5.85*light
        if light >= .94:
            return visible,nearby
        return tuple((cell,d) for cell,d in visible if d<=limit or
                     (d<=5. and self.heat_at(cell)>=3.)),nearby

    def contact(self,index):
        seen,band,heard = super().contact(index)
        b,p = self.bodies[index],self.bodies[1-index]
        if seen!=4 and b.position!=p.position and p.position not in dict(self.visible_cells(b.position,b.heading)[0]):
            return 4,3,heard
        return seen,band,heard

    def discomfort(self,index):
        return min(1.,abs(self.core_temperatures[index]-37.)/2.)

    def metabolic_rates(self,index):
        h,t,f = super().metabolic_rates(index)
        temp = self.local_temperature(self.bodies[index].position)
        return h*(1.+.025*max(0.,18.-temp)),t*(1.+.045*max(0.,temp-26.)),f

    def update_thermal(self, actions):
        rewards = [0.,0.]
        for i,b in enumerate(self.bodies):
            if not b.alive:
                continue
            temp = self.local_temperature(b.position)
            activity = 3. if actions[i] is not None and actions[i]<4 else 0.
            held = self.held(i)
            insulation = min(2., held.area_m2*12.) if isinstance(held,NaturalPart) else 0.
            effective = temp + activity + insulation + (3. if b.resting_on=="bed" else 0.)
            heat_deficit = max(0.,17.-effective)
            heat_excess = max(0.,effective-32.)
            old = self.core_temperatures[i]
            target = 37. - min(6.,heat_deficit*.16) + min(5.,heat_excess*.18)
            new = old + (target-old)*.024
            self.core_temperatures[i] = new
            c = self.thermal_counts[i]
            c["cold_ticks"] += int(effective<17.)
            c["hot_ticks"] += int(effective>32.)
            c["fire_warmth_ticks"] += int(self.heat_at(b.position)>=2.)
            harm = .0016*max(0.,35.-new)+.002*max(0.,new-39.)
            if self.heat_at(b.position)>25.:
                harm += .004
                c["burn_ticks"] += 1
            smoke = sum(.0015*min(1.,f.fuel_kg*3.) for f in self.flames.values()
                        if f.cell in self.shelter and b.position in self.shelter)
            if smoke:
                harm += smoke
                c["smoke_ticks"] += 1
            if harm:
                b.cumulative_damage["temperature"] += harm
                b.health = clip(b.health-harm)
                c["thermal_damage"] += harm
                if not b.alive:
                    b.sleeping = False
                    b.signaling = False
                    b.offer = 0
                    held = self.held(i)
                    if held is not None:
                        held.holder,held.height,held.cell = None,0.,b.position
                        self.hands[i] = None
                    b.resting_on = None
                    self.elevation[i] = 0.
                    self.event("thermal_death",i)
            rewards[i] = .3*(abs(old-37.)-abs(new-37.))-2*harm
        return rewards

    def regrow_food(self):
        day = self.ticks//DAY_TICKS
        if day<=self.last_growth_day:
            return
        for d in range(self.last_growth_day+1,day+1):
            season = self.climate.snapshot(d*DAY_TICKS)["season"]
            if season not in ("spring","summer"):
                continue
            added = 0
            for cell,base in self.base_capacity.items():
                capacity = (6 if cell in self.summer_sites else base*2) if season=="summer" else base
                self.natural_capacity[cell] = max(capacity,self.natural_food[cell])
                amount = min(max(0,capacity-self.natural_food[cell]), 2 if season=="summer" else 1)
                self.natural_food[cell] += amount
                self.food[cell] = self.food.get(cell,0)+amount
                added += amount
            self.regrowth_cycles += 1
            self.regrown_food += added
            self.regrowth_log.append({"tick":d*DAY_TICKS,"portions":added,"season":season})
            if added:
                self.event("natural_food_regrowth")
                self.events[-1].update(tick=d*DAY_TICKS,portions=added)
        self.last_growth_day = day

    def regrow_grass(self):
        day = self.ticks//DAY_TICKS
        if day<=self.grass_growth_cycle:
            return
        growth = sum(self.grass_daily_growth_g*(2 if s=="summer" else 1) for d in
                     range(self.grass_growth_cycle+1,day+1)
                     if (s:=self.climate.snapshot(d*DAY_TICKS)["season"]) in ("spring","summer"))
        for cell, amount in self.grass.items():
            added = min(self.grass_capacity_g-amount,growth)
            self.grass[cell] += added
            self.grown_grass_g += added
        self.grass_growth_cycle = day

    def age_plant_stores(self):
        entries = {}
        for cell,amount in self.food.items():
            count = amount-self.natural_food.get(cell,0)
            if count>0:
                entries[("cell",cell)] = (count,cell,None)
        for obj in self.objects.values():
            if obj.portions and (obj.kind==LOOSE_FOOD or obj.kind==FRUIT and obj.parent is None):
                entries[("object",obj.id)] = (obj.portions,obj.cell,obj)
        for key in list(self.stored_ages):
            if key not in entries:
                del self.stored_ages[key]
        for key,(count,cell,obj) in entries.items():
            old = self.stored_ages.get(key,[])
            old = old[-count:] if len(old)>count else old+[0.]*(count-len(old))
            temperature = self.local_temperature(cell)
            rate = max(.08,min(3.,2**((temperature-15.)/10.)))
            ages = [a+rate for a in old]
            spoiled = sum(a>=5*DAY_TICKS for a in ages)
            self.stored_ages[key] = [a for a in ages if a<5*DAY_TICKS]
            if spoiled:
                if obj is None:
                    self.food[cell] -= spoiled
                else:
                    obj.portions -= spoiled
                self.plant_spoiled += spoiled
                self.event("stored_food_spoiled")
                self.events[-1].update(portions=spoiled,tick=self.ticks)

    def natural_mass(self):
        return super().natural_mass()+self.burned_natural_kg

    def solid_material_mass(self):
        return super().solid_material_mass()+self.burned_solid_kg

    def fuel_object(self,obj):
        return (obj is not None and obj.holder is None and obj.portable and obj.height==0.
                and not obj.portions and not isinstance(obj,MaterialAssembly)
                and (obj.kind==STICK or isinstance(obj,NaturalPart)))

    def take_fuel(self,obj):
        if not self.fuel_object(obj):
            return 0.
        mass = obj.mass
        if isinstance(obj,NaturalPart):
            self.burned_natural_kg += mass
        else:
            from .comfort_trial import MaterialObject
            if isinstance(obj,MaterialObject):
                self.burned_solid_kg += mass
        del self.objects[obj.id]
        self.fire_counts["fuel_objects"] += 1
        self.fuel_loaded_kg += mass
        return mass

    def ignite(self,cell,source,index=None):
        if cell in self.pond_cells or cell in self.flames:
            return None
        candidates = [o for o in self.objects.values() if self.fuel_object(o) and o.cell==cell]
        if not candidates or self.rain>.7:
            return None
        fuel = self.take_fuel(min(candidates,key=lambda o:o.id))
        obj = Flame(self._next_id,FIRE,cell,0.,0.,portable=False,fuel_kg=fuel,
                    ignition=source,created_tick=self.ticks)
        self._next_id += 1
        self.flames[cell] = obj
        self.objects[obj.id] = obj
        self.fire_counts["ignitions_"+source] += 1
        self.event("ignition",index)
        self.events[-1].update(object_id=obj.id,object_kind="flame",source=source,cell=list(cell))
        return obj

    def extinguish(self,fire):
        if self.flames.pop(fire.cell,None) is None:
            return
        self.objects.pop(fire.id,None)
        self.fuel_quenched_kg += fire.fuel_kg
        fire.fuel_kg = 0.
        self.fire_counts["extinguished"] += 1
        self.event("flame_extinguished")

    def tick_fire(self):
        if self.ticks==self.lightning_tick:
            self.fire_counts["lightning"] += 1
            candidates = sorted({o.cell for o in self.objects.values() if self.fuel_object(o) and o.cell not in self.shelter})
            if candidates:
                self.ignite(self.weather_rng.choice(candidates),"lightning")
        for cell,fire in list(self.flames.items()):
            for obj in list(self.objects.values()):
                if obj.cell==cell and self.fuel_object(obj):
                    fire.fuel_kg += self.take_fuel(obj)
            burned = min(fire.fuel_kg,.012*(1.+self.wind+3*self.rain))
            fire.fuel_kg -= burned
            self.fuel_consumed_kg += burned
            if fire.fuel_kg<=.001:
                self.extinguish(fire)
                continue
            if self.rain<.2 and self.ticks%6==0 and fire.fuel_kg>.18:
                adjacent = sorted({o.cell for o in self.objects.values() if self.fuel_object(o)
                                   and self.distance(cell,o.cell)<=1. and self.line_clear(cell,o.cell)
                                   and o.cell not in self.flames})
                if adjacent and self.weather_rng.random()<.12*self.wind:
                    self.ignite(self.weather_rng.choice(adjacent),"spread")
        self.fire_counts["burning_cell_ticks"] += len(self.flames)

    def apply_object_action(self,index,action):
        held,target = self.held(index),self.refresh_focus(index)
        cell = self.bodies[index].position
        if (action==POUR and isinstance(held,Vessel) and held.water_ml
                and isinstance(target,Flame) and self.reachable(index,target) and not self.elevation[index]):
            amount = held.water_ml
            self.water_individuals[index]["pour_attempts"] += 1
            self.spill(held,index,action)
            quenched = min(target.fuel_kg,amount/1000.*1.8)
            target.fuel_kg -= quenched
            self.fuel_quenched_kg += quenched
            self.fire_counts["water_quench_ml"] += amount
            self._effect(index,action,"thermal_quenched",target)
            if target.fuel_kg<=.001:
                self.extinguish(target)
            return
        if (action==WORK and held is not None and target is not None and self.reachable(index,target)
                and held.kind==STICK and target.kind==STICK and target.portable
                and not isinstance(target,MaterialAssembly) and not self.elevation[index]):
            key = (held.id,target.id,index)
            previous,last = self.friction.get(key,(0.,-100))
            progress = max(0.,previous-.4*max(0,self.ticks-last-1)) + (1.-.7*self.rain)
            self.friction[key] = (progress,self.ticks)
            self.bodies[index].fatigue += .005
            self.tech_effect(index,action,"material_work_progress",target,object_cue(target),object_cue(target))
            if progress>=4.:
                fire = self.ignite(cell,"friction",index)
                if fire:
                    self.tech_effect(index,action,"thermal_ignition",fire,"",object_cue(fire))
                    self.friction.pop(key,None)
            return
        super().apply_object_action(index,action)

    def _impact(self,index,action,target,energy):
        held = self.held(index)
        candidate = (action==STRIKE and held is not None and held.kind==ROCK and target.kind==ROCK and energy>2.)
        super()._impact(index,action,target,energy)
        if candidate and self.rain<.3 and self.weather_rng.random()<.075:
            self.fire_counts["spark_events"] += 1
            self._effect(index,action,"spark_observed",target)
            fire = self.ignite(target.cell,"impact",index)
            if fire:
                self._effect(index,action,"thermal_ignition",fire)

    def human_or_cat_prey(self):
        target = super().human_or_cat_prey()
        if target is not None and self.heat_at(target[0].position)>=8.:
            self.lion.counters["avoided_heat"] += 1
            return None
        return target

    def lion_attack(self,prey,index,feedback):
        if self.heat_at(prey.position)>=8.:
            return
        before = self.lion.counters["attacks"]
        super().lion_attack(prey,index,feedback)
        if self.lion.counters["attacks"]>before:
            self.lion.fatigue = clip(self.lion.fatigue+.11)
            self.lion.hunger = clip(self.lion.hunger+.008)
            self.lion.cooldown = max(self.lion.cooldown,18)

    def should_wander(self,animal):
        if animal is self.lion and self.conditions()["daylight"]>.5 and animal.hunger<.75 and animal.position in self.forest_cells:
            return self.ticks%12==0
        return super().should_wander(animal)

    def find_meat(self,animal):
        nearest = super().find_meat(animal)
        if nearest is not None and (animal is not self.lion or self.heat_at(nearest.cell)<8.):
            return nearest
        if animal is self.lion:
            candidates = [o for o in self.objects.values() if o.portions and o.kind in (MEAT,CARCASS)
                          and o.holder is None and o.height==0. and o.cell not in self.shelter
                          and self.distance(animal.position,o.cell)<=7. and self.heat_at(o.cell)<8.]
            if candidates:
                return min(candidates,key=lambda o:(self.distance(animal.position,o.cell),o.id))
        return None

    def move_sheep(self,sheep,cell):
        if self.conditions()["daylight"]<.1 and sheep.behavior=="herd_walking" and self.ticks%2:
            return
        super().move_sheep(sheep,cell)

    def planning_perception(self,index,state):
        view = super().planning_perception(index,state)
        return ClimatePerception(**vars(view),thermal_discomfort=self.discomfort(index),
                                 local_temperature=self.local_temperature(self.bodies[index].position),
                                 light_level=self.perceived_light(self.bodies[index].position))

    def step(self,actions):
        before = self.ticks
        result = super().step(actions)
        if self.ticks==before:
            return result
        self.refresh_weather()
        self.tick_fire()
        self.age_plant_stores()
        thermal = self.update_thermal(actions)
        c = self.conditions()
        self.climate_counts[c["season"]+"_ticks"] += 1
        self.climate_counts["daylight_ticks" if c["daylight"]>.1 else "dark_ticks"] += 1
        if not self.food_regrowth_stats()["conserved"]:
            raise RuntimeError("Seasonal food balance violated")
        return tuple(r+t for r,t in zip(result,thermal))

    def food_regrowth_stats(self):
        result = super().food_regrowth_stats()
        result.update(interval_days=1,interval_ticks=DAY_TICKS,plant_spoiled_portions=self.plant_spoiled,
                      conserved=self.food_remaining()+sum(c["food_eaten"] for c in self.contacts)
                      +self.animal_rations_eaten+self.tissue_counts["spoiled"]+self.plant_spoiled==result["total_food_supplied"])
        return result

    def contact_summary(self):
        return super().contact_summary() | {"climate_v34":{
            "season_days":self.climate.season_days,"year_days":4*self.climate.season_days,
            "conditions":self.conditions(),"counters":dict(self.climate_counts),
            "fire":dict(self.fire_counts),"active_flames":[f.snapshot() for f in self.flames.values()],
            "fuel":{"loaded_kg":self.fuel_loaded_kg,"consumed_kg":self.fuel_consumed_kg,
                    "quenched_or_residual_kg":self.fuel_quenched_kg,"active_kg":sum(f.fuel_kg for f in self.flames.values()),
                    "conserved":abs(self.fuel_loaded_kg-self.fuel_consumed_kg-self.fuel_quenched_kg-sum(f.fuel_kg for f in self.flames.values()))<1e-8},
            "solid_fuel_input_kg":self.burned_solid_kg,"natural_fuel_input_kg":self.burned_natural_kg,
            "plant_spoiled_portions":self.plant_spoiled,"summer_food_sites":[list(c) for c in self.summer_sites],
            "individuals":[{"core_temperature_c":t,"discomfort":self.discomfort(i),"counters":dict(self.thermal_counts[i])}
                           for i,t in enumerate(self.core_temperatures)]}}


@dataclass
class ClimateSession(FoodChainSession):
    local_heat: dict = field(default_factory=dict)
    thermal_observations: Counter = field(default_factory=Counter)
    flame_probes: set = field(default_factory=set)
    last_thermal_probe: int = -100
    seen_flames: dict = field(default_factory=dict)

    def perceive(self,view):
        super().perceive(view)
        if isinstance(view,ClimatePerception) and view.awake:
            for obj in view.objects:
                if obj.tick==view.tick and obj.cue.startswith("object:16:"):
                    previous=self.seen_flames.get(obj.oid)
                    if previous is None:
                        self.seen_flames[obj.oid]=[view.tick,view.tick,1]
                    elif previous[1]!=view.tick:
                        previous[1]=view.tick
                        previous[2]+=1

    def transition(self,before,action,after):
        super().transition(before,action,after)
        if not isinstance(after,ClimatePerception):
            return
        if action<4 or action==6:
            relief = before.thermal_discomfort-after.thermal_discomfort
            if before.thermal_discomfort>.04:
                key = after.position
                samples,mean,_ = self.local_heat.get(key,(0,0.,0))
                self.local_heat[key] = (samples+1,mean+(relief-mean)/(samples+1),after.tick)
                self.thermal_observations["relief" if relief>0. else "non_relief"] += 1
        if after.selected_id is not None and action==INSPECT and after.selected_cue.startswith("object:16:"):
            self.flame_probes.add(after.selected_id)

    def climate_snapshot(self):
        return {"experienced_sites":[{"cell":list(c),"samples":n,"mean_relief":r,"last_tick":t}
                                     for c,(n,r,t) in sorted(self.local_heat.items())],
                "thermal_observations":dict(self.thermal_observations),"investigated_luminous_objects":sorted(self.flame_probes),
                "visible_luminous_objects":[{"id":oid,"first_tick":v[0],"last_tick":v[1],"observations":v[2]} for oid,v in sorted(self.seen_flames.items())]}

    def snapshot(self):
        return super().snapshot() | {"climate_v34":self.climate_snapshot()}


class ClimateLearner(FoodChainLearner):
    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session = ClimateSession()

    @staticmethod
    def working_pair(selected,held):
        return bool(selected and held and selected.endswith(":solid") and held.endswith(":solid"))

    def action_weights(self,state):
        weights = super().action_weights(state)
        if self.working_pair(state[49],state[50]):
            weights[WORK] = max(weights[WORK], .45)
        return weights

    def local_options(self,view,session):
        choices = super().local_options(view,session)
        if self.working_pair(view.selected_cue,view.held_cue) and not session.blocked(view,WORK):
            choices.append(WORK)
        return list(dict.fromkeys(choices))

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if (isinstance(view,ClimatePerception) and isinstance(session,ClimateSession) and view.awake
                and not view.elevated and view.noticed_threat is None and view.fear<CAUTION_THRESHOLD
                and max(view.needs)<.7 and not session.trip and not session.food_trip
                and not session.pending_sequence and view.tick-session.last_thermal_probe>=4):
            session.perceive(view)
            paths = session.paths(view)
            if view.thermal_discomfort>.13:
                sites = [(c,n,r) for c,(n,r,t) in session.local_heat.items()
                         if n>=2 and r>.001 and c in paths and view.tick-t<2*DAY_TICKS]
                if sites:
                    c,_,_ = max(sites,key=lambda a:a[2]/(1.+paths[a[0]][0]))
                    route = paths[c][1]
                    if self.safe_route(view,route):
                        session.last_thermal_probe = view.tick
                        session.thermal_observations["learned_relief_choices"] += 1
                        return self.select(session,Goal(c,"experienced_relief",6,"thermal_experience"),route,"thermal_experience")
            if training and rng.random()<.20*self.drives.curiosity:
                for obj in view.objects:
                    if (obj.oid not in session.flame_probes and obj.cue.startswith("object:16:")
                            and obj.tick==view.tick and obj.cell in paths):
                        route = paths[obj.cell][1]
                        action = INSPECT if view.selected_id==obj.oid else FOCUS
                        if self.safe_route(view,route) and not (not route and session.blocked(view,action)):
                            session.last_thermal_probe = view.tick
                            return self.select(session,Goal(obj.cell,obj.cue,action,"visible_novelty"),route,"visible_novelty")
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v34-climate","climate_v34":self.session.climate_snapshot()}
