from collections import Counter
from dataclasses import dataclass, field
from math import hypot
from random import Random

from .causal_trial import CausalHabitat
from .experiment import PhysicalObject, KINDS, TAKE, FOCUS, INSPECT, FRUIT
from .fauna import Animal, MEAT, TOUCH_ANIMAL, OFFER_FOOD
from .innovation_trial import InnovationHabitat, InnovationLearner, InnovationPerception, InnovationSession
from .learning import clip, METABOLIC_MINUTES_PER_TICK
from .state_trial import object_cue
from .planning import Goal
from .fear_trial import CAUTION_THRESHOLD

DAY_TICKS = 1440 // METABOLIC_MINUTES_PER_TICK
GESTATION_TICKS = 5 * DAY_TICKS
MATURITY_TICKS = 14 * DAY_TICKS
NURSING_TICKS = 3 * DAY_TICKS
PORTION_GRAMS = 250
CARCASS, LIVE_SHEEP = 14, 15
KINDS.update({CARCASS:"animal_remains", LIVE_SHEEP:"sheep"})
FRESH_TICKS = DAY_TICKS
SPOIL_TICKS = 3 * DAY_TICKS


@dataclass
class Sheep(Animal):
    uid: int = 0
    sex: str = "female"
    age_ticks: int = MATURITY_TICKS
    mass_kg: float = 50.
    mother_id: int | None = None
    father_id: int | None = None
    due_tick: int | None = None
    sire_id: int | None = None
    next_breed_tick: int = 0
    last_human_threat: tuple | None = None
    threat_until: int = -1
    last_grass_cell: tuple | None = None
    proxy_id: int | None = None
    death_recorded: bool = False

    @property
    def identity(self):
        return f"sheep-{self.uid}"

    @property
    def mature(self):
        return self.age_ticks >= MATURITY_TICKS and self.mass_kg>=35.

    def snapshot(self,shelter):
        return super().snapshot(shelter) | {"id":self.identity,"uid":self.uid,"sex":self.sex,
                "age_ticks":self.age_ticks,"mass_kg":round(self.mass_kg,4),
                "mature":self.mature,"mother_id":self.mother_id,"father_id":self.father_id,
                "pregnant":self.due_tick is not None,"due_tick":self.due_tick}


@dataclass
class AnimalProxy(PhysicalObject):
    sheep_id: int = 0

    @property
    def material_cue(self):
        return "living_animal"

    def snapshot(self):
        return super().snapshot() | {"animal_id":f"sheep-{self.sheep_id}"}


@dataclass
class Carcass(PhysicalObject):
    source: str = "sheep"
    animal_id: str = ""
    created_tick: int = 0
    origin_id: int = 0
    initial_portions: int = 0
    aged: bool = False
    human_accessible: bool = True

    @property
    def material_cue(self):
        return "remains:aged" if self.aged else "remains:fresh"

    def snapshot(self):
        return super().snapshot() | {"source":self.source,"animal_id":self.animal_id,
                "created_tick":self.created_tick,"origin_id":self.origin_id,
                "initial_portions":self.initial_portions,"aged":self.aged,
                "human_accessible":self.human_accessible}


@dataclass
class TissuePiece(PhysicalObject):
    origin_id: int = 0
    created_tick: int = 0
    aged: bool = False

    @property
    def material_cue(self):
        return "tissue:aged" if self.aged else "tissue:fresh"

    def snapshot(self):
        return super().snapshot() | {"origin_id":self.origin_id,"created_tick":self.created_tick,
                                    "aged":self.aged}


@dataclass(frozen=True)
class FoodChainPerception(InnovationPerception):
    animal_feeding_witness: tuple | None
    tissue_consumption: tuple | None


