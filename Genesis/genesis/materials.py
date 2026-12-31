from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from math import hypot, exp
from random import Random

from .solar import DAY_SECONDS

@dataclass(frozen=True)
class Substance:
    hardness: float
    brittle: float
    flexibility: float
    insulation: float
    fuel: float
    decay: float
    color: tuple

SUBSTANCES = {
    "stone": Substance(.82,.24,0.,0.,0.,0.,(.42,.43,.40)),
    "flint": Substance(.94,.88,0.,0.,0.,0.,(.31,.30,.34)),
    "pyrite": Substance(.86,.42,0.,0.,0.,0.,(.63,.51,.23)),
    "wood": Substance(.25,.16,.22,.12,.95,.003,(.38,.26,.15)),
    "bark": Substance(.20,.15,.65,.25,.72,.012,(.43,.30,.19)),
    "fiber": Substance(.09,.04,.94,.18,.65,.028,(.62,.55,.31)),
    "grass": Substance(.05,.06,.93,.32,.88,.042,(.56,.52,.24)),
    "leaf": Substance(.03,.07,.87,.10,.80,.060,(.40,.33,.15)),
    "clay": Substance(.07,.04,.71,.02,0.,0.,(.48,.33,.24)),
    "hide": Substance(.16,.02,.92,1.,.26,.028,(.50,.36,.25)),
    "bone": Substance(.61,.32,.04,.04,.09,.003,(.79,.73,.60)),
    "sinew": Substance(.17,.02,.96,.04,.15,.055,(.72,.60,.44)),
    "meat": Substance(.04,0.,.70,0.,.15,.18,(.43,.28,.20)),
    "carcass": Substance(.05,0.,.25,.04,0.,.075,(.40,.30,.21)),
}
KINDS = tuple(SUBSTANCES)
CODE = {kind:i+1 for i,kind in enumerate(KINDS)}
COARSE = {"stone","flint","pyrite","bone"}
MASS_LIMIT=7.0

@dataclass
class Material:
    identity: int
    kind: str
    mass: float
    cell: tuple
    wet: float = .15
    sharpness: float = .02
    area: float = 0.
    age: float = 0.
    heat: float = 0.
    burning: bool = False
    cooked: bool = False
    owner: str | None = None
    wrapped: bool = False
    species: str = ""
    guild: int = 0
    parts: dict = field(default_factory=dict)
    manufactured: bool = False
    human_lit: bool = False

    @property
    def substance(self):
        return SUBSTANCES[self.kind]

    def perception(self):
        return CODE[self.kind]*3+min(2,int(self.sharpness*3.))

@dataclass(frozen=True)
class MaterialFrame:
    identity: int
    kind: str
    x: float
    y: float
    mass: float
    area: float
    burning: bool
    sharpness: float
    species: str
    guild: int