class FoodChainHabitat(InnovationHabitat):
    revision = "33"
    grass_capacity_g = 1800
    grass_daily_growth_g = 120
    gestation_ticks = GESTATION_TICKS
    maturity_ticks = MATURITY_TICKS

    def __init__(self,seed,**kwargs):
        super().__init__(seed,**kwargs)
        self.herd_rng = Random(seed ^ 0x33A815)
        self.sheep = []
        self.sheep_by_id = {}
        self.next_sheep_id = 1
        self.herd_counts = Counter()
        self.tissue_counts = Counter()
        self.tissue_individuals = [Counter(),Counter()]
        self.tissue_by_origin = {}
        self.lion_meal = None
        self.lion_sheep_target = None
        self.feeding_witness = [None,None]
        self.last_tissue_consumption = [None,None]
        self.grass = {c:self.grass_capacity_g for c in sorted(self.clearing-self.pond_cells-self.boulder_cells-self.shelter)}
        self.initial_grass_g = sum(self.grass.values())
        self.grown_grass_g = 0
        self.grazed_grass_g = 0
        self.grass_growth_cycle = 0
        candidates = sorted(c for c in self.grass if not self.water_reachable_from(c)
                            and all(hypot(c[0]-b.position[0],c[1]-b.position[1])>=2. for b in self.bodies))
        anchor = self.herd_rng.choice(candidates)
        cells = sorted(candidates,key=lambda c:(hypot(c[0]-anchor[0],c[1]-anchor[1]),c))[:8]
        for j,cell in enumerate(cells):
            self.add_sheep(cell,"female" if j%2==0 else "male",age=self.maturity_ticks,
                           mass=round(self.herd_rng.uniform(45.,65.),2))
        self.initial_sheep = len(self.sheep)

    def add_sheep(self,cell,sex,age=0,mass=4.5,mother_id=None,father_id=None):
        uid = self.next_sheep_id
        self.next_sheep_id += 1
        sheep = Sheep("sheep",tuple(cell),heading=self.herd_rng.randrange(4),
                      hunger=.3 if age else .15,thirst=.25 if age else .12,uid=uid,sex=sex,
                      age_ticks=age,mass_kg=mass,mother_id=mother_id,father_id=father_id,last_grass_cell=tuple(cell) if cell in self.grass else None)
        proxy = AnimalProxy(self._next_id,LIVE_SHEEP,sheep.position,mass,.12,
                            portable=False,sheep_id=uid)
        self._next_id += 1
        sheep.proxy_id = proxy.id
        self.objects[proxy.id] = proxy
        self.sheep.append(sheep)
        self.sheep_by_id[uid] = sheep
        self.animals = (self.cat,self.lion,*self.sheep)
        self.zone_counters[sheep.identity] = Counter()
        self.visited_zones[sheep.identity] = set()
        return sheep

    def sheep_event(self,sheep,kind,**extra):
        self.events.append(dict(tick=self.ticks,kind=kind,actor=None,target=None,
                                animal=sheep.identity,**extra))

    def depleted(self,obj):
        if isinstance(obj,Carcass):
            return not obj.human_accessible or obj.portions<=0
        return super().depleted(obj)

    def make_carcass(self,source,identity,cell,mass,human_accessible):
        portions = max(1,int(mass*.42*1000/PORTION_GRAMS))
        oid = self._next_id
        obj = Carcass(oid,CARCASS,tuple(cell),mass,.12,portions=portions,portable=False,
                      source=source,animal_id=identity,created_tick=self.ticks,origin_id=oid,
                      initial_portions=portions,human_accessible=human_accessible)
        self._next_id += 1
        self.objects[oid] = obj
        self.tissue_by_origin[oid] = Counter(supplied=portions)
        self.tissue_counts["supplied"] += portions
        self.tissue_counts["supplied_"+source] += portions
        self.events.append(dict(tick=self.ticks,kind="carcass_created",actor=None,target=None,
                                animal=identity,object_id=oid,portions=portions))
        return obj

    def sheep_died(self,sheep,cause):
        if sheep.death_recorded:
            return
        sheep.health = 0.
        sheep.behavior = "dead"
        sheep.death_recorded = True
        sheep.due_tick = None
        sheep.sire_id = None
        self.objects.pop(sheep.proxy_id,None)
        self.make_carcass("sheep",sheep.identity,sheep.position,sheep.mass_kg,True)
        self.herd_counts["deaths"] += 1
        self.herd_counts["deaths_"+cause] += 1
        self.sheep_event(sheep,"sheep_died",cause=cause)

    def on_lion_kill(self,prey,index):
        if isinstance(prey,Sheep):
            self.sheep_died(prey,"lion")
        else:
            source = "human" if index is not None else prey.species
            identity = ("Adam" if index==0 else "Eva") if index is not None else prey.species
            mass = 65. if index is not None else 4.
            self.make_carcass(source,identity,prey.position,mass,False)

    def human_or_cat_prey(self):
        other = super().human_or_cat_prey()
        lion = self.lion
        sheep = [s for s in self.sheep if s.alive and hypot(s.position[0]-lion.position[0],s.position[1]-lion.position[1])<=4.
                 and self.line_clear(lion.position,s.position)
                 and s.position not in self.shelter]
        target = min(sheep,key=lambda s:(self.distance(lion.position,s.position),s.uid),default=None)
        if target is not None and (other is None or self.distance(lion.position,target.position)<=self.distance(lion.position,other[0].position)+1.5):
            self.lion_sheep_target = target.uid
            self.lion_tracked = None
            self.lion_last_seen = (target.position,self.ticks)
            return target,None
        self.lion_sheep_target = None
        return other

    def move_animal(self,animal,target):
        sheep = self.sheep_by_id.get(self.lion_sheep_target) if hasattr(self,"sheep_by_id") else None
        if animal is self.lion and animal.behavior=="hunting" and sheep and sheep.alive and target==sheep.position:
            if self.encounter_tick==self.ticks:
                return
            self.encounter_tick = self.ticks
            self.encounter_count += 1
            for _ in range(2):
                origin = animal.position
                CausalHabitat.move_animal(self,animal,target)
                if animal.position==origin:
                    break
                self.lion_burst_cells += 1
                self.emit_sound(animal.position,1.)
                if animal.position==target:
                    break
            return
        super().move_animal(animal,target)

    def animal_food_threshold(self,animal):
        if animal is self.lion and self.lion_meal is not None:
            return .16
        return super().animal_food_threshold(animal)

    def find_meat(self,animal):
        if animal is not self.lion and animal is not self.cat:
            return None
        meal = self.objects.get(self.lion_meal) if animal is self.lion else None
        candidates = [o for o in self.objects.values() if o.kind in (MEAT,CARCASS) and o.portions>0
                      and o.holder is None and o.height==0.
                      and not (animal is self.lion and o.cell in self.shelter)
                      and self.distance(animal.position,o.cell)<=5.
                      and self.line_clear(animal.position,o.cell)]
        if meal in candidates:
            return meal
        return min(candidates,key=lambda o:(self.distance(animal.position,o.cell),o.id),default=None)

    def record_tissue_removal(self,obj,count,key):
        if not isinstance(obj,(Carcass,TissuePiece)):
            return
        self.tissue_counts[key] += count
        self.tissue_by_origin[obj.origin_id][key] += count
        obj.mass = max(0.,obj.mass-count*PORTION_GRAMS/1000.)

    def feed_animal(self,animal,obj):
        if not obj.portions or animal is not self.lion and animal is not self.cat:
            return
        if animal is self.lion:
            obj.portions -= 1
            self.animal_rations_eaten += 1
            animal.counters["meat_eaten"] += 1
            animal.hunger = clip(animal.hunger-.04)
            animal.behavior = "eating"
            self.lion_meal = obj.id if obj.portions and animal.hunger>.16 else None
        else:
            super().feed_animal(animal,obj)
        self.record_tissue_removal(obj,1,animal.species+"_eaten")
        if isinstance(obj,(Carcass,TissuePiece)) and obj.aged:
            animal.health = clip(animal.health-.002)
        if isinstance(obj,Carcass) and not obj.human_accessible:
            return
        for i,b in enumerate(self.bodies):
            if (b.alive and not b.sleeping and animal.position in dict(self.visible_cells(b.position,b.heading)[0])
                    and obj.cell in dict(self.visible_cells(b.position,b.heading)[0])
                    and self.line_clear(b.position,obj.cell)):
                self.feeding_witness[i] = (self.ticks,animal.species,obj.id,object_cue(obj),obj.cell)
                self.tissue_individuals[i]["visible_animal_feeding_events"] += 1

    def tick_animal(self,animal,feedback):
        if animal is self.lion and self.lion_meal is not None:
            obj = self.objects.get(self.lion_meal)
            if (not obj or not obj.portions or animal.hunger<=.16 or obj.holder is not None or obj.height!=0.
                    or self.distance(animal.position,obj.cell)>5. or not self.line_clear(animal.position,obj.cell)):
                self.lion_meal = None
        super().tick_animal(animal,feedback)

    def drink_animal(self,animal):
        if not isinstance(animal,Sheep):
            return super().drink_animal(animal)
        desired = 1000 if animal.mature else 350
        amount = self.take_source(desired)
        self.water_totals["animal_drunk_ml"] += amount
        self.herd_counts["water_drunk_ml"] += amount
        return .46*amount/desired

    def move_sheep(self,sheep,cell):
        if cell==sheep.position:
            return False
        if not any(c==cell for _,c in self.animal_neighbors(sheep,sheep.position)):
            return False
        if not self.can_enter_animal_cell(sheep,cell):
            return False
        sheep.heading = self.bearing(sheep.position,cell)
        sheep.position = cell
        sheep.counters["moves"] += 1
        sheep.fatigue = clip(sheep.fatigue+.002)
        return True

    def sheep_options(self,sheep):
        return [cell for _,cell in self.animal_neighbors(sheep,sheep.position)]

    def sync_sheep(self,sheep):
        proxy = self.objects.get(sheep.proxy_id)
        if proxy is not None:
            proxy.cell = sheep.position
            proxy.mass = sheep.mass_kg
        self.visited_zones[sheep.identity].add(sheep.position)
        zone = "clearing" if sheep.position in self.clearing else "forest"
        self.zone_counters[sheep.identity][zone+"_ticks"] += 1

    def sheep_threat(self,sheep):
        lion = self.lion
        return (lion.position if lion.alive and self.distance(sheep.position,lion.position)<=3.
                and self.line_clear(sheep.position,lion.position) else None)

    def sheep_senses_site(self,sheep,cell,limit):
        return self.distance(sheep.position,cell)<=limit and self.line_clear(sheep.position,cell)

    def sheep_should_rest(self,sheep):
        return sheep.fatigue>=.65

    def tick_sheep(self,sheep):
        if not sheep.alive:
            self.sheep_died(sheep,"other")
            return
        sheep.ticks += 1
        sheep.age_ticks += 1
        sheep.hunger = clip(sheep.hunger+.00125+(.00035 if sheep.due_tick is not None else 0.))
        sheep.thirst = clip(sheep.thirst+.00145)
        sheep.fatigue = clip(sheep.fatigue+.0008)
        options = self.sheep_options(sheep)
        threat = self.sheep_threat(sheep)
        if sheep.threat_until>=self.ticks and sheep.last_human_threat is not None:
            threat = sheep.last_human_threat if threat is None else threat
        mother = self.sheep_by_id.get(sheep.mother_id)
        fed = False
        if self.water_detected_from(sheep.position):
            sheep.memory_water = True
        if threat is not None:
            sheep.behavior = "fleeing"
            if options and (self.ticks+sheep.uid)%2==0:
                target = max(options,key=lambda c:(self.distance(c,threat),c in self.grass,c))
                self.move_sheep(sheep,target)
                sheep.counters["flee_steps"] += 1
        elif sheep.thirst>=.55 and sheep.memory_water:
            sheep.behavior = "seeking_water"
            if self.water_reachable_from(sheep.position):
                relief = self.drink_animal(sheep)
                sheep.thirst = clip(sheep.thirst-relief)
                if relief:
                    sheep.counters["water_drunk"] += 1
                    sheep.behavior="drinking"
            elif options and self.ticks%3==sheep.uid%3:
                target = self.animal_water_target(sheep)
                self.move_animal(sheep,target)
        elif self.sheep_should_rest(sheep):
            sheep.behavior = "resting"
            sheep.fatigue = clip(sheep.fatigue-.026)
        elif sheep.age_ticks<NURSING_TICKS:
            if mother is None or not mother.alive:
                sheep.behavior = "seeking_mother"
                sheep.fatigue = clip(sheep.fatigue-.005)
            elif sheep.hunger>=.35 and self.distance(sheep.position,mother.position)<=1. and mother.hunger<.80:
                mother.hunger = clip(mother.hunger+.045)
                mother.thirst = clip(mother.thirst+.025)
                sheep.hunger = clip(sheep.hunger-.17)
                sheep.behavior = "nursing"
                sheep.counters["nursing_feeds"] += 1
                fed = True
            elif self.distance(sheep.position,mother.position)>1. and options:
                sheep.behavior = "following_mother"
                self.move_sheep(sheep,min(options,key=lambda c:(self.distance(c,mother.position),c)))
            else:
                sheep.behavior = "resting"
                sheep.fatigue = clip(sheep.fatigue-.008)
        elif sheep.hunger>=.36 and self.grass.get(sheep.position,0)>0:
            amount = min(self.grass[sheep.position],250 if sheep.mature else 100)
            self.grass[sheep.position] -= amount
            self.grazed_grass_g += amount
            sheep.counters["grass_eaten_g"] += amount
            sheep.hunger = clip(sheep.hunger-.16*amount/(250 if sheep.mature else 100))
            sheep.behavior = "grazing"
            sheep.last_grass_cell = sheep.position
            fed = True
        elif sheep.hunger>=.42 and options and (self.ticks+sheep.uid)%3==0:
            candidates = [cell for cell,amount in self.grass.items() if amount>0
                          and self.sheep_senses_site(sheep,cell,4.)]
            target = min(candidates,key=lambda c:(self.distance(sheep.position,c),c),default=sheep.last_grass_cell)
            if target is not None and target!=sheep.position:
                sheep.behavior = "seeking_grass"
                self.move_animal(sheep,target)
            else:
                sheep.behavior = "herd_walking"
                self.move_sheep(sheep,self.herd_rng.choice(options))
        else:
            sheep.behavior = "resting"
            sheep.fatigue = clip(sheep.fatigue-.005)
            if (self.ticks+sheep.uid)%5==0 and options:
                others = [s for s in self.sheep if s is not sheep and s.alive and self.sheep_senses_site(sheep,s.position,6.)]
                center = (sum(s.position[0] for s in others)/len(others),sum(s.position[1] for s in others)/len(others)) if others else sheep.position
                def score(cell):
                    dist = self.distance(cell,center)
                    grass = self.grass.get(cell,0)/self.grass_capacity_g
                    occupied = sum(s.position==cell for s in others)
                    return (.9*grass if sheep.hunger>.3 else .15*grass)-.16*dist-.40*occupied+.25*self.herd_rng.random()
                target = max(options,key=score)
                sheep.behavior = "herd_walking"
                self.move_sheep(sheep,target)
        if fed and not sheep.mature and sheep.health>.5:
            sheep.mass_kg = min(50.,sheep.mass_kg+(.9 if sheep.age_ticks<NURSING_TICKS else 1.15))
        damage = {"hunger":.0008*max(0.,sheep.hunger-.85)/.15,
                  "thirst":.0035*max(0.,sheep.thirst-.85)/.15,
                  "fatigue":.0005*max(0.,sheep.fatigue-.95)/.05}
        sheep.damage.update(damage)
        sheep.health = clip(sheep.health-sum(damage.values())+(.0004 if max(sheep.hunger,sheep.thirst,sheep.fatigue)<.6 else 0.))
        if not sheep.alive:
            self.sheep_died(sheep,max(damage,key=damage.get))
        else:
            self.sync_sheep(sheep)

    def breed_sheep(self):
        for ewe in list(self.sheep):
            if not ewe.alive or ewe.due_tick is None or self.ticks<ewe.due_tick:
                continue
            sire = ewe.sire_id
            ewe.due_tick,ewe.sire_id = None,None
            ewe.next_breed_tick = self.ticks+DAY_TICKS
            lamb = self.add_sheep(ewe.position,self.herd_rng.choice(("female","male")),
                                 mother_id=ewe.uid,father_id=sire)
            self.herd_counts["births"] += 1
            ewe.counters["births"] += 1
            self.sheep_event(lamb,"sheep_born",mother=ewe.identity,father=f"sheep-{sire}")
        if self.ticks%12:
            return
        def eligible(s):
            return s.alive and s.mature and s.age_ticks>=self.maturity_ticks and s.health>=.65 and s.hunger<.70 and s.thirst<.70 and s.fatigue<.75 and s.behavior!="fleeing" and self.ticks>=s.next_breed_tick
        reserved = {s.sire_id for s in self.sheep if s.alive and s.due_tick is not None}
        males = [s for s in self.sheep if s.sex=="male" and eligible(s) and s.uid not in reserved]
        for ewe in self.sheep:
            if ewe.sex!="female" or ewe.due_tick is not None or not eligible(ewe):
                continue
            near = [m for m in males if self.distance(ewe.position,m.position)<=1.5 and self.line_clear(ewe.position,m.position)]
            if not near:
                continue
            sire = min(near,key=lambda m:(self.distance(ewe.position,m.position),m.uid))
            males.remove(sire)
            ewe.sire_id = sire.uid
            ewe.due_tick = self.ticks+self.gestation_ticks
            self.herd_counts["conceptions"] += 1
            self.sheep_event(ewe,"sheep_conceived",father=sire.identity,due_tick=ewe.due_tick)

    def regrow_grass(self):
        cycle = self.ticks//DAY_TICKS
        if cycle<=self.grass_growth_cycle:
            return
        for cell,amount in self.grass.items():
            added = min(self.grass_capacity_g-amount,self.grass_daily_growth_g*(cycle-self.grass_growth_cycle))
            self.grass[cell] += added
            self.grown_grass_g += added
        self.grass_growth_cycle = cycle

    def _impact(self,index,action,target,energy):
        if isinstance(target,AnimalProxy):
            sheep = self.sheep_by_id.get(target.sheep_id)
            if sheep is not None and sheep.alive and energy>0:
                damage = min(.22,energy/(max(4.,sheep.mass_kg)*5.))
                sheep.health = clip(sheep.health-damage)
                sheep.damage["contact"] += damage
                sheep.last_human_threat = self.bodies[index].position
                sheep.threat_until = self.ticks+24
                self._effect(index,action,"animal_contact",target)
                self.tissue_individuals[index]["animal_contacts"] += 1
                if not sheep.alive:
                    self.sheep_died(sheep,"human_contact")
            return
        super()._impact(index,action,target,energy)

    def apply_object_action(self,index,action):
        held = self.held(index)
        target = self.refresh_focus(index)
        if (action==TAKE and held is None and isinstance(target,Carcass) and target.human_accessible
                and self.reachable(index,target) and target.portions>0):
            self.experiments[index]["take_attempts"] += 1
            target.portions -= 1
            target.mass = max(0.,target.mass-PORTION_GRAMS/1000.)
            piece = TissuePiece(self._next_id,MEAT,self.bodies[index].position,PORTION_GRAMS/1000.,.12,
                                portions=1,holder=index,height=self.elevation[index]+1.,
                                origin_id=target.origin_id,created_tick=target.created_tick,aged=target.aged)
            self._next_id += 1
            self.objects[piece.id] = piece
            self.hands[index] = piece.id
            self.focus[index] = None
            self.community[index].carrying_from = piece.cell
            self.tissue_individuals[index]["portions_separated"] += 1
            self._effect(index,action,"picked_up",piece)
            return
        if action in (TOUCH_ANIMAL,OFFER_FOOD) and self.elevation[index]==0.:
            pos = self.bodies[index].position
            nearby = [s for s in self.sheep if s.alive and s.position==pos and s.behavior!="fleeing"]
            if nearby and not any(a.alive and a.position==pos for a in (self.cat,self.lion)):
                self.fauna_contacts[index][self.action_names[action]+"_attempts"] += 1
                sheep = min(nearby,key=lambda s:s.uid)
                if action==TOUCH_ANIMAL:
                    sheep.trust[index] = clip(sheep.trust[index]+.02)
                    sheep.counters["human_touch"] += 1
                    self._effect(index,action,"animal_touched",self.objects.get(sheep.proxy_id))
                elif held is not None and held.kind==FRUIT and held.portions and sheep.hunger>.12:
                    held.portions -= 1
                    self.animal_rations_eaten += 1
                    sheep.hunger = clip(sheep.hunger-.16)
                    sheep.trust[index] = clip(sheep.trust[index]+.08)
                    sheep.counters["human_fed"] += 1
                    self._effect(index,action,"animal_fed",held)
                    if not held.portions:
                        held.holder = None
                        self.hands[index] = None
                return
            if any(s.alive and s.position==pos for s in self.sheep) and not any(a.alive and a.position==pos for a in (self.cat,self.lion)):
                self.fauna_contacts[index][self.action_names[action]+"_attempts"] += 1
                return
        super().apply_object_action(index,action)

    def consume_food(self,index):
        held = self.held(index)
        target = self.refresh_focus(index)
        candidates = [o for o in (held,target,*self.table_items()) if isinstance(o,(Carcass,TissuePiece)) and o.portions]
        before = {o.id:(o,o.portions) for o in candidates}
        result = super().consume_food(index)
        if result:
            for obj,old in before.values():
                count = old-obj.portions
                if count>0:
                    self.record_tissue_removal(obj,count,"human_eaten")
                    c = self.tissue_individuals[index]
                    c["tissue_portions_eaten"] += count
                    if obj.aged:
                        self.bodies[index].health = clip(self.bodies[index].health-.018*count)
                        c["aged_portions_eaten"] += count
                    self.last_tissue_consumption[index] = (self.ticks+1,obj.origin_id,count,obj.aged)
                    self._effect(index,4,"tissue_consumed",obj)
        return result

    def age_tissue(self):
        for obj in list(self.objects.values()):
            if not isinstance(obj,(Carcass,TissuePiece)) or not obj.portions:
                continue
            age = self.ticks-obj.created_tick
            obj.aged = age>=FRESH_TICKS
            if age>=SPOIL_TICKS:
                count = obj.portions
                obj.portions = 0
                self.record_tissue_removal(obj,count,"spoiled")
                if obj.holder is not None:
                    self.hands[obj.holder] = None
                    obj.holder = None
                    obj.height = 0.
                self.events.append(dict(tick=self.ticks,kind="tissue_spoiled",actor=None,target=None,
                                        object_id=obj.id,portions=count))

    def planning_perception(self,index,state):
        view = super().planning_perception(index,state)
        return FoodChainPerception(**vars(view),animal_feeding_witness=self.feeding_witness[index] if view.awake else None,
                                   tissue_consumption=self.last_tissue_consumption[index] if view.awake else None)

    def step(self,actions):
        before = self.ticks
        self.feeding_witness = [None,None]
        self.last_tissue_consumption = [None,None]
        result = super().step(actions)
        if self.ticks==before:
            return result
        for sheep in list(self.sheep):
            self.tick_sheep(sheep)
        self.breed_sheep()
        self.regrow_grass()
        self.age_tissue()
        if self.water_balance()!=self.source_initial_ml:
            raise RuntimeError("Water balance violated by sheep")
        if not self.tissue_stats()["conserved"]:
            raise RuntimeError("Carcass portions balance violated")
        return result

    def tissue_stats(self):
        by_origin = Counter()
        for obj in self.objects.values():
            if isinstance(obj,(Carcass,TissuePiece)):
                by_origin[obj.origin_id] += obj.portions
        rows = []
        for oid,c in sorted(self.tissue_by_origin.items()):
            consumed = c["human_eaten"]+c["lion_eaten"]+c["cat_eaten"]+c["spoiled"]
            rows.append(dict(object_id=oid,remaining=by_origin[oid],**dict(c),
                             conserved=by_origin[oid]+consumed==c["supplied"]))
        return {"counters":dict(self.tissue_counts),"remaining":sum(by_origin.values()),
                "conserved":all(row["conserved"] for row in rows),
                "origins":rows,"individuals":[dict(c) for c in self.tissue_individuals]}

    def food_regrowth_stats(self):
        report = super().food_regrowth_stats()
        supplied = self.initial_food+self.regrown_food+self.tissue_counts["supplied"]
        spoiled = self.tissue_counts["spoiled"]
        remaining = self.food_remaining()
        report.update(total_food_supplied=supplied,carcass_portions_added=self.tissue_counts["supplied"],
                      spoiled_portions=spoiled,conserved=remaining+sum(c["food_eaten"] for c in self.contacts)
                      +self.animal_rations_eaten+spoiled==supplied)
        return report

    def contact_summary(self):
        result = super().contact_summary()
        tissue = self.tissue_stats()
        live = sum(s.alive for s in self.sheep)
        living = [s for s in self.sheep if s.alive]
        grass = sum(self.grass.values())
        carcass = sum(o.portions for o in self.objects.values() if isinstance(o,Carcass))
        result["food_breakdown"]["other_object_portions"] -= carcass
        result["food_breakdown"]["carcass_portions"] = carcass
        predator_only = sum(o.portions for o in self.objects.values() if isinstance(o,Carcass) and not o.human_accessible)
        result["food_chain_v33"] = {"initial_sheep":self.initial_sheep,
            "human_accessible_portions":self.food_remaining()-predator_only,"predator_only_portions":predator_only,"living_sheep":live,
            "lambs":sum(not s.mature for s in living),"pregnant":sum(s.due_tick is not None for s in living),
            "gestation_ticks":self.gestation_ticks,"maturity_ticks":self.maturity_ticks,
            "counters":dict(self.herd_counts),"population_conserved":live==self.initial_sheep+self.herd_counts["births"]-self.herd_counts["deaths"],
            "grass":{"initial_g":self.initial_grass_g,"remaining_g":grass,"grown_g":self.grown_grass_g,
                     "grazed_g":self.grazed_grass_g,"conserved":grass+self.grazed_grass_g==self.initial_grass_g+self.grown_grass_g},
            "tissue":tissue,"lion_meal_object":self.lion_meal}
        return result