class MaterialWorld:
    def __init__(self,model,nav,weather):
        self.model=model
        self.nav=nav
        self.weather=weather
        self.rng=Random(model.seed^0x8B3310)
        self.items={}
        self.cells=defaultdict(set)
        self.next_id=1
        self.stats=Counter()
        self.events=deque(maxlen=400)
        self.revision=0
        self.cached_revision=-1
        self.cached_frame=()
        self.burning=set()
        self.used_manufactured_tools=set()
        self.human_ground_fires=()
        self._generate()

    def _add(self,kind,mass,cell,**kwargs):
        if mass<=1e-8:
            return None
        item=Material(self.next_id,kind,float(mass),tuple(cell),**kwargs)
        self.items[item.identity]=item
        self.cells[item.cell].add(item.identity)
        self.next_id+=1
        self.revision+=1
        return item

    def _remove_from_ground(self,item):
        ids=self.cells.get(item.cell)
        if ids is not None:
            ids.discard(item.identity)
            if not ids:
                del self.cells[item.cell]
        self.revision+=1

    def _remove(self,item):
        if item.owner is None:
            self._remove_from_ground(item)
        self.items.pop(item.identity,None)
        self.burning.discard(item.identity)
        self.revision+=1

    def _ground(self,item,cell):
        if item.owner is None:
            self._remove_from_ground(item)
        item.owner=None
        item.wrapped=False
        item.cell=tuple(cell)
        self.cells[item.cell].add(item.identity)
        self.revision+=1

    def _generate(self):
        points=self.model.wildlife.land_points
        if not len(points):
            return
        finite_organic=0.
        rng=self.rng
        counts={"stone":320,"flint":100,"pyrite":48,"wood":230,"bark":85,"fiber":90,"grass":125,"leaf":90,"clay":70}
        masses={"stone":(.12,1.3),"flint":(.10,.9),"pyrite":(.15,.55),"wood":(.10,.85),"bark":(.06,.32),"fiber":(.02,.12),"grass":(.05,.23),"leaf":(.02,.14),"clay":(.18,.50)}
        trees=[(obj.x,obj.y) for obj in self.model.wildlife.region.obstacles if obj.kind=="tree"]
        banks=self.model.wildlife.bank_points
        for kind,n in counts.items():
            for _ in range(round(n*(self.model.wildlife.region.radius/256.)**2)):
                for _attempt in range(24):
                    if kind in ("wood","bark","leaf") and trees and rng.random()<.86:
                        x,y=rng.choice(trees)
                        x+=rng.uniform(-7.,7.)
                        y+=rng.uniform(-7.,7.)
                    elif kind in ("stone","flint","pyrite","clay") and len(banks) and rng.random()<(.80 if kind=="clay" else .45):
                        x,y=banks[rng.randrange(len(banks))]
                    else:
                        x,y=points[rng.randrange(len(points))]
                    cell=self.nav.cell(x,y)
                    if self.nav.passable(cell) and not self.nav.sheltered(cell):
                        break
                else:
                    continue
                mass=rng.uniform(*masses[kind])
                if kind not in COARSE and kind!="clay":
                    mass=self.weather.debit(8,mass)
                    finite_organic+=mass
                if mass>.001:
                    self._add(kind,mass,cell,wet=rng.uniform(.06,.28),
                              sharpness=rng.uniform(.02,.32 if kind=="flint" else .10),
                              area=mass*(.85 if kind in ("bark","grass","fiber") else .05))
        if finite_organic:
            fuel=self.weather.fuel
            factor=max(0.,1-finite_organic/max(.0001,float(fuel.sum())))
            self.weather.fuel*=factor
            self.weather.initial_fuel*=factor
        self.stats["initial_organic_kg"]=finite_organic
        self.stats["initial_objects"]=len(self.items)
        self.stats["initial_total_kg"]=sum(v.mass for v in self.items.values())
        self.stats.update({f"initial_{k}":sum(v.kind==k for v in self.items.values()) for k in counts})

    def add_carcass(self,animal,mass,cause):
        if mass<=1e-6:
            return False
        cell=self.nav.cell(*animal["pos"])
        if not self.nav.passable(cell):
            return False
        g=animal["g"]
        parts={"hide":mass*.18,"meat":mass*.52,"bone":mass*.23,"sinew":mass*.07} if g in (2,4,6) else {"meat":mass*.66,"bone":mass*.34}
        item=self._add("carcass",mass,cell,wet=.60,species=animal.get("species",""),guild=g,parts=parts)
        self.stats["carcasses_created"]+=1
        self.stats["carcass_kg_added"]+=mass
        self.events.append({"kind":"animal_death","day":self.model.day,"identity":item.identity,"species":item.species,"guild":g,"cause":cause,"mass":mass,"cell":list(cell)})
        return True

    def get(self,identity):
        return self.items.get(identity)

    def hands(self,p):
        p.hands[:]=[i for i in p.hands if i in self.items and self.items[i].owner==p.name]
        return [self.items[i] for i in p.hands]

    def worn(self,p):
        item=self.get(p.wrap)
        return item if item and item.owner==p.name and item.wrapped else None

    def ground_items(self,cell):
        return [self.items[i] for i in sorted(self.cells.get(cell,())) if i in self.items]

    def observe(self,p,visible):
        cell=p.body.position
        local=self.ground_items(cell)
        cells={c for c in visible if c in self.cells}
        for c in sorted(cells):
            for i in sorted(self.cells[c]):
                item=self.get(i)
                if item:
                    p.material_kinds[i]=item.kind
                if i not in p.material_seen:
                    p.material_seen[i]=c
                    p.counters["materials_seen"]+=1
        for item in local:
            if item.identity not in p.material_seen:
                p.material_seen[item.identity]=cell
                p.counters["materials_seen"]+=1
        p.material_candidate=min(local,key=lambda item:(p.material_attempts[item.identity],item.identity),default=None)
        near=[(hypot(c[0]-cell[0],c[1]-cell[1]),i,c) for c in cells if c!=cell for i in self.cells[c] if p.material_attempts[i]<3]
        p.material_destination=min(near)[2] if near else None
        held=self.hands(p)
        here=p.material_candidate
        worn=self.worn(p)
        return (here.perception() if here else 0,
                held[0].perception() if held else 0,
                held[1].perception() if len(held)>1 else 0,
                worn.perception() if worn else 0,
                int(bool(local)),int(p.fire_heat>2.),int(bool(here and here.kind=="carcass")),
                int(bool(here and here.kind!="carcass" and here.mass+sum(h.mass for h in held)<=MASS_LIMIT*getattr(p,"food_scale",1.))))

    def insulation(self,p):
        item=self.worn(p)
        if not item:
            return 0.
        return min(1.,item.area/.95)*item.substance.insulation*(1-.65*item.wet)

    def _pair(self,p,held,here):
        if len(held)>=2:
            return held[0],held[1]
        if held and here:
            return held[0],here
        return None,None

    def _log(self,p,action,result,items):
        p.last_material_result=result
        signature=(action,tuple(x.kind for x in items if x is not None),result)
        p.material_trials[signature]+=1
        p.counters["material_"+action+"_attempts"]+=1
        if result!="no_effect":
            p.counters["material_"+result]+=1
            if p.material_trials[signature]==1:
                self.events.append({"kind":result,"day":self.model.day,"actor":p.name,"action":action,"materials":list(signature[1]),"cell":list(p.body.position)})
            return .045 if p.material_trials[signature]==1 else 0.
        return -.004

    def _ignite(self,item,human=False):
        if item.kind!="carcass" and item.substance.fuel>.45 and item.wet<.33 and not item.burning and item.mass>.012:
            item.burning=True
            item.human_lit=human
            self.burning.add(item.identity)
            self.revision+=1
            return True
        return False

    def interact(self,p,action):
        held=self.hands(p)
        candidates=self.ground_items(p.body.position)
        here=min(candidates,key=lambda item:(p.material_attempts[item.identity],item.identity),default=None)
        result="no_effect"
        a,b=self._pair(p,held,here)
        contacted=[]
        if action=="pick_material" and here:
            contacted=[here]
            p.material_attempts[here.identity]+=1
            if len(held)<2 and here.kind!="carcass" and sum(v.mass for v in held)+here.mass<=MASS_LIMIT*getattr(p,"food_scale",1.):
                self._remove_from_ground(here)
                here.owner=p.name
                p.hands.append(here.identity)
                result="picked"
        elif action=="put_material" and held:
            item=held[0]
            contacted=[item]
            p.hands.remove(item.identity)
            self._ground(item,p.body.position)
            result="placed"
        elif action=="wrap_material" and held and self.worn(p) is None:
            item=held[0]
            contacted=[item]
            if item.substance.flexibility>.5 and item.area>.08 and not item.burning:
                item.wrapped=True
                p.wrap=item.identity
                p.hands.remove(item.identity)
                result="wrapped"
        elif action=="unwrap_material" and self.worn(p):
            item=self.worn(p)
            contacted=[item]
            p.wrap=None
            item.wrapped=False
            if len(held)<2 and sum(v.mass for v in held)+item.mass<=MASS_LIMIT*getattr(p,"food_scale",1.):
                p.hands.append(item.identity)
            else:
                self._ground(item,p.body.position)
            result="unwrapped"
        elif action=="strike_material" and a and b:
            contacted=[a,b]
            pair={a.kind,b.kind}
            if pair=={"flint","pyrite"}:
                result="spark"
                self.stats["sparks"]+=1
                fuel=[v for v in candidates+held if v.identity not in (a.identity,b.identity) and v.substance.fuel>.45 and v.wet<.33 and not v.burning]
                if fuel and self.rng.random()<.10:
                    if self._ignite(min(fuel,key=lambda v:v.mass),human=True):
                        result="ignited_by_spark"
                        self.stats["human_ignitions"]+=1
                        self.stats["spark_ignitions"]+=1
            elif a.substance.hardness>.55 and b.substance.hardness>.55:
                target=max((a,b),key=lambda v:v.substance.brittle)
                if target.mass>.09 and self.rng.random()<target.substance.brittle*.60:
                    amount=min(target.mass*.25,.16)
                    target.mass-=amount
                    target.sharpness=max(target.sharpness,.35)
                    self._add(target.kind,amount,p.body.position,wet=target.wet,sharpness=.72+.25*self.rng.random(),manufactured=True)
                    self.revision+=1
                    result="fracture"
                    self.stats["flakes_created"]+=1
            if result=="no_effect" and here:
                p.material_attempts[here.identity]+=1
        elif action=="scrape_material" and a and b:
            contacted=[a,b]
            tool,target=(a,b) if a.sharpness>=b.sharpness else (b,a)
            if tool.sharpness>.50 and target.substance.hardness<.42 and not target.burning:
                if target.kind=="carcass":
                    part=next((k for k in ("hide","meat","sinew","bone") if target.parts.get(k,0)>.004),None)
                    if part:
                        qty=min(target.parts[part],.45 if part=="hide" else .20)
                        target.parts[part]-=qty
                        target.mass-=qty
                        area=qty*1.6 if part=="hide" else qty*.25
                        self._add(part,qty,p.body.position,wet=target.wet,age=target.age,area=area)
                        result="separated_"+part
                        self.stats["harvested_"+part+"_kg"]+=qty
                elif target.kind=="wood" and target.mass>.045:
                    qty=min(.035,target.mass*.25)
                    target.mass-=qty
                    self._add("fiber",qty,p.body.position,wet=target.wet,area=qty*2)
                    result="shaving"
                elif target.kind in ("hide","bark","fiber","grass") and target.mass>.03:
                    qty=target.mass*.30
                    area=target.area*.30
                    target.mass-=qty
                    target.area-=area
                    self._add(target.kind,qty,p.body.position,wet=target.wet,age=target.age,area=area)
                    result="cut"
                if result!="no_effect":
                    self.stats["successful_tool_uses"]+=1
                    if tool.manufactured:
                        self.used_manufactured_tools.add(tool.identity)
                        self.stats["successful_manufactured_tool_uses"]+=1
                    tool.sharpness=max(.05,tool.sharpness-.009)
                    self.revision+=1
        elif action=="heat_material" and held and p.fire_heat>2.:
            item=held[0]
            contacted=[item]
            item.wet=max(0.,item.wet-.045)
            item.heat+=p.fire_heat*30.
            if item.kind=="meat" and item.heat>1800 and not item.cooked:
                item.cooked=True
                result="cooked"
            elif p.fire_heat>8. and self.rng.random()<.22 and self._ignite(item,human=True):
                result="ignited_by_contact"
                self.stats["human_ignitions"]+=1
                self.stats["contact_ignitions"]+=1
            else:
                result="heated"
        elif action=="taste_material" and held:
            item=held[0]
            contacted=[item]
            if item.kind=="meat" and item.mass>.002 and not item.burning:
                amount=min(.075,item.mass)
                item.mass-=amount
                p.body.hunger=max(0.,p.body.hunger-amount/.55)
                p.counters["meat_kg_eaten"]+=amount
                self.stats["meat_kg_eaten"]+=amount
                if not item.cooked and (item.age>1.5 or self.rng.random()<.08):
                    damage=min(.05,.007+.006*item.age)
                    p.body.health=max(0.,p.body.health-damage)
                    p.body.cumulative_damage["food_contamination"]+=damage
                result="tasted_meat"
                if item.mass<.002:
                    self._detritus(item.mass)
                    self.stats["decayed_kg"]+=item.mass
                    self._remove(item)
        if result not in ("no_effect","picked","placed","wrapped","unwrapped") and here is not None:
            p.material_attempts[here.identity]+=1
        return self._log(p,action,result,contacted)

    def release(self,p):
        for item in self.hands(p)+([self.worn(p)] if self.worn(p) else []):
            self._ground(item,p.body.position)
        p.hands.clear()
        p.wrap=None

    def _detritus(self,amount):
        if amount<=0:
            return
        i=self.model.wildlife.home[0]
        self.model.food[8,i]+=amount
        self.model.wildlife.food_reference[0][8]+=amount

    def new_day(self,people):
        rain=float(self.model.recent_rain[self.model.start])
        air=float(self.model.temperature[self.model.start])
        positions={p.name:p.body.position for p in people}
        for item in list(self.items.values()):
            item.age+=1.
            cell=positions.get(item.owner,item.cell)
            dry=not self.nav.sheltered(cell)
            item.wet=max(.025,min(.95,item.wet+(.027*rain if dry else 0.)-max(.008,.025+air*.0018)))
            if item.substance.decay:
                rate=item.substance.decay*(.75+item.wet)*max(.12,min(1.7,(air+12.)/30.))
                loss=item.mass*min(.75,rate)
                item.mass-=loss
                item.area*=1-min(.75,rate)
                for k in item.parts:
                    item.parts[k]*=1-min(.75,rate)
                self.stats["decayed_kg"]+=loss
                self._detritus(loss)
                if item.mass<.008:
                    self._detritus(item.mass)
                    self.stats["decayed_kg"]+=item.mass
                    self._remove(item)
            item.heat*=.2
        self.revision+=1

    def advance(self,second,elapsed,people):
        for fx,fy,intensity in self.weather.fire_frame:
            c=self.nav.cell(fx,fy)
            for dx in range(-2,3):
                for dy in range(-2,3):
                    cell=c[0]+dx,c[1]+dy
                    for item in self.ground_items(cell):
                        if item.substance.fuel>.45 and item.wet<.33 and not item.burning and self.rng.random()<min(.8,elapsed/30*.16*intensity):
                            if self._ignite(item):
                                self.stats["wildfire_ignited_materials"]+=1
        if not self.burning:
            self.weather.material_fires=()
            self.human_ground_fires=()
            return
        positions={p.name:p.body.position for p in people}
        rain=self.weather.atmosphere(second)[1]
        fires=[]
        ground_fires=[]
        for i in sorted(self.burning.copy()):
            item=self.get(i)
            if not item:
                self.burning.discard(i)
                continue
            cell=positions.get(item.owner,item.cell)
            exposure=0. if self.nav.sheltered(cell) else rain
            item.wet=min(1.,item.wet+exposure*elapsed/3600*.16)
            if item.wet>.52 or item.mass<=.003:
                item.burning=False
                item.human_lit=False
                self.burning.discard(i)
                self.revision+=1
                continue
            consume=min(item.mass,elapsed/3600*(.34+item.substance.fuel*.9)*max(.15,1-item.wet))
            item.mass-=consume
            self.stats["material_kg_burned"]+=consume
            self.revision+=1
            x,y=self.nav.xy(cell)
            strength=min(.8,.20+.25*item.mass)
            fires.append((x,y,strength))
            if item.owner is None and item.human_lit:
                ground_fires.append((i,x,y,strength))
            if item.owner is None and not self.nav.sheltered(cell):
                a,b=self.weather.index(x,y)
                if self.weather.inside(a,b) and self.weather.land[b,a] and self.weather.fuel[b,a]+self.weather.wood_fuel[b,a]>.4 and self.weather.moisture[b,a]<.26 and not self.weather.burning[b,a]:
                    if self.rng.random()<elapsed/3600*.45*strength:
                        self.weather.burning[b,a]=True
                        self.stats["wildfire_from_material"]+=1
            for other in self.ground_items(cell):
                if other.identity!=i and self.rng.random()<elapsed/3600*.85:
                    if self._ignite(other,human=item.human_lit):
                        self.stats["material_fire_spread"]+=1
            if item.owner:
                person=next((p for p in people if p.name==item.owner),None)
                if person and person.body.alive:
                    person.counters["burning_material_contact_seconds"]+=elapsed
            if item.mass<.003:
                self.stats["material_kg_burned"]+=item.mass
                self._remove(item)
        self.weather.material_fires=tuple(fires)
        self.human_ground_fires=tuple(ground_fires)
        self.model.wildlife.fire_positions=tuple((x,y) for x,y,_ in (*self.weather.fire_frame,*self.weather.material_fires))

    def frame(self):
        if self.cached_revision!=self.revision:
            self.cached_frame=tuple(MaterialFrame(v.identity,v.kind,*self.nav.xy(v.cell),v.mass,v.area,v.burning,v.sharpness,v.species,v.guild)
                                    for v in self.items.values() if v.owner is None)
            self.cached_revision=self.revision
        return self.cached_frame

    def report(self):
        inventory=Counter()
        for v in self.items.values():
            inventory[v.kind]+=1
        remaining=sum(v.mass for v in self.items.values())
        balance=self.stats["initial_total_kg"]+self.stats["carcass_kg_added"]-remaining-self.stats["decayed_kg"]-self.stats["material_kg_burned"]-self.stats["meat_kg_eaten"]
        return {"statistics":dict(self.stats),"remaining_objects":dict(inventory),"remaining_kg":remaining,
                "material_balance_error_kg":balance,
                "remaining_carcasses":[{"id":v.identity,"species":v.species,"guild":v.guild,"cell":list(v.cell),"age_days":v.age,"kg_dry":v.mass,"parts":dict(v.parts)} for v in self.items.values() if v.kind=="carcass"],
                "events":list(self.events)}