@dataclass
class FoodChainSession(InnovationSession):
    seen_feeding: dict = field(default_factory=dict)
    own_tissue: Counter = field(default_factory=Counter)
    last_feeding_tick: int = -1
    last_tissue_tick: int = -1
    feeding_investigations: set = field(default_factory=set)
    last_feeding_investigation: int = -100

    def perceive(self,view):
        super().perceive(view)
        self.capture_food_chain(view)

    def transition(self,before,action,after):
        super().transition(before,action,after)
        self.capture_food_chain(after)

    def capture_food_chain(self,view):
        if not isinstance(view,FoodChainPerception) or not view.awake:
            return
        w = view.animal_feeding_witness
        if w is not None and w[0]>self.last_feeding_tick:
            tick,species,oid,cue,cell = w
            self.last_feeding_tick = tick
            record = self.seen_feeding.setdefault(oid,{"species":species,"observed_cue":cue,"cell":list(cell),"count":0})
            record.update(cell=list(cell),last_tick=tick,count=record["count"]+1)
            self.stats["food_chain_observed_animal_feeding"] += 1
        meal = view.tissue_consumption
        if meal is not None and meal[0]>self.last_tissue_tick:
            tick,origin,count,aged = meal
            self.last_tissue_tick = tick
            self.own_tissue[origin] += count
            self.stats["food_chain_personal_tissue_consumption"] += count

    def food_chain_snapshot(self):
        return {"feeding_observations":[{"object_id":oid,**v} for oid,v in sorted(self.seen_feeding.items())],
                "own_tissue_consumption":[{"origin_id":oid,"portions":count} for oid,count in sorted(self.own_tissue.items())],
                "investigated_observation_ids":sorted(self.feeding_investigations),
                "counters":{k:v for k,v in self.stats.items() if k.startswith("food_chain_")}}

    def snapshot(self):
        return super().snapshot() | {"food_chain_v33":self.food_chain_snapshot()}


class FoodChainLearner(InnovationLearner):
    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session = FoodChainSession()

    def observation_investigation(self,view,session,rng):
        if (not view.awake or view.elevated or view.noticed_threat is not None or view.fear>=CAUTION_THRESHOLD
                or view.energy<=.35 or max(view.needs)>=.65 or session.pending_sequence or session.trip or session.food_trip
                or session.demonstration is not None or view.heard_signal or view.tick-session.last_feeding_investigation<4
                or rng.random()>=.24*self.drives.curiosity):
            return None
        paths = session.paths(view)
        local = {oid for oid,_ in view.local_objects}
        observed = [o for o in view.objects if o.oid in session.seen_feeding and o.oid not in session.feeding_investigations
                    and view.tick-session.seen_feeding[o.oid]["last_tick"]<=96 and o.cell in paths
                    and (o.cell!=view.position or o.oid in local)]
        for obj in sorted(observed,key=lambda o:(paths[o.cell][0],o.oid)):
            _,route = paths[obj.cell]
            action = INSPECT if view.selected_id==obj.oid else FOCUS
            if not self.safe_route(view,route) or (not route and session.blocked(view,action)):
                continue
            if not route and action==INSPECT:
                session.feeding_investigations.add(obj.oid)
                session.stats["food_chain_investigation_attempts"] += 1
            session.last_feeding_investigation = view.tick
            return self.select(session,Goal(obj.cell,obj.cue,action,"animal_observation_probe"),route,"animal_observation_probe")
        return None

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session = self.session if session is None else session
        if isinstance(view,FoodChainPerception) and isinstance(session,FoodChainSession):
            session.perceive(view)
            if session.seen_feeding:
                choice = self.observation_investigation(view,session,self.rng if rng is None else rng)
                if choice is not None:
                    return choice
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v33-food-chain","food_chain_v33":self.session.food_chain_snapshot()}
