from collections import Counter, deque
from dataclasses import dataclass, field, replace
from functools import lru_cache
from heapq import heappop, heappush, nsmallest
from itertools import repeat
from math import hypot, exp
from pathlib import Path
from random import Random
import json
import time
import numpy as np

from .learning import (ACTIONS, DIRECTIONS, Body, Drives, Learner, SharedHabitat,
                       CUE_NONE, CUE_SEEN, CUE_SMELLED, CUE_REMEMBERED, need_band, clip,
                       TURN_LEFT, TURN_RIGHT, ORIENT, SIGNAL, BOND, OFFSPRING)
from .solar import calendar_time, sun_state, DAY_SECONDS
from .ecosystem import Ecosystem, FOOD_DECAY, new_run_directory
from .local_weather import LocalWeather, SUMMER_START
from .materials import MaterialWorld, CODE, FOOD_KINDS, water_band
from .inquiry import InquiryMemory, Study, NO_EFFECT
from .foresight import Foresight
from .cognition import Cognition, JointInquiry
from .physical_space import lying_extent
from .system_awake import SystemAwake

VERSION = "1.15"
from .localization import display,save_readable_reports
COMMUNITY_RADIUS = 896.
ADULT_NAMES = ("Adam","Eva","Noah","Mira","Eli","Lea","Seth","Nora","Ari","Lina","Jon","Mara","Enos","Ruth","Amos","Ada","Ivo","Tara","Niko","Sara")
CHILD_NAMES = ("Lio","Nia")
STEP = 30.
CELL = 2.
WALK_SPEED = 1.15
MAX_STRIDE = int(STEP*WALK_SPEED/CELL)
GATHER, DROP, WATCH, SHARE = range(len(ACTIONS), len(ACTIONS)+4)
BASE_ACTIONS = (*ACTIONS, "gather", "drop", "watch", "share_food")
MATERIAL_ACTIONS=("pick_material","put_material","strike_material","scrape_material","wrap_material","unwrap_material","heat_material","taste_material","shape_material","dip_material","pour_material")
PICK_MATERIAL,PUT_MATERIAL,STRIKE_MATERIAL,SCRAPE_MATERIAL,WRAP_MATERIAL,UNWRAP_MATERIAL,HEAT_MATERIAL,TASTE_MATERIAL,SHAPE_MATERIAL,DIP_MATERIAL,POUR_MATERIAL=range(len(BASE_ACTIONS),len(BASE_ACTIONS)+len(MATERIAL_ACTIONS))
POP_ACTIONS = (*BASE_ACTIONS,*MATERIAL_ACTIONS,"catch_animal")
CATCH=len(POP_ACTIONS)-1
FOOD_KG = .55
WATER_L = 2.3
CARRY_KG = .65
MAX_AGE_DAYS = 120*365.2422


def next_living_index(frames,selected):
    for step in range(1,len(frames)+1):
        index=(selected+step)%len(frames)
        if frames[index].alive:
            return index
    return None


def offset(cell, action, count=1):
    dx,dy=DIRECTIONS[action]
    return cell[0]+dx*count,cell[1]+dy*count


def distance(a,b):
    return CELL*hypot(a[0]-b[0],a[1]-b[1])


PATH_SHIFT=16
PATH_SPAN=1<<PATH_SHIFT
PATH_HALF=PATH_SPAN//2
PATH_MASK=PATH_SPAN-1
PATH_DELTAS=(-1,PATH_SPAN,1,-PATH_SPAN)


def path_key(cell):
    return (cell[0]<<PATH_SHIFT)+cell[1]+PATH_HALF


def path_cell(key):
    return key>>PATH_SHIFT,(key&PATH_MASK)-PATH_HALF


@lru_cache(maxsize=65536)
def path_neighbours(key):
    cell=path_cell(key)
    x,y=cell
    return tuple((action,nxt,(cell,nxt),path_key(nxt)) for action,nxt in enumerate(((x,y-1),(x+1,y),(x,y+1),(x-1,y))))


class HabitatNavigation:
    def __init__(self,region,sites):
        self.region=region
        self.r=int(region.radius)
        axis=np.arange(-self.r,self.r+1,dtype=float)
        x,y=np.meshgrid(axis,-axis)
        z=region.ground(x,y)
        s,n=region.coordinates_sn(x,y)
        edge=region.river_distance(x,y)-region.site.river_width_m/2
        footprint=region.cave_footprint(x,y)
        inside=region.cave_walkable(x,y)
        _,biome=region.sample(x,y)
        opaque=footprint&~inside
        stand=(edge>.34)&(biome>1)&~opaque&(abs(x)<self.r)&(abs(y)<self.r)
        for obj in region.obstacles:
            ix=int(round(obj.x+self.r)); iy=int(round(-obj.y+self.r))
            lo=max(0,ix-4); hi=min(len(axis),ix+5)
            top=max(0,iy-4); bottom=min(len(axis),iy+5)
            d=(x[top:bottom,lo:hi]-obj.x)**2+(y[top:bottom,lo:hi]-obj.y)**2
            stand[top:bottom,lo:hi]&=d>(obj.radius+.32)**2
            if obj.kind=="tree":
                opaque[top:bottom,lo:hi]|=d<max(.33,obj.radius)**2
        self.stand=stand
        self.opaque=opaque
        self.z=z
        self.water=stand&(edge<2.8)&(abs(z-region.water_level(s))<1.6)
        self.shelter=inside&stand
        self.plants={}
        for i,p in enumerate(sites):
            cell=self.cell(p.x,p.y)
            if self.passable(cell):
                self.plants.setdefault(cell,[]).append(i)
        offsets=np.array([(i,j) for i in range(-13,14) for j in range(-13,14) if i*i+j*j<=13*13],dtype=int)
        self.offsets=offsets
        self.rays=np.rint(offsets[:,None,:]*np.linspace(0.,1.,16)[None,:,None]*CELL).astype(int)
        self.offset_range=np.linalg.norm(offsets,axis=1)*CELL
        self.view_rays={}
        for heading,direction in enumerate(DIRECTIONS):
            facing=(self.offsets@np.asarray(direction)*CELL>=self.offset_range*.44)|(self.offset_range<=2.1)
            for light_band,radius in enumerate((2.1,7.,26.)):
                choose=(self.offset_range<=radius)&facing
                self.view_rays[heading,light_band]=(self.offsets[choose],self.rays[choose])
        self.ray_steps=np.linspace(0,1,16)[:,None]

    @staticmethod
    def xy(cell):
        return float(cell[0]*CELL),float(-cell[1]*CELL)

    @staticmethod
    def cell(x,y):
        return int(round(x/CELL)),int(round(-y/CELL))

    def indices(self,cell):
        return int(cell[0]*CELL+self.r),int(cell[1]*CELL+self.r)

    def test(self,mask,cell):
        ix,iy=self.indices(cell)
        return 0<=ix<mask.shape[1] and 0<=iy<mask.shape[0] and bool(mask[iy,ix])

    def passable(self,cell):
        return self.test(self.stand,cell)

    def sheltered(self,cell):
        return self.test(self.shelter,cell)

    def drinkable(self,cell):
        return self.test(self.water,cell)

    @lru_cache(maxsize=180000)
    def edge(self,cell,action):
        nxt=offset(cell,action)
        if not self.passable(nxt) or not self.passable(cell):
            return False
        ix,iy=self.indices(cell)
        jx,jy=self.indices(nxt)
        mx,my=(ix+jx)//2,(iy+jy)//2
        return bool(self.stand[my,mx] and abs(self.z[iy,ix]-self.z[my,mx])<=.75
                    and abs(self.z[jy,jx]-self.z[my,mx])<=.75)

    @lru_cache(maxsize=4096)
    def visible(self,cell,heading,light_band):
        offsets,relative_rays=self.view_rays[heading,light_band]
        origin=np.asarray(self.indices(cell))
        rays=relative_rays+origin
        bounded=(rays>=0)&(rays<=2*self.r)
        valid=bounded.all(axis=(1,2))
        rays=np.clip(rays,0,2*self.r)
        clear=~self.opaque[rays[:,:,1],rays[:,:,0]].any(axis=1)
        ends=rays[:,-1,:]
        cells=offsets[clear&valid&self.stand[ends[:,1],ends[:,0]]]+np.asarray(cell)
        return frozenset((int(a),int(b)) for a,b in cells)

    @lru_cache(maxsize=4096)
    def visible_resources(self,cell,heading,light_band):
        visible=self.visible(cell,heading,light_band)
        return (frozenset(c for c in visible if self.drinkable(c)),
                frozenset(c for c in visible if self.sheltered(c)),
                frozenset(c for c in visible if c in self.plants))

    @lru_cache(maxsize=65536)
    def can_see(self,cell,heading,light_band,target,max_range=None):
        if distance(cell,target)>((2.1,7.,26.)[light_band] if max_range is None else max_range):
            return False
        dx,dy=target[0]-cell[0],target[1]-cell[1]
        d=hypot(dx,dy)
        if d>1.05 and dx*DIRECTIONS[heading][0]+dy*DIRECTIONS[heading][1]<.44*d:
            return False
        origin=np.asarray(self.indices(cell))
        end=np.asarray(self.indices(target))
        rays=np.rint(origin+(end-origin)*self.ray_steps).astype(int)
        if (rays<0).any() or (rays>2*self.r).any():
            return False
        return not self.opaque[rays[:-1,1],rays[:-1,0]].any() if max_range is not None else not self.opaque[rays[:,1],rays[:,0]].any()

    def spawn(self,count=2):
        points=[]
        for n in (13.,15.,17.,19.,21.):
            for lateral in (-1.6,1.6,0.):
                x,y=self.region.xy(self.region.cave_axis(n)+lateral,n)
                c=self.cell(x,y)
                if self.sheltered(c) and c not in points:
                    points.append(c)
        if len(points)<2:
            raise ValueError("The mapped cave has no two valid starting places")
        first=points[0]
        second=next((c for c in points[1:] if distance(first,c)>=2.),None)
        if second is None:
            raise ValueError("The cave has insufficient room for two inhabitants")
        if count==2:
            return first,second
        cells=[(int((ix-self.r)/CELL),int((iy-self.r)/CELL))
               for iy,ix in np.argwhere(self.shelter) if (ix-self.r)%CELL==0 and (iy-self.r)%CELL==0]
        if len(cells)<count:
            raise ValueError("The natural cave has too few distinct starting places")
        family=[first,second]
        for c in sorted(cells,key=lambda c:(distance(first,c)+distance(second,c),c)):
            if c not in family:
                family.append(c)
            if len(family)==4:
                break
        others=sorted((c for c in cells if c not in family),key=lambda c:(distance(first,c),c))
        return (*family[:2],*others[:count-4],*family[2:])


@dataclass
class Individual:
    name: str
    body: Body
    bot: "WorldLearner"
    number: int
    age_days: float = 20*365.2422
    carried: np.ndarray = field(default_factory=lambda:np.zeros(5))
    known_cells: set = field(default_factory=set)
    known_shelter: set = field(default_factory=set)
    blocked: set = field(default_factory=set)
    counters: Counter = field(default_factory=Counter)
    visits: Counter = field(default_factory=Counter)
    witnessed: Counter = field(default_factory=Counter)
    mood: float = 0.
    fear: float = 0.
    sleep_ticks: int = 0
    rest_ticks: int = 0
    sleep_allowed: bool = True
    sleep_heading: int | None = None
    death: str | None = None
    goal: tuple | None = None
    route: tuple = ()
    last_mode: str = "explore"
    last_action: str = "observe"
    light_band: int = 2
    cold: float = 0.
    thermal_load: float = 0.
    heat_load: float = 0.
    hot: float = 0.
    ambient: float = 0.
    felt: float = 0.
    fire_heat: float = 0.
    smoke: float = 0.
    fire_target: tuple | None = None
    plume_direction: int = 4
    seen_plumes: set = field(default_factory=set)
    known_fires: set = field(default_factory=set)
    threat: tuple | None = None
    shared_place: tuple | None = None
    known_peer: tuple | None = None
    last_visible: frozenset = frozenset()
    state: tuple | None = None
    skill_trials: Counter = field(default_factory=Counter)
    skill_relief: dict = field(default_factory=dict)
    last_peer_seen: int = -1
    demonstration: tuple | None = None
    hands: list = field(default_factory=list)
    wrap: int | None = None
    material_seen: dict = field(default_factory=dict)
    material_attempts: Counter = field(default_factory=Counter)
    material_trials: Counter = field(default_factory=Counter)
    material_candidate: object | None = None
    material_destination: tuple | None = None
    shivering: bool = False
    insulation: float = 0.
    motion: tuple = ()
    fire_cue: str = ""
    last_fire_bearing: int = 4
    last_fire_cue_tick: int = -10000
    peer_affinity: float = 0.
    last_peer_contact: int = -1
    last_peer_signal: int = -10000
    warmth_memory: dict = field(default_factory=dict)
    warmth_trials: Counter = field(default_factory=Counter)
    material_kinds: dict = field(default_factory=dict)
    last_material_result: str = ""
    last_material_signature: tuple = ()
    last_ignition_id: int|None = None
    death_factors: dict = field(default_factory=dict)
    wake_until: int = 0
    sex: str = "male"
    child: bool = False
    family: tuple = ()
    base_curiosity: float = .55
    speed: float = WALK_SPEED
    food_scale: float = 1.
    peer_id: int | None = None
    offer_target: int | None = None
    distress_signal: bool = False
    peer_memories: dict = field(default_factory=dict)
    affinities: dict = field(default_factory=dict)
    foresight: Foresight = field(default_factory=Foresight)
    cognition: Cognition = field(default_factory=Cognition)
    prey_seen: tuple|None = None
    anticipated: tuple = ()
    practical_choice: tuple|None = None
    inquiry: InquiryMemory = field(default_factory=InquiryMemory)
    inquiry_context: tuple = ()
    research_study: Study|None = None
    animal_focus: tuple|None = None
    animal_seen: tuple|None = None
    water_fills: set = field(default_factory=set)
    water_uses: set = field(default_factory=set)
    water_memory: dict = field(default_factory=dict)
    water_failed: dict = field(default_factory=dict)
    water_vessels_seen: dict = field(default_factory=dict)
    failed_paths: dict = field(default_factory=dict)
    disconnected_regions: dict = field(default_factory=dict)
    path_graph_revision: tuple = ()
    path_graph: dict = field(default_factory=dict)
    death_diagnostic: dict = field(default_factory=dict)

    def sync_path_graph(self):
        revision=(len(self.known_cells),len(self.blocked))
        if self.path_graph_revision!=revision:
            self.path_graph.clear()
            self.path_graph_revision=revision

    def remember_cells(self,cells):
        self.sync_path_graph()
        if self.path_graph:
            new=cells.difference(self.known_cells) if isinstance(cells,(set,frozenset)) else set(cells).difference(self.known_cells)
            for cell in new:
                key=path_key(cell)
                for delta in PATH_DELTAS:
                    self.path_graph.pop(key+delta,None)
        self.known_cells.update(cells)
        self.path_graph_revision=(len(self.known_cells),len(self.blocked))

    def remember_cell(self,cell):
        if cell in self.known_cells:
            return
        self.sync_path_graph()
        self.known_cells.add(cell)
        key=path_key(cell)
        for delta in PATH_DELTAS:
            self.path_graph.pop(key+delta,None)
        self.path_graph_revision=(len(self.known_cells),len(self.blocked))

    def remember_barrier(self,edge):
        reverse=edge[::-1]
        if edge in self.blocked and reverse in self.blocked:
            return
        self.sync_path_graph()
        if edge not in self.blocked:
            self.blocked.add(edge)
            self.path_graph.pop(path_key(edge[0]),None)
        if reverse not in self.blocked:
            self.blocked.add(reverse)
            self.path_graph.pop(path_key(reverse[0]),None)
        self.path_graph_revision=(len(self.known_cells),len(self.blocked))

    @property
    def carry_capacity(self):
        return CARRY_KG*self.food_scale


class WorldLearner(Learner):
    action_names=POP_ACTIONS

    @staticmethod
    @lru_cache(maxsize=40000)
    def features(state,action):
        basic=state[:20]
        cave,light,carrying,cold,fear,mood,cache,peer_demo,hot,smoke,fire=state[20:31]
        here,first,second,wrapped,ground,hot_source,carcass,pickable=state[31:39]
        if action<len(ACTIONS):
            result=Learner.features(basic,action)
        else:
            group=POP_ACTIONS[action]
            result=((group,"bias"),(group,"hunger",basic[0]),(group,"thirst",basic[1]),
                    (group,"food",basic[3]),(group,"peer",basic[7]!=4))
        group="move" if action<4 else POP_ACTIONS[action]
        if len(state)>40 and (state[40] or state[41] or action in (TASTE_MATERIAL,DIP_MATERIAL,POUR_MATERIAL)):
            result+=((group,"held_water",state[40]),(group,"local_water",state[41]))
        if len(state)>44 and action in (PICK_MATERIAL,SHAPE_MATERIAL,DIP_MATERIAL,POUR_MATERIAL,TASTE_MATERIAL):
            result+=((group,"cavity",state[42],state[43],state[44]),)
        if len(state)>48 and action>=PICK_MATERIAL:
            result+=((group,"food_condition",*state[45:49]),)
        return result+((group,"light",light),(group,"shelter",cave,cold),
                       (group,"inventory",carrying,cache),(group,"fear",fear),
                       (group,"affect",mood),(group,"demonstration",peer_demo),(group,"heat",hot),(group,"smoke",smoke),(group,"fire",fire)) + (((group,"material",here,first,second),(group,"wrap",wrapped,cold,hot),(group,"material_heat",hot_source)) if action>=PICK_MATERIAL else ((group,"wrapped",bool(wrapped),cold),))

    def action_weights(self,state):
        weights=super().action_weights(state)
        h,t,f=(v/4. for v in state[:3])
        if state[3]:
            weights[4]+=4*h
            weights[GATHER]+=self.drives.curiosity*1.6
        if state[4]:
            weights[5]+=6*t
        weights[6]+=4*f
        contact=state[7]!=4 or state[9]!=4
        if state[7]!=4:
            weights[WATCH]+=2*self.drives.curiosity
            weights[SIGNAL]+=self.drives.attachment
        adult_contact=state[39] if len(state)>39 else True
        if not contact or not adult_contact:
            weights[BOND]=weights[OFFSPRING]=0.
        if not contact:
            weights[WATCH]=0.
        weights[SHARE]=(.5+2*self.drives.attachment) if state[7]!=4 and state[8]==0 and state[22] else 0.
        if state[22]:
            weights[DROP]+=(.3+state[20]) * self.drives.curiosity
        here,first,second,wrapped,ground,hot_source,carcass,pickable=state[31:39]
        allowed=(bool(pickable and not second),bool(first),bool(first and (second or ground)),
                 bool(first and (second or ground)),bool(first and not wrapped),bool(wrapped),
                 bool(first and hot_source),bool(first or (len(state)>41 and state[41]) or (len(state)>48 and state[48])),
                 bool(first),bool(first and (state[4] or (len(state)>48 and (state[40] or state[41]) and (state[46] in (1,2,3) or state[47] in (1,2,3))))),bool(first and (second or ground)))
        curiosity=self.drives.curiosity*(1-.65*max(h,t))
        for action,valid in zip(range(PICK_MATERIAL,len(POP_ACTIONS)),allowed):
            weights[action]=(.18+1.15*curiosity) if valid else 0.
        if len(state)>48 and state[48]:
            weights[TASTE_MATERIAL]+=.55*self.drives.curiosity
        if len(state)>41:
            if state[40] or state[41]:
                weights[TASTE_MATERIAL]+=.55*self.drives.curiosity
            if state[4] and first:
                weights[DIP_MATERIAL]+=.5*self.drives.curiosity
        for action in range(4):
            if state[19]&(1<<action):
                weights[action]*=.10
        weights[CATCH]=(.12+.6*self.drives.curiosity) if len(state)>49 and state[49] else 0.
        return weights

    def value(self,state,action):
        return sum(map(self.weights.get,self.features(state,action),repeat(0.)))

    def action_values(self,state):
        weights=self.action_weights(state)
        return [(-1e9 if weights[action]<=0. else self.value(state,action) if self.weights else 0.)
                for action in range(len(POP_ACTIONS))]

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-world-feature-q-v6-cognition"}


@dataclass(frozen=True)
class HumanFrame:
    name: str
    x: float
    y: float
    heading: float
    action: str
    moving: bool
    alive: bool
    health: float
    hunger: float
    thirst: float
    fatigue: float
    sleeping: bool
    mood: float
    fear: float
    thermal_load: float
    shelter: bool
    food_kg: float
    decisions: int
    goals: str
    learned_cells: int
    age_days: float
    heat_load: float
    ambient: float
    felt: float
    fire_heat: float
    smoke: float
    fires_seen: int
    material_hands: tuple
    wrapped_material: str
    wrapped_area: float
    insulation: float
    shivering: bool
    materials_seen: int
    fire_cue: str = ""
    peer_affinity: float = 0.
    child: bool = False
    peer_name: str = ""
    vessel_shapes: tuple = ()
    food_states: tuple = ()


class Population:
    def __init__(self,model,community=False):
        if model.wildlife is None:
            raise ValueError("Population requires a mapped starting habitat with a river and cave")
        self.model=model
        self.wildlife=model.wildlife
        self.region=self.wildlife.region
        self.nav=HabitatNavigation(self.region,self.wildlife.food_sites)
        self.weather=LocalWeather(model,tree_fuel=True)
        self.materials=MaterialWorld(model,self.nav,self.weather)
        self.wildlife.enable_population_species()
        self.wildlife.carcass_sink=self.materials.add_carcass
        self.wildlife.fire_exposure=self.materials.food_heat_at
        self.rng=Random(model.seed^0x905E51)
        self.people=[]
        entrance=tuple(map(float,self.region.xy(0.,0.)))
        out=self.nav.cell(*entrance)
        names=(*ADULT_NAMES,*CHILD_NAMES) if community else ADULT_NAMES[:2]
        self.community=community
        axes=[]
        if community:
            for _ in range(5):
                axis=[.35]*5+[.55]*10+[.75]*5
                self.rng.shuffle(axis)
                axes.append(axis)
        for index,(name,cell) in enumerate(zip(names,self.nav.spawn(len(names)))):
            seed=self.rng.getrandbits(63)
            traits=Random(seed^0xAA513)
            child=index>=20
            age=(4. if index==20 else 8.) if child else (float(traits.randint(26 if index<2 else 19,38)) if community else 20.)
            values=[axis[index] for axis in axes] if community and not child else [traits.choice((.35,.55,.75)) for _ in range(5)]
            base_curiosity=values[1]
            if child:
                values[1]=min(1.,values[1]+.28*(1-age/18.))
                values[2]=values[3]=0.
            drives=Drives(*values)
            body=Body(cell,heading=SharedHabitat.bearing(cell,out),drives=drives)
            family=(20,21,1-index) if community and index<2 else (0,1,41-index) if child else ()
            person=Individual(name,body,WorldLearner(name,seed,drives),index,age_days=age*365.2422,
                              sex="male" if index%2==0 else "female",child=child,family=family,
                              base_curiosity=base_curiosity,speed=(.65 if age==4. else .85) if child else WALK_SPEED,
                              food_scale=(.50 if age==4. else .72) if child else 1.)
            person.cognition.persistence=traits.uniform(.25,.85)
            person.cognition.hunting_drive=traits.uniform(.25,.85)
            person.affinities.update({i:.45 for i in family})
            self.people.append(person)
        self.bodies=[p.body for p in self.people]
        self.cache={}
        self.events=deque(maxlen=400)
        self.key_events=deque(maxlen=1500)
        self.milestones={}
        self.ledger=Counter()
        self.performance=Counter()
        self.ticks=0
        self.time=0.
        self.end=0.
        self.plan=None
        self.frame_time=0.
        self.bond_agreements=0
        self.offspring_agreements=0
        self.contacts=[p.counters for p in self.people]
        self.history=[]
        self.social_pairs=set()
        self.active_social_pairs=set()
        self.effective_clothing=set()
        self.clothing_users=set()
        self.effective_ground_fires=set()
        self.ground_fire_users=set()
        self._begin()
        self.history.append(self.progress())

    @property
    def all_dead(self):
        return not any(p.body.alive for p in self.people)

    def event(self,kind,actor=None,target=None):
        item=dict(tick=self.ticks,day=self.model.day,second=self.time,kind=kind,actor=actor,target=target)
        self.events.append(item)
        if kind not in ("ate","drank","gather","drop"):
            self.key_events.append(item)
            self.milestones.setdefault((actor or "world",kind),item)

    def _plant_stock(self,cell):
        sites=self.nav.plants.get(cell)
        if not sites:
            return 0.
        budget=self.wildlife.food_budget[0]
        return sum(float(budget[j,self.wildlife.food_sites[j].food]) for j in sites)

    def _food_at(self,cell):
        return self._plant_stock(cell)+(float(self.cache[cell].sum()) if cell in self.cache else 0.)

    def _light(self,p,sun):
        x,y=self.nav.xy(p.body.position)
        _,n=self.region.coordinates_sn(x,y)
        if any(hypot(x-fx,y-fy)<9. and intensity>.08 for fx,fy,intensity in self.weather.material_fires):
            return 1
        if self.nav.sheltered(p.body.position) and n>self.region.site.cave_mouth_m+7.:
            return 0
        if sun<-8:
            return 0
        if sun<2 or self.nav.sheltered(p.body.position):
            return 1
        return 2

    def _contact(self,p):
        p.peer_id=None
        if not p.body.alive or p.sleep_ticks>0:
            return 4,3,4
        a=p.body.position
        candidates=[]
        for peer in self.people:
            if peer is p or not peer.body.alive:
                continue
            b=peer.body.position
            d=distance(a,b)
            if d>28.:
                continue
            visible=d<2.1 or self.nav.can_see(a,p.body.heading,p.light_band,b)
            heard=peer.body.signaling and not (self.nav.sheltered(a)!=self.nav.sheltered(b) and d>9.)
            if not (visible or heard):
                continue
            if visible:
                p.peer_memories[peer.number]=(b,self.ticks)
                if d<=5.:
                    p.shared_place=a
            family=peer.number in p.family
            priority=d-(9. if family else 0.)+(12. if not visible else 0.)
            offer=peer.cognition.offer
            if visible and peer.body.signaling and offer is not None and offer[0]==p.number and self.ticks-offer[1]<=4:
                priority-=18.
            joint=p.cognition.joint
            if visible and joint is not None and joint is peer.cognition.joint and not joint.completed and self.ticks<joint.expires:
                priority-=18.
            candidates.append((priority,peer.number,d,visible,heard))
        if not candidates:
            remembered=[(i,c,tick) for i,(c,tick) in p.peer_memories.items() if self.ticks-tick<720 and c!=a]
            if remembered:
                i,c,tick=min(remembered,key=lambda v:(distance(a,v[1])-(12. if v[0] in p.family else 0.),-v[2],v[0]))
                p.known_peer=c
                p.last_peer_seen=tick
                p.peer_affinity=p.affinities.get(i,0.)
            else:
                p.known_peer=None
            return 4,3,4
        _,i,d,visible,heard=min(candidates)
        peer=self.people[i]
        p.peer_id=i
        p.peer_affinity=p.affinities.get(i,0.)
        direction=SharedHabitat.bearing(a,peer.body.position)
        if direction==4:
            direction=1 if p.number<i else 3
        if visible:
            p.known_peer=peer.body.position
            p.last_peer_seen=self.ticks
        return direction if visible else 4,(0 if d<=3 else 1 if d<=8 else 2) if visible else 3,direction if heard else 4

    def _affinity(self,p,i,delta):
        if i is not None:
            p.affinities[i]=clip(p.affinities.get(i,0.)+delta)
            if p.peer_id==i:
                p.peer_affinity=p.affinities[i]

    def _resolve_offers(self,actions,prior_offers,contacts,peers,targets):
        reward=[0.]*len(self.people)
        resolved=set()
        for i,j in enumerate(peers):
            if j is None or i in resolved or j in resolved or peers[j]!=i:
                continue
            a,b=self.people[i],self.people[j]
            if a.child or b.child or not a.body.alive or not b.body.alive or a.sleep_ticks or b.sleep_ticks:
                continue
            if distance(a.body.position,b.body.position)>3.:
                continue
            for intention,act,attrs in ((1,BOND,("intimacy_need","attachment_need")),(2,OFFSPRING,("offspring_need","attachment_need"))):
                mutual=actions[i]==actions[j]==act
                response=any(actions[k]==act and prior_offers[l]==intention and targets[l]==k and actions[l] in (6,ORIENT,act) for k,l in ((i,j),(j,i)))
                if not (mutual or response):
                    continue
                if intention==1:
                    self.bond_agreements+=1
                else:
                    self.offspring_agreements+=1
                self.event("mutual_bond" if intention==1 else "mutual_offspring_intention",a.name,b.name)
                for person in (a,b):
                    body=person.body
                    reward[person.number]=.30*sum(getattr(body,k) for k in attrs)*body.physical_capacity()
                    for k in attrs:
                        setattr(body,k,0.)
                    body.offer=0
                    person.offer_target=None
                resolved.update((i,j))
                break
        return reward

    def _water_sound(self,p):
        x,y=self.nav.xy(p.body.position)
        if self.nav.sheltered(p.body.position):
            return 4
        s,n=self.region.coordinates_sn(x,y)
        if float(self.region.river_distance(x,y))>self.region.site.river_width_m/2+72.:
            return 4
        gx,gy=self.region.xy(s,self.region.river_center(s))
        return SharedHabitat.bearing(p.body.position,self.nav.cell(float(gx),float(gy)))

    def _thermal(self,p,second):
        x,y=self.nav.xy(p.body.position)
        sheltered=self.nav.sheltered(p.body.position)
        p.ambient,p.felt,p.fire_heat,p.smoke,nearest=self.weather.microclimate(x,y,sheltered,second)
        p.insulation=self.materials.insulation(p)
        p.felt+=10.*p.insulation
        p.cold=clip((10.-p.felt)/22.)
        p.hot=clip((p.felt-29.)/18.)
        p.shivering=p.cold>.18 and p.body.health>.10 and p.body.hunger<.92
        return nearest

    def _sense_fire(self,p,sun):
        b=p.body
        nearest=self._thermal(p,self.time)
        p.fire_target=None
        p.plume_direction=4
        p.fire_cue=""
        sheltered=self.nav.sheltered(b.position)
        sources=self.weather.material_fires if sheltered else (*self.weather.fire_frame,*self.weather.material_fires)
        if sources:
            visible=[]
            cues=[]
            px,py=self.nav.xy(b.position)
            heading=DIRECTIONS[b.heading]
            _,_,_,wind,_=self.weather.atmosphere(self.time)
            wx,wy=wind
            speed=max(.01,hypot(wx,wy))
            for x,y,intensity in sources:
                target=self.nav.cell(x,y)
                d=hypot(px-x,py-y)
                bearing=SharedHabitat.bearing(b.position,target)
                if self.nav.can_see(b.position,b.heading,p.light_band,target,(150. if sun<0 else 65.)*(.65+.35*intensity)):
                    visible.append((d,target))
                    if target not in p.known_fires:
                        p.known_fires.add(target)
                        p.counters["fire_cells_seen"]+=1
                        if p.counters["fire_cells_seen"]==1:
                            self.event("first_fire_seen",p.name,[x,y])
                elif not sheltered and sun>0. and intensity>.12 and 0.<d<=180. and ((x-px)*heading[0]-(y-py)*heading[1])>=.30*d:
                    cues.append((d,bearing,"smoke_plume"))
                    if target not in p.seen_plumes:
                        p.seen_plumes.add(target)
                        p.counters["smoke_plumes_seen"]+=1
                        if p.counters["smoke_plumes_seen"]==1:
                            self.event("first_smoke_plume_seen",p.name,bearing)
                downwind=(wx*(px-x)+wy*(py-y))/speed
                crosswind=abs(-wy*(px-x)+wx*(py-y))/speed
                if not sheltered and intensity>.06 and 0.<downwind<180. and crosswind<8.+downwind*.27:
                    cues.append((d,bearing,"smoke_smell"))
                if d<=12.+18.*intensity:
                    cues.append((d,bearing,"crackling"))
                if sun<0. and not sheltered and d<=90.*intensity:
                    cues.append((d,bearing,"glow"))
            if visible:
                _,p.fire_target=min(visible)
                p.fire_cue="flame"
                p.last_fire_bearing=SharedHabitat.bearing(b.position,p.fire_target)
                p.last_fire_cue_tick=self.ticks
            elif cues:
                _,p.plume_direction,p.fire_cue=min(cues)
                p.last_fire_bearing=p.plume_direction
                p.last_fire_cue_tick=self.ticks
                key="sensed_"+p.fire_cue
                if not p.counters[key]:
                    self.event("first_"+p.fire_cue,p.name,p.plume_direction)
                p.counters[key]+=1
            if nearest and (p.fire_heat>9. or p.smoke>.45):
                p.threat=self.nav.cell(nearest[1],nearest[2])
                p.fear=max(p.fear,min(1.,p.fire_heat/32.+p.smoke))
        return 1 if p.fire_target is not None else 2 if p.plume_direction!=4 else 0

    def _sense(self,p,sun,animals,nearby=()):
        b=p.body
        p.light_band=self._light(p,sun)
        visible=self.nav.visible(b.position,b.heading,p.light_band)
        p.last_visible=visible
        p.remember_cells(visible)
        p.remember_cell(b.position)
        known_material_food=bool(p.counters["meat_kg_eaten"] or p.counters["fruit_kg_eaten"])
        known_food_cells=set()
        if known_material_food:
            known_food_cells={c for c in visible if c in self.materials.cells and
                              self.materials.recognized_food(p,self.materials.ground_items(c)) is not None}
        b.memory.remember(b.position,self._food_at(b.position)>.0005 or b.position in known_food_cells,self.nav.drinkable(b.position),self.ticks)
        water_visible,shelter_visible,plant_visible=self.nav.visible_resources(b.position,b.heading,p.light_band)
        food_candidates=plant_visible.union(c for c in self.cache if c in visible)
        food_visible={c for c in food_candidates if self._food_at(c)>.0005}|known_food_cells
        tick=self.ticks
        b.memory.cells.update(dict.fromkeys(visible,(False,False,tick)))
        b.memory.cells.update(dict.fromkeys(water_visible,(False,True,tick)))
        b.memory.cells.update((c,(True,c in water_visible,tick)) for c in food_visible)
        b.memory.food.difference_update(visible)
        b.memory.food.update(food_visible)
        b.memory.water.difference_update(visible)
        b.memory.water.update(water_visible)
        p.known_shelter.update(shelter_visible)
        walls=0
        for action in range(4):
            edge=(b.position,offset(b.position,action))
            if not self.nav.edge(b.position,action):
                p.remember_barrier(edge)
                walls|=1<<action
            else:
                p.remember_cell(edge[1])
        def cue(known,here):
            if here:
                return 4,0,CUE_SEEN
            if not known:
                return 4,4,CUE_NONE
            cell=min(known,key=lambda c:(c not in visible,distance(b.position,c),c))
            d=distance(b.position,cell)
            return SharedHabitat.bearing(b.position,cell),1 if d<=4 else 2 if d<=12 else 3,CUE_SEEN if cell in visible else CUE_REMEMBERED
        food_here=bool(p.carried.sum()>.0005 or self._food_at(b.position)>.0005 or b.position in known_food_cells or
                       (known_material_food and self.materials.recognized_food(p,self.materials.hands(p)) is not None))
        water_here=self.nav.drinkable(b.position)
        food=cue(b.memory.food,food_here)
        water=cue(b.memory.water,water_here)
        if water[2]==CUE_NONE:
            sound=self._water_sound(p)
            if sound!=4:
                water=(sound,3,CUE_SMELLED)
        b.resource_cues=food,water
        contact=self._contact(p)
        peer=self.people[p.peer_id] if p.peer_id is not None else None
        adult_contact=bool(peer and not p.child and not peer.child)
        offer=peer.body.offer if adult_contact and peer.offer_target==p.number else 0
        danger=0.
        p.threat=None
        for v in animals:
            if v.guild==6:
                target=self.nav.cell(v.x,v.y)
                if self.nav.can_see(b.position,b.heading,p.light_band,target):
                    severity=1.-min(1.,distance(b.position,target)/30.)
                    if severity>danger:
                        danger=severity
                        p.threat=target
        p.fear=max(p.fear*.985,danger)
        sheltered=self.nav.sheltered(b.position)
        fire_visible=self._sense_fire(p,sun)
        material=self.materials.observe(p,visible)
        held=self.materials.hands(p)
        local=p.material_candidate
        local_water=self.materials.accessible_water(p,[],self.materials.ground_items(b.position))
        if local_water is None:
            p.water_memory.pop(b.position,None)
        if local_water is not None and local_water.form in p.water_uses:
            p.water_memory[b.position]=self.ticks
            if len(p.water_memory)>24:
                p.water_memory.pop(next(iter(p.water_memory)))
        water_material=(water_band(sum(v.water_l for v in held)),water_band(local_water.water_l if local_water else 0.),
                        int(bool(held and held[0].capacity_l>0.)),int(bool(len(held)>1 and held[1].capacity_l>0.)),
                        int(bool(local and local.capacity_l>0.)))
        food_object=self.materials.accessible_food(p,held)
        food_material=(local.food_state if local else 0,held[0].food_state if held else 0,
                       held[1].food_state if len(held)>1 else 0,food_object.food_state if food_object else 0)
        p.state=(need_band(b.hunger),need_band(b.thirst),need_band(b.fatigue),
                 int(food_here),int(water_here),food[0],water[0],*contact,
                 need_band(b.intimacy_need),need_band(b.offspring_need),need_band(b.attachment_need),
                 offer,food[1],water[1],food[2],water[2],need_band(1-b.health),walls,
                 int(sheltered),p.light_band,int(min(4,p.carried.sum()/p.carry_capacity*4+.99)),need_band(p.cold),
                 need_band(p.fear),int((p.mood+1)*2),int(b.position in self.cache),
                 int(bool(p.witnessed)),need_band(p.hot),need_band(p.smoke),fire_visible,*material,int(adult_contact),*water_material,*food_material)
        visible_animals=[]
        prey=[]
        for identity,guild,x,y,moving in nearby:
            cell=self.nav.cell(x,y)
            if self.nav.can_see(b.position,b.heading,p.light_band,cell):
                visible_animals.append((distance(b.position,cell),identity,guild,cell,moving))
                if guild in (2,3):
                    px,py=self.nav.xy(b.position)
                    prey.append((hypot(px-x,py-y),identity,guild,cell,moving))
        closest=min(visible_animals,default=None)
        p.prey_seen=min(prey,default=None)
        catchable=(p.prey_seen and p.prey_seen[0]<=1.5 and self.ticks>=p.cognition.next_hunt and
                   max(b.thirst,b.fatigue,p.thermal_load,p.heat_load)<.62 and p.fear<.35 and p.smoke<.20)
        p.state+=(int(bool(catchable)),)
        if self.ticks and self.ticks//720!=p.cognition.last_environment_slot:
            p.cognition.observe_environment(self.ticks,b.position,sheltered,p.ambient,len(food_visible.intersection(plant_visible)),len(plant_visible),p.cold)
        p.cognition.cold_experienced|=p.cold>.07
        p.animal_seen=closest
        p.animal_focus=closest[3] if closest else None
        p.inquiry_context=self._inquiry_context(p,p.state)
        return p.state

    def _inquiry_context(self,p,state):
        held=self.materials.hands(p)
        local=p.material_candidate
        worn=self.materials.worn(p)
        def wet(item):
            return 0 if item is None else 1+min(3,int(max(0.,item.wet)*4))
        return (state[3],state[4],state[20],state[21],int(state[7]!=4 and state[8]==0),
                state[22],state[31],state[32],state[33],state[34],state[36],state[30],
                int(bool(local and local.burning) or any(v.burning for v in held) or any(v.burning for v in self.materials.ground_items(p.body.position))),
                wet(local),wet(held[0] if held else None),wet(held[1] if len(held)>1 else None),wet(worn),
                p.animal_seen[2]+1 if p.animal_seen else 0,int(p.animal_seen[4]) if p.animal_seen else 0,state[19],*state[40:49],
                tuple(sorted({(CODE[v.kind],wet(v)) for v in self.materials.ground_items(p.body.position)})))

    def _needs(self,p):
        b=p.body
        return b.hunger,b.thirst,b.fatigue,p.thermal_load,p.heat_load

    def _practical_choice(self,p,state):
        b=p.body
        if b.thirst>.62 or p.anticipated[1]>.78 or b.fatigue>.92 or p.fear>.45 or p.smoke>.28 or p.fire_heat>9. or (b.hunger>.80 and (state[3] or b.memory.food)):
            return None
        if p.foresight.pending is not None:
            _,cell,_,tick=p.foresight.pending
            if cell==b.position and self.ticks-tick<=1:
                p.last_mode="observe_delayed_effect"
                p.goal=None
                p.route=()
                return WATCH,1
        warmth=max(p.cold,p.anticipated[3])
        hunger=p.anticipated[0] if not state[3] else 0.
        demand=max(warmth,hunger)
        if demand<.12 or not (p.foresight.practices or p.foresight.consolidated or p.foresight.warm_places or p.fire_heat>=2.):
            return None
        if p.bot.rng.random()>=min(.85,.15+demand*p.bot.drives.survival):
            return None
        if warmth>=.12 and b.hunger<.80 and p.fire_heat>=2. and p.cold<.20:
            p.last_mode="use_experienced_warmth"
            p.goal=None
            p.route=()
            return 6,1
        for cell,(gain,tick) in (sorted(p.foresight.warm_places.items(),key=lambda v:distance(b.position,v[0]))[:2] if warmth>=.12 and b.hunger<.80 else ()):
            if cell!=b.position and cell in p.known_cells and self.ticks-tick<720 and distance(b.position,cell)<80.:
                route=self._path(p,cell)
                if route:
                    p.goal,p.route=cell,route
                    p.last_mode="seek_experienced_warmth"
                    p.foresight.stats["warm_place_returns"]+=1
                    return route[0],min(MAX_STRIDE,len(route))
        allowed=[w>0. for w in p.bot.action_weights(state)]
        for a in range(4):
            allowed[a]=False
        allowed[BOND]=allowed[OFFSPRING]=allowed[SIGNAL]=allowed[CATCH]=False
        context=p.inquiry_context or self._inquiry_context(p,state)
        plan=p.foresight.useful_practice(context,allowed,self.ticks,(hunger,0.,0.,warmth if b.hunger<.80 else 0.,0.))
        if plan is None:
            return None
        key,kind,action,target=plan
        if kind=="seek":
            practice=p.foresight.practice(key)
            desired=[code//3 for code in practice.context[:3] if code]
            if practice.extra_context:
                extra={CODE[k] for k in practice.materials if k in CODE}-set(desired)
                desired.extend(v for v in extra if not any(c==v for c,_ in context[29]))
            held=[code//3 for code in context[7:9] if code]
            missing=[v for v in desired if v not in held]
            local=p.material_candidate
            if missing and len(p.hands)<2 and state[38] and local and CODE.get(local.kind) in missing:
                kind,action="prepare",PICK_MATERIAL
            elif missing:
                targets=((distance(b.position,c),i,c) for i,c in p.material_seen.items()
                         if CODE.get(p.material_kinds.get(i)) in missing and c!=b.position and
                         (c not in p.last_visible or i in self.materials.cells.get(c,())) and distance(b.position,c)<80.)
                best=min(targets,default=None)
                if best is not None:
                    target=best[2]
            if kind=="seek":
                if target==b.position or target not in p.known_cells or distance(b.position,target)>100.:
                    p.foresight.cooldowns[key]=self.ticks+30
                    return None
                route=self._path(p,target)
                if not route:
                    p.foresight.cooldowns[key]=self.ticks+30
                    return None
                p.goal,p.route=target,route
                p.foresight.attempt(key,"seek",self.ticks)
                p.last_mode="prepare_experienced_action"
                return route[0],min(MAX_STRIDE,len(route))
        p.goal=None
        p.route=()
        p.foresight.attempt(key,kind,self.ticks)
        p.practical_choice=(key,kind)
        p.last_mode="repeat_experienced_action" if kind=="repeat" else "prepare_experienced_action"
        return action,1

    def _research_choice(self,p,state):
        b=p.body
        need=max(b.hunger,b.thirst,b.fatigue,p.thermal_load,p.heat_load)
        short=p.foresight.forecast(self._needs(p))
        if (need>=.65 or max(short)>=.76 or p.fear>.45 or p.smoke>.28 or p.fire_heat>9. or
            not (p.inquiry.questions or p.animal_seen)):
            return None
        if p.bot.rng.random()>=min(.65,.40*p.bot.drives.curiosity*(1.-.55*need)*p.cognition.motivation()):
            return None
        allowed=[w>0. for w in p.bot.action_weights(state)]
        for direction in range(4):
            allowed[direction]=not bool(state[19]&(1<<direction))
        allowed[4]=bool(state[3])
        allowed[5]=bool(state[4])
        allowed[GATHER]=bool(state[3]) and p.carried.sum()<p.carry_capacity-1e-4
        allowed[DROP]=bool(state[22])
        allowed[BOND]=allowed[OFFSPRING]=False
        allowed[SIGNAL]=allowed[CATCH]=False
        if p.animal_seen:
            allowed[WATCH]=True
        context=p.inquiry_context or self._inquiry_context(p,state)
        study=p.inquiry.propose(context,allowed,b.position,self.ticks,priority=lambda a:.45*p.cognition.confidence(a)+.32*(p.inquiry.questions[a].reason in ("novel_result","effect_lost","observed_example"))-.025*p.inquiry.questions[a].attempts)
        if study is not None:
            if study.kind=="seek":
                target=study.location
                if target not in p.known_cells or distance(b.position,target)>100.:
                    study=None
                else:
                    route=self._path(p,target)
                    if route:
                        p.goal=target
                        p.route=route
                        p.research_study=Study("seek",route[0],study.question,target)
                        p.last_mode="research_seek_context"
                        return route[0],min(MAX_STRIDE,len(route))
                    study=None
            else:
                p.research_study=study
                p.goal=None
                p.route=()
                p.last_mode="research_test" if study.kind=="test" else "research_prepare"
                if study.action==WATCH and p.animal_seen:
                    p.last_mode="research_observe_animal"
                return study.action,MAX_STRIDE if study.action<4 else 1
        if p.animal_seen and (WATCH not in p.inquiry.evidence or p.bot.rng.random()<.30):
            p.goal=None
            p.route=()
            p.last_mode="research_observe_animal"
            return WATCH,1
        if p.inquiry.questions and state[7]!=4 and state[8]==0 and p.bot.rng.random()<.40:
            p.goal=None
            p.route=()
            p.last_mode="research_observe_peer"
            return WATCH,1
        return None

    def _path(self,p,target):
        start=p.body.position
        if start==target:
            return ()
        avoid=frozenset(c for c in getattr(self,"_occupied_rest_cells",()) if c!=start and (c in p.last_visible or distance(start,c)<=CELL+0.1))
        if target not in p.known_cells or target in avoid:
            return None
        if p.goal==target and p.route:
            cell=start
            for direction in p.route:
                nxt=offset(cell,direction)
                if nxt in avoid or nxt not in p.known_cells or (cell,nxt) in p.blocked:
                    break
                cell=nxt
            else:
                if cell==target:
                    self.performance["reused_paths"]+=1
                    return p.route
        failed=(start,target,len(p.known_cells),len(p.blocked),avoid)
        if failed in p.failed_paths:
            self.performance["cached_failed_paths"]+=1
            return None
        revision=failed[2:]
        start_key,target_key=path_key(start),path_key(target)
        regions=p.disconnected_regions.get(revision,())
        if any(start_key in region and target_key not in region for region in regions):
            self.performance["disconnected_path_hits"]+=1
            return None
        self.performance["path_searches"]+=1
        heap=[(distance(start,target),0,start_key)]
        cost={start_key:0}
        known=p.known_cells
        blocked=p.blocked
        if p.path_graph_revision!=revision[:2]:
            p.path_graph_revision=revision[:2]
            p.path_graph.clear()
        graph=p.path_graph
        avoid_keys={path_key(c) for c in avoid}
        tx,ty=target
        while heap and len(cost)<2000:
            _,g,cell=heappop(heap)
            if g!=cost[cell]>>2:
                continue
            if cell==target_key:
                result=[]
                while cell!=start_key:
                    action=cost[cell]&3
                    result.append(action)
                    cell-=PATH_DELTAS[action]
                return tuple(result[::-1])
            new=g+1
            packed_cost=new<<2
            adjacent=graph.get(cell)
            if adjacent is None:
                adjacent=tuple((action,nxt_key,nxt[0],nxt[1]) for action,nxt,edge,nxt_key in path_neighbours(cell) if nxt in known and edge not in blocked)
                if len(graph)<8192:
                    graph[cell]=adjacent
            for action,nxt,x,y in adjacent:
                if nxt in avoid_keys:
                    continue
                previous=cost.get(nxt)
                if previous is None or new<previous>>2:
                    cost[nxt]=packed_cost|action
                    heappush(heap,(new+hypot(x-tx,y-ty),new,nxt))
        if not heap and len(cost)<2000:
            if revision not in p.disconnected_regions and len(p.disconnected_regions)>=4:
                p.disconnected_regions.pop(next(iter(p.disconnected_regions)))
            p.disconnected_regions[revision]=(*regions[-3:],frozenset(cost))
        if len(p.failed_paths)>=256:
            p.failed_paths.pop(next(iter(p.failed_paths)))
        p.failed_paths[failed]=True
        return None

    def _count_forecast(self,p,kind):
        indexes={"food":(0,),"trend_gather":(0,),"water":(1,),"shelter":(2,3,4)}.get(kind,())
        if any(p.anticipated[i]-self._needs(p)[i]>.05 for i in indexes):
            p.foresight.stats["choices_with_forecast"]+=1
        short=p.foresight.forecast(self._needs(p))
        if any(p.anticipated[i]-short[i]>.02 for i in indexes):
            p.cognition.stats["trend_guided_choices"]+=1

    def _goal_action(self,p,target,kind,action):
        if target==p.body.position:
            p.goal=None
            p.route=()
            p.last_mode="urgent_"+kind
            return action,1
        route=self._path(p,target)
        if route:
            p.goal,p.route=target,route
            p.last_mode="urgent_"+kind
            return route[0],min(MAX_STRIDE,len(route))
        return None

    def _urgent_choice(self,p,state):
        b=p.body
        needs=self._needs(p)
        forecast=p.anticipated
        priorities=[]
        for i,k in enumerate(("food","water","shelter","cold","heat")):
            level=needs[i]
            if level>=.72 or (forecast[i]>=.84 and level>=.55):
                priorities.append((level+.20*forecast[i]+(.08 if k=="water" else 0.),k))
        for _,kind in sorted(priorities,reverse=True):
            if kind=="water":
                item=self.materials.accessible_water(p)
                if item is not None and b.thirst>.30 and (item.form in p.water_uses or p.bot.rng.random()<.30+.55*p.bot.drives.curiosity):
                    p.counters["urgent_water_choices"]+=1
                    return self._goal_action(p,b.position,"water_vessel",TASTE_MATERIAL)
                if state[4] and self.ticks>=p.water_failed.get(b.position,0):
                    p.counters["urgent_water_choices"]+=1
                    return self._goal_action(p,b.position,"water",5)
                known=b.memory.water.union(p.water_memory)
                targets=nsmallest(6,(c for c in known if c!=b.position and self.ticks>=p.water_failed.get(c,0)),
                                  key=lambda c:(distance(b.position,c)*(.85 if p.goal==c else 1.),c))
                for target in targets:
                    result=self._goal_action(p,target,"water",5)
                    if result:
                        p.counters["urgent_water_choices"]+=1
                        return result
                    p.counters["water_paths_failed"]+=1
                direction=state[6]
                if targets:
                    direction=SharedHabitat.bearing(b.position,targets[0])
                if direction!=4 and not state[19]&(1<<direction) and (targets or state[17]==CUE_SMELLED):
                    p.goal=None
                    p.route=()
                    p.last_mode="urgent_water_cue"
                    p.counters["urgent_water_choices"]+=1
                    return direction,MAX_STRIDE
                if b.thirst>.86:
                    choices=[a for a in range(4) if not state[19]&(1<<a)]
                    if choices:
                        p.goal=None
                        p.route=()
                        p.last_mode="urgent_water_search"
                        p.counters["urgent_water_searches"]+=1
                        action=p.bot.rng.choices(choices,weights=[1./(1+p.visits[offset(b.position,a)]) for a in choices])[0]
                        return action,MAX_STRIDE
            elif kind=="food":
                edible=self.materials.accessible_food(p)
                if edible is not None:
                    product="meat" if edible.kind in ("meat","carcass") else "fruit"
                    if p.counters[product+"_kg_eaten"]>0:
                        return self._goal_action(p,b.position,"experienced_food",TASTE_MATERIAL)
                if state[3]:
                    return self._goal_action(p,b.position,"food",4)
                for target in nsmallest(3,b.memory.food,key=lambda c:(distance(b.position,c),c)):
                    if target!=b.position:
                        choice=self._goal_action(p,target,"food",4)
                        if choice:
                            return choice
            elif kind in ("shelter","cold","heat"):
                if kind=="shelter" and b.fatigue>.84 and max(p.cold,p.hot)<.45:
                    return self._goal_action(p,b.position,"rest",6)
                if kind=="cold" and p.fire_heat>=2. and p.fire_heat<9. and p.cold<.20:
                    return self._goal_action(p,b.position,"warmth",6)
                if state[20] and (kind=="shelter" or (kind=="cold" and p.cold<.35) or (kind=="heat" and p.hot<.35)):
                    return self._goal_action(p,b.position,"shelter",6)
                for target in nsmallest(3,p.known_shelter,key=lambda c:(distance(b.position,c),c)):
                    if target!=b.position:
                        choice=self._goal_action(p,target,"shelter",6)
                        if choice:
                            return choice
        return None

    def _water_experience_choice(self,p,state):
        b=p.body
        if b.thirst>.025 and p.fear<.45 and p.smoke<.28 and p.fire_heat<9. and max(b.hunger,b.fatigue,p.thermal_load)<.78:
            item=self.materials.accessible_water(p)
            if item is not None:
                learned=item.form in p.water_uses
                chance=(.90 if b.thirst>.24 else .04) if learned else (.18+.22*b.thirst)*p.bot.drives.curiosity
                if p.bot.rng.random()<chance:
                    p.goal=None
                    p.route=()
                    p.last_mode="remembered_water_use" if learned else "probe_contained_liquid"
                    return TASTE_MATERIAL,1
        if not (p.water_uses & p.water_fills) or max(b.hunger,b.fatigue,p.thermal_load,p.heat_load)>.70 or b.thirst>.70:
            return None
        held=self.materials.hands(p)
        containers=[v for v in held if v.form in p.water_fills and v.form in p.water_uses and not v.burning and v.capacity_l-v.water_l>.05]
        known=p.water_fills & p.water_uses
        if containers and p.bot.rng.random()<min(.80,.12+p.anticipated[1]*.8):
            if state[4] and self.ticks>=p.water_failed.get(b.position,0):
                p.goal=None
                p.route=()
                p.last_mode="remembered_water_collection"
                return DIP_MATERIAL,1
            if p.anticipated[1]>.40 and sum(v.water_l for v in held)<.25:
                for target in nsmallest(3,b.memory.water,key=lambda c:(distance(b.position,c),c)):
                    if target!=b.position and self.ticks>=p.water_failed.get(target,0):
                        route=self._path(p,target)
                        if route:
                            p.goal,p.route=target,route
                            p.last_mode="seek_water_to_collect"
                            return route[0],min(MAX_STRIDE,len(route))
        if not any(v.form in known for v in held) and len(held)<2 and p.anticipated[1]>.27 and p.bot.rng.random()<.30*p.bot.drives.survival:
            candidate=p.material_candidate
            if candidate is not None and candidate.form in known and state[38]:
                p.goal=None
                p.route=()
                p.last_mode="recover_experienced_vessel"
                return PICK_MATERIAL,1
            targets=((distance(b.position,c),i,c) for i,(c,form) in p.water_vessels_seen.items() if form in known and c!=b.position
                     and (c not in p.last_visible or i in self.materials.cells.get(c,())) and distance(b.position,c)<80.)
            for _,_,target in nsmallest(3,targets):
                route=self._path(p,target)
                if route:
                    p.goal,p.route=target,route
                    p.last_mode="seek_experienced_vessel"
                    return route[0],min(MAX_STRIDE,len(route))
        return None

    def _joint_choice(self,p,state):
        b=p.body
        c=p.cognition
        if max(self._needs(p))>.63 or p.fear>.45 or p.smoke>.28 or p.fire_heat>9.:
            return None
        joint=c.joint
        if joint is not None:
            other=self.people[joint.partner if p.number==joint.leader else joint.leader]
            if not other.body.alive or self.ticks>=joint.expires or distance(b.position,other.body.position)>8.:
                joint.completed=True
                c.joint=None
                return None
            if other.sleep_ticks:
                return None
            visible=self.nav.can_see(b.position,b.heading,p.light_band,other.body.position)
            if not visible:
                direct=SharedHabitat.bearing(b.position,other.body.position)
                if direct!=4:
                    p.goal=None
                    p.route=()
                    p.last_mode="orient_joint_peer"
                    return (TURN_LEFT if (b.heading-direct)%4 in (1,2) else TURN_RIGHT),1
                return None
            if distance(b.position,other.body.position)>3.:
                route=self._path(p,other.body.position) if other.body.position in p.known_cells else None
                if route:
                    p.goal=other.body.position
                    p.route=route
                    p.last_mode="approach_joint_peer"
                    return route[0],min(2,len(route))
                return None
            action=joint.focus.action
            allowed=p.bot.action_weights(state)[action]>0.
            if p.number==joint.leader:
                if not joint.demonstrated and self.ticks-joint.last_demo>=3 and b.position==joint.focus.cell and allowed:
                    joint.last_demo=self.ticks
                    p.last_mode="demonstrate_discovery"
                    p.goal=None
                    p.route=()
                    return action,1
                if joint.demonstrated:
                    p.last_mode="watch_joint_peer"
                    p.goal=None
                    p.route=()
                    return WATCH,1
            else:
                if not joint.demonstrated:
                    p.last_mode="watch_demonstration"
                    p.goal=None
                    p.route=()
                    return WATCH,1
                if allowed and p.bot.rng.random()<.48*p.bot.drives.curiosity:
                    p.last_mode="joint_reproduce"
                    p.goal=None
                    p.route=()
                    return action,1
            return None
        if p.peer_id is None or state[7]==4 or state[8]!=0:
            return None
        peer=self.people[p.peer_id]
        offer=peer.cognition.offer
        if (offer is not None and offer[0]==p.number and self.ticks-offer[1]<=4 and peer.body.signaling and
            offer[2] is not None and p.bot.rng.random()<min(.92,.24+.55*p.bot.drives.curiosity+.18*p.bot.drives.attachment+.08*p.peer_affinity)):
            p.goal=None
            p.route=()
            p.last_mode="accept_discovery"
            return SIGNAL,1
        if (c.focus is not None and c.focus.cell==b.position and self.ticks>=c.next_offer and
            not peer.cognition.joint and p.bot.rng.random()<.30*p.bot.drives.attachment):
            p.goal=None
            p.route=()
            p.last_mode="invite_discovery"
            return SIGNAL,1
        if c.offer is not None and peer.number==c.offer[0] and self.ticks-c.offer[1]<=4:
            p.goal=None
            p.route=()
            p.last_mode="wait_discovery_response"
            return WATCH,1
        return None

    def _resolve_joint_inquiries(self,actions,peers,contacts):
        for p in self.people:
            if actions[p.number]!=SIGNAL or p.last_mode!="accept_discovery":
                continue
            index=peers[p.number]
            if index is None or contacts[p.number][0]==4:
                continue
            leader=self.people[index]
            a,b=leader.cognition,p.cognition
            if a.offer is None or a.offer[0]!=p.number or self.ticks-a.offer[1]>4 or a.offer[2] is None:
                continue
            if a.joint is not None or b.joint is not None or not p.body.alive or not leader.body.alive or distance(p.body.position,leader.body.position)>3.:
                continue
            joint=JointInquiry(leader.number,p.number,a.offer[2],self.ticks+24)
            a.joint=b.joint=joint
            a.offer=None
            a.stats["joint_invitations_accepted"]+=1
            b.stats["joint_participations"]+=1
            self.event("joint_inquiry",leader.name,{"participant":p.name,"action":POP_ACTIONS[joint.focus.action]})

    def _joint_observation(self,p,peer,action,result,materials):
        joint=p.cognition.joint
        if joint is None or joint is not peer.cognition.joint or joint.completed:
            return
        focus=joint.focus
        if (action!=focus.action or result!=focus.result or tuple(materials)!=focus.materials):
            return
        if p.number==joint.partner and peer.number==joint.leader and peer.last_mode=="demonstrate_discovery" and not joint.demonstrated:
            joint.demonstrated=True
            peer.cognition.stats["demonstrations_witnessed"]+=1
            p.cognition.stats["demonstrations_received"]+=1
            p.inquiry._open(action,p.inquiry_context,result,result,"observed_example",self.ticks)
        elif p.number==joint.leader and peer.number==joint.partner and joint.demonstrated and peer.last_mode=="joint_reproduce":
            joint.completed=True
            peer.cognition.stats["joint_reproductions"]+=1
            p.cognition.stats["joint_peer_reproductions_seen"]+=1
            self.event("joint_reproduced",peer.name,{"teacher":p.name,"action":POP_ACTIONS[action],"result":result})

    def _hunt_choice(self,p,state):
        b=p.body
        c=p.cognition
        if p.prey_seen is None:
            c.hunt_target=None
            return None
        if self.ticks<c.next_hunt or max(b.thirst,b.fatigue,p.thermal_load,p.heat_load)>.62 or p.fear>.35 or p.smoke>.20:
            return None
        gap,identity,guild,cell,moving=p.prey_seen
        active=c.hunt_target==identity
        hunger=b.hunger if p.counters["meat_kg_eaten"] else .15*b.hunger
        chance=(.08+.30*c.hunting_drive+.25*hunger)*(.75+.5*c.confidence(CATCH))*(1.5 if active else 1.)
        if p.bot.rng.random()>=min(.72,chance):
            return None
        c.hunt_target=identity
        p.goal=None
        p.route=()
        if gap<=1.5:
            p.last_mode="try_capture_animal"
            return CATCH,1
        route=self._path(p,cell) if cell in p.known_cells else None
        if route:
            p.goal=cell
            p.route=route
            p.last_mode="pursue_visible_animal"
            c.stats["pursuit_steps"]+=1
            return route[0],min(4,len(route))
        return None

    def _choose(self,p,state):
        p.research_study=None
        p.practical_choice=None
        p.cognition.advance(self.ticks)
        needs=self._needs(p)
        short=p.foresight.forecast(needs)
        p.anticipated=p.cognition.anticipate(needs,short)
        b=p.body
        if p.sleep_ticks>0 and (b.thirst>=.84 or b.hunger>=.96):
            p.sleep_ticks=0
            p.rest_ticks=0
            p.wake_until=self.ticks+20
            p.counters["critical_need_wakeups"]+=1
        if p.sleep_ticks>0 or b.fatigue>.985 and self.ticks>=p.wake_until and b.thirst<.84 and b.hunger<.96:
            if p.sleep_ticks<=0:
                p.sleep_ticks=30
                p.counters["involuntary_sleep"]+=1
            p.last_mode="sleep"
            return 6,1
        options=[]
        if p.threat is not None and p.bot.rng.random()<p.fear*p.bot.drives.survival:
            direction=SharedHabitat.bearing(p.threat,b.position)
            if direction<4 and not state[19]&(1<<direction):
                p.goal=None
                p.route=()
                p.last_mode="avoid_perceived_danger"
                return direction,MAX_STRIDE
        urgent=self._urgent_choice(p,state)
        if urgent is not None:
            return urgent
        use_water=self._water_experience_choice(p,state)
        if use_water is not None:
            return use_water
        practical=self._practical_choice(p,state)
        if practical is not None:
            return practical
        shared=self._joint_choice(p,state)
        if shared is not None:
            return shared
        hunting=self._hunt_choice(p,state)
        if hunting is not None:
            return hunting
        research=self._research_choice(p,state)
        if research is not None:
            return research
        if p.demonstration is not None and max(b.hunger,b.thirst,b.fatigue,p.thermal_load,p.heat_load)<.72:
            action,seen_cell,tick=p.demonstration
            if self.ticks-tick<=720:
                if b.position==seen_cell and (action<PICK_MATERIAL or p.bot.action_weights(state)[action]>0.) and self.rng.random()<.65*p.bot.drives.curiosity:
                    p.counters["imitation_attempts"]+=1
                    p.last_mode="imitate_observed_action"
                    return action,1
                if b.position!=seen_cell and seen_cell in p.known_cells:
                    d=distance(b.position,seen_cell)
                    score=.32*p.bot.drives.curiosity/(1+d/28.)*(1-.8*max(b.hunger,b.thirst,b.fatigue))
                    options.append((score,"observed_example",seen_cell,SharedHabitat.bearing(b.position,seen_cell),action))
            else:
                p.demonstration=None
        for kind,need,sites,act in (("food",p.anticipated[0],b.memory.food,4),
                                    ("water",p.anticipated[1],b.memory.water,5),
                                    ("shelter",max(.5*p.anticipated[2],p.cold*.8,p.anticipated[3]*.85,p.hot*.85,p.anticipated[4]*.9),p.known_shelter,6)):
            if kind=="food" and state[3] or kind=="water" and state[4] or kind=="shelter" and state[20]:
                destinations=[b.position]
            else:
                destinations=nsmallest(3,sites,key=lambda c:(distance(b.position,c),c))
            attempts=p.skill_trials[kind,act]
            relief=p.skill_relief.get((kind,act),0.)
            evidence=min(1.,relief/(.12*max(1,attempts)))
            for target in destinations:
                d=distance(b.position,target)
                scale=63. if kind!="shelter" else 63.+180.*p.thermal_load
                score=max(0.,need-.13)*(.69+.31*evidence)/(1+d/scale)
                if kind=="shelter" and p.thermal_load>.30:
                    score+=.60*p.thermal_load*p.bot.drives.survival/(1+d/scale)
                if not attempts:
                    score*=.84+.16*p.bot.drives.curiosity
                if kind=="shelter" and target==b.position:
                    score*=max(b.fatigue,p.thermal_load,p.heat_load,p.hot)
                if target==b.position:
                    direct=act
                    if act==4 and not state[3] or act==5 and not state[4]:
                        continue
                else:
                    direct=SharedHabitat.bearing(b.position,target)
                options.append((score,kind,target,direct,act))
        if state[6]!=4 and state[17]==CUE_SMELLED:
            options.append((max(0.,b.thirst-.08)*.55,"water_sound",None,state[6],5))
        contact=state[7]!=4
        audible=state[9]!=4
        independence=1.-.75*max(b.hunger,b.thirst,b.fatigue,p.thermal_load)
        social=(.23+.72*b.attachment_need+.36*p.peer_affinity)*p.bot.drives.attachment*independence
        if p.peer_id in p.family:
            social*=1.35 if not p.child else 1.65
        if p.child and p.peer_id in p.family and max(b.hunger,b.thirst,b.fatigue)>.45 and self.ticks-p.last_peer_signal>12:
            options.append((.50*max(b.hunger,b.thirst,b.fatigue)*p.bot.drives.attachment,"signal_need",b.position,SIGNAL,SIGNAL))
        if contact or audible:
            if audible and not contact and self.ticks-p.last_peer_signal>12:
                options.append((social*.72,"answer_peer",b.position,SIGNAL,SIGNAL))
            if contact and state[8]==0:
                if b.attachment_need>.12:
                    options.append((social*.36,"attend_peer",b.position,WATCH,WATCH))
                if p.carried.sum()>.08 and b.hunger<.65:
                    receiver=self.people[p.peer_id] if p.peer_id is not None else None
                    care=(2.6 if receiver.distress_signal else 1.8) if receiver and receiver.child and receiver.number in p.family and not p.child else 1.
                    options.append((social*.48*care,"share_food",b.position,SHARE,SHARE))
            if contact and p.known_peer is not None and distance(b.position,p.known_peer)>4.:
                d=distance(b.position,p.known_peer)
                options.append((social/(1+d/45.),"peer",p.known_peer,SharedHabitat.bearing(b.position,p.known_peer),WATCH))
            elif audible and not contact:
                options.append((social,"peer_sound",None,state[9],ORIENT))
        else:
            if p.known_peer is not None and self.ticks-p.last_peer_seen<720 and distance(b.position,p.known_peer)>3.:
                d=distance(b.position,p.known_peer)
                options.append((social/(1+d/85.),"remembered_peer",p.known_peer,SharedHabitat.bearing(b.position,p.known_peer),WATCH))
            elif p.shared_place is not None and b.attachment_need>.16 and distance(b.position,p.shared_place)>5.:
                options.append((social*.75,"shared_place",p.shared_place,SharedHabitat.bearing(b.position,p.shared_place),WATCH))
            if b.attachment_need>.16 and self.ticks-p.last_peer_signal>30:
                options.append((social*.42,"call_peer",b.position,SIGNAL,SIGNAL))
        if p.fire_target is not None and p.fire_heat<8. and p.smoke<.28 and distance(b.position,p.fire_target)>9.:
            target=min((c for c in p.last_visible if 8.<distance(c,p.fire_target)<18. and self.nav.passable(c)),
                       key=lambda c:distance(b.position,c),default=None)
            score=(.32*p.bot.drives.curiosity+.52*p.cold)*independence
            if target is not None:
                options.append((score/(1+distance(b.position,target)/45.),"observed_fire",target,SharedHabitat.bearing(b.position,target),ORIENT))
            else:
                options.append((score*.85,"observed_fire",None,SharedHabitat.bearing(b.position,p.fire_target),ORIENT))
        if p.fire_target is None and self.ticks-p.last_fire_cue_tick<40 and p.last_fire_bearing!=4 and p.fire_heat<8. and p.smoke<.28:
            options.append(((.28*p.bot.drives.curiosity+.45*p.cold)*independence,"fire_cue",None,p.last_fire_bearing,ORIENT))
        held=self.materials.hands(p)
        cold_need=max(p.cold,p.anticipated[3])
        if cold_need>.07 and self.materials.worn(p) is None:
            if held:
                benefit=p.warmth_memory.get(held[0].kind,0.)
                if benefit>.15 or self.rng.random()<.12*p.bot.drives.curiosity:
                    options.append((min(.9,cold_need*(.55+benefit*.45)+.25*p.thermal_load),"learned_cover" if benefit>.15 else "trial_cover",b.position,WRAP_MATERIAL,WRAP_MATERIAL))
            if len(held)<2:
                candidates=[(distance(b.position,c),i,c) for i,c in p.material_seen.items() if p.warmth_memory.get(p.material_kinds.get(i),0.)>.15 and c!=b.position and distance(b.position,c)<80. and (c not in p.last_visible or i in self.materials.cells.get(c,()))]
                if candidates:
                    d,identity,target=min(candidates)
                    options.append(((cold_need+.4*p.thermal_load)*.85/(1+d/35.),"remembered_cover",target,SharedHabitat.bearing(b.position,target),PICK_MATERIAL))
                item=p.material_candidate
                if item and p.warmth_memory.get(item.kind,0.)>.15 and not held:
                    options.append((cold_need+.4*p.thermal_load,"known_cover",b.position,PICK_MATERIAL,PICK_MATERIAL))
        if self.materials.worn(p) and p.cold>.08 and p.warmth_memory.get(self.materials.worn(p).kind,0.)>.15:
            p.counters["learned_cover_retention_checks"]+=1
        if p.material_destination is not None and len(p.hands)<2:
            target=p.material_destination
            d=distance(b.position,target)
            score=(.17+.20*p.bot.drives.curiosity)/(1+d/18.)*(1-.8*max(b.hunger,b.thirst,b.fatigue))
            options.append((score,"material",target,SharedHabitat.bearing(b.position,target),PICK_MATERIAL))
        if (state[3] and p.carried.sum()<p.carry_capacity-.02 and p.counters["food_kg_eaten_from_carried"]>.03
            and p.anticipated[0]>p.foresight.forecast(self._needs(p))[0]+.02):
            options.append((min(.65,.15+.7*p.anticipated[0])*p.bot.drives.survival,"trend_gather",b.position,GATHER,GATHER))
        if state[38] and not state[33]:
            item=p.material_candidate
            seen=0 if item is None else p.material_attempts[item.identity]
            if seen<2:
                score=.41*p.bot.drives.curiosity*(1-.7*max(b.hunger,b.thirst,b.fatigue))/(1+seen)
                options.append((score,"material_contact",b.position,PICK_MATERIAL,PICK_MATERIAL))
        options.sort(key=lambda v:v[0],reverse=True)
        for score,kind,target,direct,act in options:
            if score<.035:
                continue
            if p.bot.rng.random()>min(.98,score*2.35+(.18 if target is not None and target==p.goal else 0.)):
                break
            if target==b.position:
                p.goal=None; p.route=()
                p.last_mode="experienced_"+kind if p.skill_relief.get((kind,act),0)>0 else "probe_"+kind
                self._count_forecast(p,kind)
                return direct,1
            if target is not None:
                if p.goal!=target or not p.route:
                    p.route=self._path(p,target) or ()
                    p.goal=target
                if not p.route:
                    continue
                action=p.route[0]
                stride=min(MAX_STRIDE,len(p.route))
                p.last_mode="seek_"+kind
                self._count_forecast(p,kind)
                return action,stride
            if direct<4 and state[19]&(1<<direct) and kind in ("fire_cue","observed_fire","peer_sound"):
                p.last_mode="orient_"+kind
                return TURN_LEFT if (b.heading-direct)%4 in (1,2) else TURN_RIGHT,1
            if direct<4 and not state[19]&(1<<direct):
                p.last_mode="investigate_"+kind
                p.goal=None; p.route=()
                stride=MAX_STRIDE
                if kind=="observed_fire" and p.fire_target is not None:
                    stride=max(1,min(stride,int((distance(b.position,p.fire_target)-9.)/CELL)))
                return direct,stride
        p.goal=None; p.route=()
        p.last_mode="learned_choice"
        if p.bot.rng.random()<max(.10,.65*p.bot.epsilon):
            weights=p.bot.action_weights(state)
            for a in range(4):
                nxt=offset(b.position,a)
                weights[a]*=(1.0+p.bot.drives.curiosity)/(1+.05*p.visits[nxt])
                if a==b.heading:
                    weights[a]*=1.5
            action=p.bot.rng.choices(range(len(POP_ACTIONS)),weights=weights,k=1)[0]
            p.last_mode="explore"
        else:
            action=p.bot.action(state)
        worn=self.materials.worn(p)
        if action==UNWRAP_MATERIAL and worn and (p.cold>.07 or p.anticipated[3]>.10 or p.ambient<10.) and p.warmth_memory.get(worn.kind,0.)>.15:
            if self.rng.random()<min(.92,p.warmth_memory[worn.kind]*.25+p.cold*.65+.3*p.thermal_load):
                action=WATCH if state[7]!=4 else TURN_LEFT
                p.last_mode="retain_experienced_cover"
        return action,MAX_STRIDE if action<4 else 1

    def _sleep_heading(self,p,cell):
        if self.cache.get(cell) is not None and float(self.cache[cell].sum())>.001:
            return None
        x,y=self.nav.xy(cell)
        for heading in (p.body.heading,(p.body.heading+1)%4):
            hx,hy=lying_extent(heading,p.child,bool(p.hands))
            if not self.materials.rest_clear(cell,heading,p.child,bool(p.hands)):
                continue
            if all(self.region.can_stand(x+dx,y+dy) for dx,dy in ((hx,0.),(-hx,0.),(0.,hy),(0.,-hy))):
                return heading
        return None

    def _begin(self,reuse_state=False):
        if self.time>=DAY_SECONDS:
            self.plan=None
            self.end=DAY_SECONDS
            return
        _,sun,_,_=sun_state(self.model.calendar_time(self.model.day+self.time/DAY_SECONDS),float(self.model.latitude[self.model.start]))
        animals=self.wildlife.frame(self.time,guild=6)
        sightings=self.wildlife.close_sightings(self.time,[self.nav.xy(p.body.position) for p in self.people]) if not reuse_state else None
        planned=[]
        occupied=Counter(p.body.position for p in self.people)
        reserved={p.body.position for p in self.people if p.sleep_ticks>0 or not p.body.alive}
        self._occupied_rest_cells=reserved
        claimed=set()
        for p in self.people:
            b=p.body
            if not b.alive:
                planned.append((None,0,b.position,b.position,p.state,False))
                continue
            state=self._sense(p,sun,animals,sightings[p.number]) if p.sleep_ticks<=0 and not reuse_state else p.state
            if state is None:
                state=self._sense(p,sun,animals,sightings[p.number] if sightings is not None else ())
            already_sleeping=p.sleep_ticks>0
            action,stride=self._choose(p,state)
            p.sleep_allowed=True
            p.sleep_heading=None
            if action in (BOND,OFFSPRING) and (p.child or not state[39]):
                action,stride=WATCH if state[7]!=4 else TURN_LEFT,1
            origin=b.position
            dest=origin
            count=0
            p.motion=()
            if action==6 and not already_sleeping and (p.sleep_ticks>0 or (b.fatigue>.469 and p.rest_ticks>=1 and self.ticks>=p.wake_until)):
                heading=self._sleep_heading(p,origin) if occupied[origin]==1 and origin not in claimed else None
                if heading is not None:
                    reserved.add(origin)
                    p.sleep_heading=heading
                    if p.sleep_ticks:
                        b.heading=heading
                else:
                    if p.sleep_ticks:
                        p.sleep_ticks=0
                        p.counters["involuntary_sleep"]-=1
                    p.sleep_allowed=False
                    p.counters["sleep_space_blocked"]+=1
                    options=[]
                    for direction in range(4):
                        nxt=offset(origin,direction)
                        if nxt not in occupied and nxt not in reserved and nxt not in claimed and self.nav.edge(origin,direction) and self._sleep_heading(p,nxt) is not None:
                            options.append((self.nav.sheltered(origin)!=self.nav.sheltered(nxt),direction!=b.heading,direction,nxt))
                    if options:
                        _,_,action,p.goal=min(options)
                        stride=1
                        p.route=()
                        p.last_mode="seek_sleep_space"
            if action<4:
                stride=min(stride,int(min(STEP,DAY_SECONDS-self.time)*p.speed/CELL))
                route=p.route[:stride] if p.route and p.route[0]==action else (action,)*stride
                legs=[]
                for direction in route:
                    nxt=offset(dest,direction)
                    if nxt in reserved:
                        p.counters["occupied_passage"]+=1
                        p.route=()
                        break
                    if not self.nav.edge(dest,direction):
                        p.remember_barrier((dest,nxt))
                        p.route=()
                        break
                    dest=nxt
                    claimed.add(dest)
                    legs.append(direction)
                    count+=1
                p.motion=tuple(legs)
                if p.route and p.route[0]==action:
                    p.route=p.route[count:] if count else ()
            mandatory=p.sleep_ticks>0
            planned.append((action,count,origin,dest,state,mandatory))
            p.last_action=POP_ACTIONS[action]
            p.last_material_result=""
            p.last_material_signature=()
            p.last_ignition_id=None
        self.plan=tuple(planned)
        self.end=min(DAY_SECONDS,self.time+STEP)

    def _take(self,cell,amount):
        result=np.zeros(5)
        if cell in self.cache:
            stored=self.cache[cell]
            for f in range(1,5):
                take=min(amount,float(stored[f]))
                stored[f]-=take
                result[f]+=take
                amount-=take
            if stored.sum()<1e-10:
                del self.cache[cell]
        budget=self.wildlife.food_budget[0]
        i=self.wildlife.home[0]
        for j in self.nav.plants.get(cell,()):
            f=self.wildlife.food_sites[j].food
            taken=min(amount,float(budget[j,f]),float(self.model.food[f,i]))
            if taken>0:
                budget[j,f]-=taken
                self.model.food[f,i]-=taken
                self.wildlife.food_reference[0][f]-=taken
                self.ledger["plant_kg_removed"]+=taken
                result[f]+=taken
                amount-=taken
        return result

    def _eat(self,p):
        amount=min(.12*p.food_scale,p.body.hunger*FOOD_KG*p.food_scale)
        if amount<.002:
            return 0.
        total=0.
        for f in range(1,5):
            n=min(amount,float(p.carried[f]))
            p.carried[f]-=n; amount-=n; total+=n
            if n>0.:
                p.counters["food_kg_eaten_from_carried"]+=n
        if amount>0:
            total+=float(self._take(p.body.position,amount).sum())
        if total>0:
            p.body.hunger=max(0.,p.body.hunger-total/(FOOD_KG*p.food_scale))
            self.ledger["food_kg_eaten"]+=total
            p.counters["food_kg_eaten"]+=total
            p.counters["food_eaten"]+=1
            self.event("ate",p.name,list(p.body.position))
        if total<=0.:
            item=self.materials.recognized_food(p,(*self.materials.hands(p),*self.materials.ground_items(p.body.position)))
            if item is not None:
                before=item.mass
                result=self.materials._taste_food(p,item)
                if result!="no_effect":
                    p.last_material_result=result
                    p.last_material_signature=(item.kind,)
                    total=before-item.mass
        return total

    def _drink(self,p):
        if not self.nav.drinkable(p.body.position) or p.body.thirst<.01:
            return 0.
        i=self.wildlife.home[5]
        amount=min(.42*p.food_scale,p.body.thirst*WATER_L*p.food_scale,self.wildlife.water_budget,float(self.model.surface_water[i]))
        if amount<=0:
            return 0.
        self.wildlife.water_budget-=amount
        self.model.surface_water[i]-=amount
        self.model.puddles[i]=max(0.,self.model.puddles[i]-amount)
        p.body.thirst=max(0.,p.body.thirst-amount/(WATER_L*p.food_scale))
        self.ledger["water_l_drunk"]+=amount
        p.counters["water_l_drunk"]+=amount
        p.counters["water_drunk"]+=1
        self.event("drank",p.name,list(p.body.position))
        return amount

    def _death(self,p,cause):
        p.body.health=0.
        p.body.signaling=False
        p.body.offer=0
        p.death=cause
        p.death_factors={"actor":p.name,"day":self.model.day,"second":self.time,"primary_cause":cause,
                         "cumulative_damage":dict(p.body.cumulative_damage),
                         "hunger":round(p.body.hunger,4),"thirst":round(p.body.thirst,4),
                         "fatigue":round(p.body.fatigue,4),"cold_load":round(p.thermal_load,4),
                         "heat_load":round(p.heat_load,4),"last_action":p.last_action,"last_mode":p.last_mode}
        if cause=="thirst":
            b=p.body
            p.death_diagnostic={"actor":p.name,"day":self.model.day,"second":self.time,"thirst":round(b.thirst,4),
               "known_water_sites":len(b.memory.water),"remembered_vessels":len(p.water_memory),
               "at_water":self.nav.drinkable(b.position),
               "local_water_l":round(sum(v.water_l for v in self.materials.ground_items(b.position)),6),
               "held_water_l":round(sum(v.water_l for v in self.materials.hands(p)),6),
               "habitat_water_budget_l":round(self.wildlife.water_budget,6),
               "source_l":round(float(self.model.surface_water[self.wildlife.home[5]]),6),
               "nearest_known_water_m":round(min((distance(b.position,c) for c in b.memory.water),default=-1.),2),
               "drink_attempts":p.counters["drink_attempts"],"source_empty_attempts":p.counters["water_source_empty"],
               "not_at_water_attempts":p.counters["drink_not_at_water"],"failed_paths":p.counters["water_paths_failed"],
               "last_action":p.last_action,"last_mode":p.last_mode}
        p.sleep_ticks=0
        self.materials.release(p)
        self.event("death",p.name,cause)

    def _record_social_contacts(self,contacts,peers,elapsed):
        pairs={tuple(sorted((i,j))) for i,j in enumerate(peers)
               if j is not None and contacts[i][0]!=4 and contacts[i][1]==0}
        self.social_pairs.update(pairs)
        self.ledger["social_encounters"]+=len(pairs-self.active_social_pairs)
        self.ledger["social_pair_seconds"]+=len(pairs)*elapsed
        self.active_social_pairs=pairs

    def _record_useful_warmth(self,p,worn,elapsed):
        cover_heat=10.*p.insulation
        if worn is not None:
            self.ledger["cover_worn_seconds"]+=elapsed
            self.ledger["cover_heat_c_seconds"]+=cover_heat*elapsed
            if p.felt-cover_heat<10.:
                self.ledger["cover_worn_cold_seconds"]+=elapsed
                if cover_heat<.15:
                    self.ledger["cover_insufficient_cold_seconds"]+=elapsed
        if worn is not None and cover_heat>=.15 and p.felt-cover_heat<10.:
            self.effective_clothing.add(worn.identity)
            self.clothing_users.add(p.number)
            self.ledger["clothing_warm_person_seconds"]+=elapsed
        if p.fire_heat>=2.:
            self.ledger["all_fire_warm_seconds"]+=elapsed
        if p.fire_heat<2. or not self.materials.human_ground_fires:
            return
        x,y=self.nav.xy(p.body.position)
        qualifying=[]
        for identity,fx,fy,strength in self.materials.human_ground_fires:
            d=hypot(x-fx,y-fy)
            if d<=12.:
                contribution=strength*min(36.,100./max(1.,d)**1.5)
                if contribution>=2.:
                    qualifying.append((identity,contribution))
        heat=min(p.fire_heat,sum(v for _,v in qualifying))
        if heat>=2.:
            self.ledger["ground_fire_exposure_seconds"]+=elapsed
        if heat>=2. and p.felt-heat<10.:
            self.effective_ground_fires.update(i for i,_ in qualifying)
            self.ground_fire_users.add(p.number)
            self.ledger["ground_fire_warm_person_seconds"]+=elapsed

    def _complete(self):
        elapsed=self.end-self.time
        if self.plan is None:
            return
        environment_started=time.perf_counter()
        self.weather.advance(self.end,elapsed)
        self.materials.advance(self.end,elapsed,self.people)
        self.performance["environment_seconds"]+=time.perf_counter()-environment_started
        before_contacts=[self._contact(p) for p in self.people]
        peer_ids=[p.peer_id for p in self.people]
        self._record_social_contacts(before_contacts,peer_ids,elapsed)
        prior_targets=[p.offer_target for p in self.people]
        prior_offers=[b.offer for b in self.bodies]
        actions=[v[0] for v in self.plan]
        for p in self.people:
            i=peer_ids[p.number]
            if actions[p.number] in (BOND,OFFSPRING) and (p.child or i is None or self.people[i].child):
                actions[p.number]=WATCH
        outcomes=[]
        research_results=[]
        warmth_gains=[]
        practice_relief=[]
        for p,(action,count,origin,dest,state,mandatory) in zip(self.people,self.plan):
            b=p.body
            action=actions[p.number]
            if action is None or not b.alive:
                outcomes.append(None)
                research_results.append(None)
                warmth_gains.append(0.)
                practice_relief.append((0.,)*5)
                continue
            before=(b.hunger,b.thirst,b.fatigue)
            old_health=b.health
            prior_damage=b.cumulative_damage.copy()
            old_worn=self.materials.worn(p)
            old_load=p.thermal_load
            old_hot=p.heat_load
            self._thermal(p,self.end)
            old_insulation=p.insulation
            old_felt=p.felt
            old_attachment=b.attachment_need
            old_deficit=b.deficit()
            b.signaling=False
            b.offer=0
            p.offer_target=None
            p.distress_signal=False
            p.age_days+=elapsed/DAY_SECONDS
            b.ticks+=1
            p.counters["action_"+POP_ACTIONS[action]]+=1
            b.hunger=clip(b.hunger+elapsed/DAY_SECONDS*(1+.35*p.cold+(.45*p.cold if p.shivering else 0.))+count*.00020)
            b.thirst=clip(b.thirst+elapsed/DAY_SECONDS*(1+.12*count+.9*p.hot))
            b.fatigue=clip(b.fatigue+elapsed/(18*3600.)+count*.00024)
            for name,strength,rate in (("intimacy_need",b.drives.sexual_drive,.001),("offspring_need",b.drives.desire_for_children,.0005),("attachment_need",b.drives.attachment,.0008)):
                setattr(b,name,min(strength,getattr(b,name)+rate*strength*elapsed/300.))
            amount=0.
            kind="local"
            novelty=0.
            if action<4:
                b.heading=p.motion[-1] if p.motion else action
                b.position=dest
                movement=min(elapsed,count*CELL/p.speed)
                p.counters["walking_seconds"]+=movement
                p.counters["navigation_idle_seconds"]+=elapsed-movement
                walked=origin
                for direction in p.motion:
                    walked=offset(walked,direction)
                    p.remember_cell(walked)
                    p.visits[walked]+=1
                novelty=.008/(1+p.visits[dest]) if count else 0.
                p.counters["distance_m"]+=count*CELL
                self.materials.transport_water(p,count*CELL)
                if not count:
                    p.counters["blocked_moves"]+=1
                p.rest_ticks=0
            elif action==4:
                kind="food"
                p.counters["eat_attempts"]+=1
                amount=self._eat(p)
            elif action==5:
                kind="water"
                p.counters["drink_attempts"]+=1
                amount=self._drink(p)
                if amount<=0. and b.thirst>.05:
                    p.counters["water_source_empty" if self.nav.drinkable(b.position) else "drink_not_at_water"]+=1
                    if self.nav.drinkable(b.position):
                        if len(p.water_failed)>=32:
                            p.water_failed.pop(next(iter(p.water_failed)))
                        p.water_failed[b.position]=self.ticks+120
                elif amount>0.:
                    p.water_failed.pop(b.position,None)
            elif action==6:
                kind="shelter" if self.nav.sheltered(b.position) else "rest"
                p.rest_ticks+=1
                if b.fatigue>.47 and p.rest_ticks>=2 and p.sleep_ticks==0 and self.ticks>=p.wake_until and p.sleep_allowed and b.thirst<.84 and b.hunger<.96:
                    p.sleep_ticks=30
                    if p.sleep_heading is not None:
                        b.heading=p.sleep_heading
                    p.counters["sleep_started"]+=1
                if p.sleep_ticks:
                    b.fatigue=clip(b.fatigue-elapsed/(8*3600.)-elapsed/(18*3600.))
                    p.sleep_ticks-=1
                    if b.fatigue>.20 and p.sleep_ticks==0:
                        p.sleep_ticks=30
                    if b.fatigue<=.20:
                        p.sleep_ticks=0
                    p.counters["sleep_seconds"]+=elapsed
                else:
                    b.fatigue=clip(b.fatigue-elapsed/(26*3600.)-elapsed/(18*3600.))
                    p.counters["rest_seconds"]+=elapsed
            elif action==TURN_LEFT:
                b.heading=(b.heading-1)%4
            elif action==TURN_RIGHT:
                b.heading=(b.heading+1)%4
            elif action in (ORIENT,WATCH):
                if action==WATCH and p.last_mode=="research_observe_animal" and p.animal_focus is not None:
                    direction=SharedHabitat.bearing(b.position,p.animal_focus)
                else:
                    direction=SharedHabitat.bearing(b.position,p.fire_target) if action==ORIENT and p.fire_target is not None else before_contacts[p.number][0]
                if direction==4:
                    direction=before_contacts[p.number][2]
                if direction!=4:
                    b.heading=direction
                    p.counters["fire_attention" if action==ORIENT and p.fire_target is not None else "peer_attention"]+=1
            elif action in (SIGNAL,BOND,OFFSPRING):
                p.last_peer_signal=self.ticks
                b.signaling=True
                p.distress_signal=p.child and action==SIGNAL and max(b.hunger,b.thirst,b.fatigue)>.45
                if p.distress_signal:
                    p.counters["need_signals"]+=1
                if action==SIGNAL and p.last_mode=="invite_discovery" and peer_ids[p.number] is not None and p.cognition.focus is not None:
                    p.cognition.offer=(peer_ids[p.number],self.ticks,p.cognition.focus)
                    p.cognition.next_offer=self.ticks+30
                    p.cognition.stats["joint_invitations"]+=1
                i=peer_ids[p.number]
                if not p.child and i is not None and not self.people[i].child:
                    b.offer=1 if action==BOND else 2 if action==OFFSPRING else 0
                    p.offer_target=i if b.offer else None
            elif action==GATHER:
                taken=self._take(b.position,max(0.,min(.18,p.carry_capacity-float(p.carried.sum()))))
                p.carried+=taken
                amount=float(taken.sum())
                if amount:
                    p.counters["gathered_kg"]+=amount
                    novelty=.012/(1+p.counters["gather_success"])
                    p.counters["gather_success"]+=1
                    self.event("gather",p.name,amount)
            elif action==DROP:
                amount=float(p.carried.sum())
                if amount:
                    self.cache.setdefault(b.position,np.zeros(5))[:] += p.carried
                    p.carried[:]=0.
                    p.counters["stored_kg"]+=amount
                    novelty=.009/(1+p.counters["drop_success"])
                    p.counters["drop_success"]+=1
                    self.event("drop",p.name,amount)
            elif action==SHARE:
                i=peer_ids[p.number]
                peer=self.people[i] if i is not None else None
                if peer and before_contacts[p.number][0]!=4 and before_contacts[p.number][1]==0 and peer.body.alive and distance(dest,self.plan[i][3])<=3.:
                    available=min(.10*p.food_scale,float(p.carried.sum()),max(0.,peer.carry_capacity-float(peer.carried.sum())))
                    if available>1e-8:
                        stock=p.carried*(available/float(p.carried.sum()))
                        p.carried-=stock
                        peer.carried+=stock
                        p.counters["food_shared_kg"]+=available
                        peer.counters["food_received_kg"]+=available
                        self._affinity(p,i,.025)
                        self._affinity(peer,p.number,.025)
                        if i in p.family:
                            p.counters["family_food_shared_kg"]+=available
                            peer.counters["family_food_received_kg"]+=available
                        novelty=.02 if not p.counters["sharing_successes"] else 0.
                        p.counters["sharing_successes"]+=1
                        amount=available
                        self.event("shared_food",p.name,{"recipient":peer.name,"kg":round(available,5)})
            elif action==CATCH:
                kind="hunt"
                c=p.cognition
                prey=p.prey_seen
                p.last_material_result=NO_EFFECT
                b.fatigue=clip(b.fatigue+.002)
                c.stats["capture_attempts"]+=1
                if prey is not None:
                    _,identity,guild,_,_=prey
                    p.last_material_signature=("small_mammal" if guild==2 else "bird",)
                    ability=(.5+.7*c.confidence(CATCH))*p.food_scale*(1.-.5*b.fatigue)
                    if self.wildlife.human_capture(identity,self.end,self.nav.xy(b.position),ability,p.bot.rng.random(),
                        lambda xy:self.nav.passable(self.nav.cell(*xy)) and self.nav.can_see(b.position,b.heading,p.light_band,self.nav.cell(*xy))):
                        p.last_material_result="animal_captured"
                        c.stats["captures"]+=1
                        c.hunt_target=None
                        self.event("animal_captured",p.name,{"identity":identity,"guild":guild})
                c.next_hunt=self.ticks+4
            elif action>=PICK_MATERIAL:
                kind="material"
                prior_drunk=p.counters["vessel_water_l_drunk"]
                novelty=self.materials.interact(p,POP_ACTIONS[action])
                if action==DIP_MATERIAL and p.last_material_result=="no_effect" and state[4] and self.wildlife.water_budget<=1e-8:
                    p.counters["water_source_empty"]+=1
                    if len(p.water_failed)>=32:
                        p.water_failed.pop(next(iter(p.water_failed)))
                    p.water_failed[b.position]=self.ticks+120
                collected=p.counters["vessel_water_l_drunk"]-prior_drunk
                if collected>0.:
                    self.ledger["water_l_drunk"]+=collected
                    self.ledger["vessel_water_l_drunk"]+=collected
                    p.counters["drink_attempts"]+=1
                    if self.materials.accessible_water(p,[]) is not None:
                        p.water_memory[b.position]=self.ticks
                        if len(p.water_memory)>24:
                            p.water_memory.pop(next(iter(p.water_memory)))

            if action>=4 and action!=6:
                p.counters["activity_seconds"]+=elapsed
            p.counters["mode_"+p.last_mode+"_seconds"]+=elapsed
            if p.last_mode=="imitate_observed_action" and (amount>0 or action>=PICK_MATERIAL and p.last_material_result not in ("","no_effect")):
                p.counters["imitation_successes"]+=1
                if action>=PICK_MATERIAL:
                    p.counters["material_imitation_successes"]+=1
            if action!=6:
                p.rest_ticks=0
            sheltered=self.nav.sheltered(b.position)
            nearest=self._thermal(p,self.end)
            worn=self.materials.worn(p)
            self._record_useful_warmth(p,worn,elapsed)
            thermal_feedback=0.
            if worn and action==WRAP_MATERIAL and worn is not old_worn:
                gain=max(0.,10.*(p.insulation-old_insulation))
                n=p.warmth_trials[worn.kind]
                if gain>0.:
                    p.warmth_memory[worn.kind]=(p.warmth_memory.get(worn.kind,0.)*n+gain)/(n+1)
                    p.warmth_trials[worn.kind]+=1
                    if n==0 and gain>.15:
                        self.event("experienced_cover_warmth",p.name,{"kind":worn.kind,"felt_gain_c":round(gain,3)})
                if gain>0.:
                    thermal_feedback=min(.12,max(0.,p.insulation-old_insulation)*(.15+.45*p.cold+.3*p.thermal_load))
            elif action==UNWRAP_MATERIAL and old_worn:
                thermal_feedback=-min(.12,old_insulation*(p.cold+.4*p.thermal_load)*.35)
            if p.fire_heat>2.:
                if not p.counters["fire_heat_seconds"]:
                    self.event("first_fire_warmth",p.name,round(p.fire_heat,2))
                p.counters["fire_heat_seconds"]+=elapsed
            if p.smoke>.10:
                if not p.counters["smoke_seconds"]:
                    self.event("first_smoke_exposure",p.name,round(p.smoke,2))
                p.counters["smoke_seconds"]+=elapsed
            if p.shivering:
                p.counters["shivering_seconds"]+=elapsed
            if p.sleep_ticks and p.cold>.16 and p.thermal_load>.20:
                p.sleep_ticks=0
                p.rest_ticks=0
                p.counters["cold_wakeups"]+=1
                p.wake_until=self.ticks+20
            if p.sleep_ticks and (p.fire_heat>12. or p.smoke>.4):
                p.sleep_ticks=0
                p.rest_ticks=0
                p.counters["fire_wakeups"]+=1
                p.wake_until=self.ticks+20
            p.heat_load=clip(p.heat_load+elapsed/3600.*(p.hot*(.65+.08*count)-.22*(1-p.hot))*.35)
            heat_balance=p.cold*(.95 if p.sleep_ticks else .45)-(.15 if count else 0.)-(.18 if sheltered else 0.)-(.12*p.cold if p.shivering else 0.)
            p.thermal_load=clip(p.thermal_load+elapsed/3600.*heat_balance*.35)
            if before_contacts[p.number][0]!=4 and before_contacts[p.number][1]==0:
                b.attachment_need=max(0.,b.attachment_need-elapsed/14400.*b.drives.attachment)
                self._affinity(p,peer_ids[p.number],elapsed/21600.*b.drives.attachment)
                if peer_ids[p.number] in p.family:
                    p.counters["family_contact_seconds"]+=elapsed
                if self.ticks-p.last_peer_contact>120 and p.last_peer_contact>=0:
                    p.counters["reunions"]+=1
                    self.event("reunion",p.name,list(b.position))
                p.last_peer_contact=self.ticks
                p.counters["social_contact_seconds"]+=elapsed
            elif not p.sleep_ticks:
                self._affinity(p,peer_ids[p.number],-elapsed/(14*DAY_SECONDS)*.08)
                b.attachment_need=min(b.drives.attachment,b.attachment_need+elapsed/43200.*b.drives.attachment*.22)
                if before_contacts[p.number][2]!=4:
                    p.counters["heard_peer_seconds"]+=elapsed
            if b.thirst>.82:
                p.counters["critical_thirst_seconds"]+=elapsed
            damage={"hunger":elapsed/DAY_SECONDS*.16*max(0.,(b.hunger-.83)/.17),
                    "thirst":elapsed/DAY_SECONDS*.68*max(0.,(b.thirst-.82)/.18),
                    "fatigue":elapsed/DAY_SECONDS*.08*max(0.,(b.fatigue-.94)/.06),
                    "cold":elapsed/DAY_SECONDS*(.12*p.cold*p.cold+.40*p.thermal_load*p.thermal_load),
                    "heat":elapsed/DAY_SECONDS*(.18*p.hot*p.hot+.35*p.heat_load*p.heat_load),
                    "fire":elapsed/3600.*max(0.,(p.fire_heat-17)/35.)*.45,
                    "smoke":elapsed/3600.*p.smoke*p.smoke*.10,
                    "contact_burn":elapsed/30.*.014*sum(bool(item.burning) for item in self.materials.hands(p))}
            action_damage={k:v for k,v in (b.cumulative_damage-prior_damage).items() if v>0.}
            action_fatal=b.health<=0.
            b.cumulative_damage.update(damage)
            recovery=elapsed/DAY_SECONDS*(.05 if p.sleep_ticks else .02)*(1-max(p.thermal_load,p.heat_load)) if max(b.hunger,b.thirst,b.fatigue)<.65 else 0.
            b.health=0. if action_fatal else clip(b.health-sum(damage.values())+recovery)
            relief=max(0.,before[0]-b.hunger,before[1]-b.thirst,before[2]-b.fatigue)
            p.mood=float(np.clip(p.mood*.998+relief*.7-max(0.,old_health-b.health)*3-(.004 if action in (4,5) and amount==0 else 0.),-1.,1.))
            if kind=="shelter":
                relief+=max(0.,old_load-p.thermal_load,old_hot-p.heat_load)
            if action in (4,5,6):
                p.skill_trials[kind,action]+=1
                p.skill_relief[kind,action]=p.skill_relief.get((kind,action),0.)+relief
            if self.nav.sheltered(b.position):
                p.counters["sheltered_seconds"]+=elapsed
            if b.health<=0:
                terminal=Counter(damage)
                terminal.update(action_damage)
                causes=action_damage if action_fatal and action_damage else terminal
                self._death(p,max(causes,key=causes.get))
                p.death_factors["last_step_damage"]=dict(terminal)
                p.death_factors["last_action_damage"]=action_damage
                p.death_factors["action_fatal"]=action_fatal
            elif p.age_days>=MAX_AGE_DAYS:
                self._death(p,"natural_age_limit")
            result=None
            if action>=PICK_MATERIAL:
                result=p.last_material_result or NO_EFFECT
            elif action in (4,5,GATHER,DROP,SHARE):
                result=p.last_material_result or ("resource_changed" if amount>0. else NO_EFFECT)
            elif action<4 and (p.research_study is not None and p.research_study.kind=="test" or not count):
                result="moved" if count else NO_EFFECT
            elif action==6:
                result="relief" if b.fatigue<before[2] or p.thermal_load<old_load or p.heat_load<old_hot else NO_EFFECT
            research_results.append(result)
            warmth_gains.append(max(0.,10.*(p.insulation-old_insulation)) if action==WRAP_MATERIAL and worn is not old_worn else 0.)
            relief_vector=[0.]*5
            if (p.last_material_result or "").startswith("tasted_") or action==4 and amount>0.:
                relief_vector[0]=max(0.,before[0]-b.hunger)
            if p.last_material_result=="drank_retained_water" or action==5 and amount>0.:
                relief_vector[1]=max(0.,before[1]-b.thirst)
            practice_relief.append(tuple(relief_vector))
            p.foresight.observe_needs((*before,old_load,old_hot),self._needs(p))
            if b.alive:
                source=self.materials.human_fire_sources.get(p.foresight.pending_source)
                source_heat=0.
                if source is not None:
                    x,y=self.nav.xy(b.position)
                    d=hypot(x-source[0],y-source[1])
                    if d<=12.:
                        source_heat=min(p.fire_heat,source[2]*min(36.,100./max(1.,d)**1.5))
                p.foresight.observe_delayed(b.position,p.fire_heat,self.ticks+1,source_heat)
                p.foresight.remember_warm_place(b.position,p.fire_heat,self.ticks)
            outcomes.append((thermal_feedback+old_deficit-b.deficit()+2*(b.health-old_health)+.25*(old_load-p.thermal_load)+.25*(old_hot-p.heat_load)+.16*(old_attachment-b.attachment_need),novelty,amount,mandatory))
        self.ticks+=1
        reward=self._resolve_offers(actions,prior_offers,before_contacts,peer_ids,prior_targets)
        self._resolve_joint_inquiries(actions,peer_ids,before_contacts)
        self.time=self.end
        _,sun,_,_=sun_state(self.model.calendar_time(self.model.day+self.time/DAY_SECONDS),float(self.model.latitude[self.model.start]))
        animals=self.wildlife.frame(self.time,guild=6)
        sightings=self.wildlife.close_sightings(self.time,[self.nav.xy(p.body.position) for p in self.people])
        for p,plan,outcome in zip(self.people,self.plan,outcomes):
            action,count,origin,dest,state,mandatory=plan
            action=actions[p.number]
            if outcome is None:
                continue
            b=p.body
            i=peer_ids[p.number]
            peer=self.people[i] if i is not None else None
            other_outcome=outcomes[i] if i is not None else None
            other_action=actions[i] if i is not None else None
            observed_material=bool(other_outcome and other_action is not None and other_action>=PICK_MATERIAL and peer.last_material_result not in ("","no_effect","picked","placed","unwrapped"))
            if b.alive and not p.sleep_ticks and before_contacts[p.number][0]!=4 and other_outcome and peer is not None and distance(b.position,peer.body.position)<=26. and self.nav.can_see(b.position,b.heading,p.light_band,peer.body.position) and (other_outcome[2]>0 and other_action in (4,5,GATHER) or observed_material):
                p.witnessed[POP_ACTIONS[other_action]]+=1
                witnessed_result=research_results[i]
                if witnessed_result not in (None,NO_EFFECT):
                    p.inquiry.hear_example(other_action,witnessed_result,peer.body.position,self.ticks,materials=peer.last_material_signature)
                    self._joint_observation(p,peer,other_action,witnessed_result,peer.last_material_signature)
                    if p.last_mode=="research_observe_peer":
                        p.inquiry.stats["targeted_peer_examples"]+=1
                if p.demonstration is None or self.ticks-p.demonstration[2]>150 or observed_material and p.demonstration[0]!=other_action:
                    p.demonstration=(other_action,peer.body.position,self.ticks)
                self._affinity(p,i,.004)
                if i in p.family:
                    p.counters["family_observed_successes"]+=1
                p.counters["observed_successes"]+=1
                if observed_material:
                    p.counters["observed_material_successes"]+=1
                self.event("witnessed",p.name,{"person":peer.name,"action":POP_ACTIONS[other_action]})
            observed_before=len(p.known_fires)
            context_before=p.inquiry_context or self._inquiry_context(p,state)
            after=self._sense(p,sun,animals,sightings[p.number]) if b.alive and not p.sleep_ticks else state
            cognition_bonus=0.
            if p.practical_choice is not None and p.practical_choice[1]=="repeat" and (not b.alive or p.sleep_ticks or mandatory):
                p.foresight.stats["practical_interrupted"]+=1
            if b.alive and not p.sleep_ticks and not mandatory:
                context_after=p.inquiry_context
                study=p.research_study
                if study is not None and study.action!=action:
                    study=None
                result=research_results[p.number]
                if action==WATCH and p.last_mode=="research_observe_animal":
                    if p.animal_seen:
                        result="animal_moving" if p.animal_seen[4] else "animal_still"
                        p.inquiry.stats["animal_observations"]+=1
                    else:
                        result=NO_EFFECT
                elif action==WATCH and p.last_mode=="research_observe_peer":
                    p.inquiry.stats["peer_observation_steps"]+=1
                    result="peer_present" if after[7]!=4 and after[8]==0 else NO_EFFECT
                elif action==WATCH and study is not None and study.kind=="test":
                    result="peer_present" if after[7]!=4 and after[8]==0 else NO_EFFECT
                p.inquiry.observe_effects(context_after,b.position,self.ticks)
                p.inquiry.remember_transition(action,context_before,context_after)
                if p.practical_choice is not None and p.practical_choice[1]=="repeat":
                    key=p.practical_choice[0]
                    item=p.foresight.practice(key)
                    useful=warmth_gains[p.number]>.15 or max(practice_relief[p.number])>.03
                    success=item is not None and action==item.action and result==item.result and (not item.materials or item.materials==p.last_material_signature)
                    p.foresight.outcome(key,success,self.ticks,useful=useful,actual_result=result)
                    if success and result not in (None,NO_EFFECT):
                        p.inquiry._finding(action,p.last_material_signature,result)["practical_reproductions"]+=1
                        if useful:
                            p.inquiry._finding(action,p.last_material_signature,result)["useful_reproductions"]+=1
                if PICK_MATERIAL<=action<CATCH:
                    p.foresight.observe_transition(action,context_before,context_after)
                    key=None
                    direct_gain=practice_relief[p.number]
                    if (warmth_gains[p.number]>.15 or max(direct_gain)>.03 or
                        (result and result.startswith("ignited"))):
                        required=(1,3) if action==WRAP_MATERIAL else (0,1,2,3)
                        key=p.foresight.remember(action,context_before,result,b.position,self.ticks,warmth_gains[p.number],direct_gain,required=required,materials=p.last_material_signature)

                    if key is not None and result and result.startswith("ignited"):
                        p.foresight.watch_effect(key,b.position,p.fire_heat,self.ticks,source=p.last_ignition_id)
                meaningful=(action in (STRIKE_MATERIAL,SCRAPE_MATERIAL,HEAT_MATERIAL,TASTE_MATERIAL,WRAP_MATERIAL,
                                          SHAPE_MATERIAL,DIP_MATERIAL,POUR_MATERIAL,CATCH) or study is not None and study.kind=="test")
                useful=max(max(practice_relief[p.number]),min(1.,warmth_gains[p.number]/10.))
                question=p.inquiry.questions.get(action)
                expected=question.expected if study is not None and study.kind=="test" and question is not None else None
                if result is not None and (meaningful or action in (4,5,GATHER,DROP,SHARE)):
                    cognition_bonus=p.cognition.record(action,p.last_material_signature,result,context_before,b.position,self.ticks,
                        usefulness=useful,meaningful=meaningful,expected=expected,focus_allowed=meaningful and PICK_MATERIAL<=action<CATCH)
                    p.mood=float(np.clip(p.mood+cognition_bonus,-1.,1.))
                p.inquiry.record(action,context_before,result,b.position,self.ticks,study=study,
                                 verify_novel=action in (STRIKE_MATERIAL,SCRAPE_MATERIAL,HEAT_MATERIAL,TASTE_MATERIAL,WRAP_MATERIAL,SHAPE_MATERIAL,DIP_MATERIAL,POUR_MATERIAL,WATCH,CATCH),materials=p.last_material_signature,
                                 test_limit=p.cognition.test_limit(),retry_delay=round(300-140*p.cognition.persistence),allow_question=action!=CATCH)
                if study is not None and study.kind in ("prepare","seek"):
                    p.inquiry.mark_preparation(study,self.ticks)
                if PICK_MATERIAL<=action<CATCH or action in (GATHER,DROP):
                    p.inquiry.remember_effect(action,context_before,context_after,result,b.position,self.ticks,(0,5,9,10,12,20,21))

            fire_novelty=.018*min(1,len(p.known_fires)-observed_before)
            if not mandatory:
                p.bot.learn(state,action,outcome[0],after,not b.alive or bool(p.sleep_ticks),
                            reproduction_reward=reward[p.number],sensory_bonus=outcome[1]+fire_novelty+cognition_bonus)
            else:
                p.bot.traces.clear()
        living=[p for p in self.people if p.body.alive]
        self.ledger["living_person_seconds"]+=elapsed*len(living)
        self.ledger["near_person_seconds"]+=elapsed*sum(any(q is not p and distance(p.body.position,q.body.position)<5. for q in living) for p in living)
        if self.people[0].body.alive and self.people[1].body.alive:
            d=distance(self.bodies[0].position,self.bodies[1].position)
            self.ledger["both_alive_seconds"]+=elapsed
            if d<5.:
                self.ledger["near_peer_seconds"]+=elapsed

    def advance(self,seconds):
        target=float(np.clip(seconds,0.,DAY_SECONDS))
        while self.end<=target and self.time<DAY_SECONDS and not self.all_dead:
            self.wildlife.human_positions=tuple(self.nav.xy(p.body.position) for p in self.people if p.body.alive)
            phase=time.perf_counter()
            self.wildlife.advance(self.end,return_frame=False)
            self.performance["wildlife_seconds"]+=time.perf_counter()-phase
            phase=time.perf_counter()
            prior_environment=self.performance["environment_seconds"]
            self._complete()
            self.performance["human_seconds"]+=max(0.,time.perf_counter()-phase-(self.performance["environment_seconds"]-prior_environment))
            self.performance["ticks"]+=1
            if self.time>=DAY_SECONDS:
                self.plan=None
                break
            phase=time.perf_counter()
            self._begin(reuse_state=True)
            self.performance["planning_seconds"]+=time.perf_counter()-phase
        if self.all_dead:
            target=self.time
        self.frame_time=target
        self.wildlife.human_positions=tuple((f.x,f.y) for f in self.frame(target) if f.alive)
        phase=time.perf_counter()
        self.wildlife.advance(target,return_frame=False)
        self.performance["wildlife_seconds"]+=time.perf_counter()-phase
        return self.frame(target)

    def new_day(self):
        spoiled=0.
        for cell,stock in list(self.cache.items()):
            loss=stock*np.r_[0.,FOOD_DECAY[1:5]]
            stock-=loss
            spoiled+=float(loss.sum())
            if stock.sum()<1e-9:
                del self.cache[cell]
        for p in self.people:
            loss=p.carried*np.r_[0.,FOOD_DECAY[1:5]]
            p.carried-=loss
            spoiled+=float(loss.sum())
        self.ledger["food_kg_spoiled"]+=spoiled
        self.model.food[8,self.wildlife.home[0]]+=spoiled
        self.wildlife.food_reference[0][8]+=spoiled
        self.time=0.
        self.frame_time=0.
        self.end=0.
        self.plan=None
        self.weather.new_day()
        self.materials.new_day(self.people)
        for p in self.people:
            if p.child:
                age=p.age_days/365.2422
                curiosity=min(1.,p.base_curiosity+.28*max(0.,1-age/18.))
                p.bot.drives=replace(p.bot.drives,curiosity=curiosity)
                p.body.drives=p.bot.drives
        self._begin()
        self.history.append(self.progress())

    def frame(self,seconds=None):
        seconds=self.frame_time if seconds is None else seconds
        result=[]
        for idx,p in enumerate(self.people):
            b=p.body
            x,y=self.nav.xy(b.position)
            heading=b.heading
            moving=False
            if self.plan is not None and b.alive:
                action,count,origin,dest,state,mandatory=self.plan[idx]
                if action is not None and action<4 and count:
                    traveled=float(np.clip((seconds-self.time)*p.speed/CELL,0.,count))
                    whole=min(count,int(traveled))
                    point=origin
                    for direction in p.motion[:whole]:
                        point=offset(point,direction)
                    x,y=self.nav.xy(point)
                    if whole<count:
                        heading=p.motion[whole]
                        dx,dy=DIRECTIONS[heading]
                        frac=traveled-whole
                        x+=dx*CELL*frac
                        y-=dy*CELL*frac
                    else:
                        heading=p.motion[-1]
                    moving=whole<count
            result.append(HumanFrame(p.name,x,y,-90.*heading,p.last_action,moving,b.alive,b.health,b.hunger,b.thirst,b.fatigue,
                                     p.sleep_ticks>0,p.mood,p.fear,p.thermal_load,self.nav.sheltered(b.position),float(p.carried.sum()),
                                     p.bot.decisions,p.last_mode,len(p.known_cells),p.age_days,p.heat_load,p.ambient,p.felt,p.fire_heat,p.smoke,len(p.known_fires),
                                     tuple((v.kind,v.burning) for v in self.materials.hands(p)),
                                     self.materials.worn(p).kind if self.materials.worn(p) else "",
                                     self.materials.worn(p).area if self.materials.worn(p) else 0.,
                                     p.insulation,p.shivering,len(p.material_seen),p.fire_cue,p.peer_affinity,p.child,self.people[p.peer_id].name if p.peer_id is not None else "",tuple(v.capacity_l>0. for v in self.materials.hands(p)),tuple(v.food_state for v in self.materials.hands(p))))
        return tuple(result)

    def summary(self):
        return {"day":self.model.day,"local_second":self.frame_time,"date":self.model.calendar_time(self.model.day+self.frame_time/DAY_SECONDS).isoformat(),
                "alive_count":sum(p.body.alive for p in self.people),"people":[{"name":p.name,"child":p.child,"alive":p.body.alive,"health":p.body.health,"hunger":p.body.hunger,
                           "thirst":p.body.thirst,"fatigue":p.body.fatigue,"x_m":self.nav.xy(p.body.position)[0],
                           "y_m":self.nav.xy(p.body.position)[1],"decisions":p.bot.decisions,
                           "food_kg_eaten":p.counters["food_kg_eaten"],"water_l_drunk":p.counters["water_l_drunk"],
                           "distance_m":p.counters["distance_m"]} for p in self.people],
                "cached_food_kg":sum(float(v.sum()) for v in self.cache.values())}

    def progress(self):
        alive=[p for p in self.people if p.body.alive]
        stats=self.materials.stats
        inquiry=Counter()
        for p in self.people:
            inquiry.update(p.inquiry.stats)
        research={key:int(inquiry[key]) for key in ("questions_opened","intentional_tests","successful_tests",
                    "changed_condition_tests","single_condition_tests","repeated_contrasts","reproduced_results",
                    "questions_with_evidence","preparation_steps","effects_lost","animal_observations",
                    "peer_examples","targeted_peer_examples","peer_observation_steps")}
        research["open_questions"]=sum(len(p.inquiry.questions) for p in alive)
        forecast=Counter()
        for p in self.people:
            forecast.update(p.foresight.stats)
        foresight={k:int(forecast[k]) for k in ("practices_learned","delayed_warmth_associations","practical_seek","practical_prepare","practical_repeat","practical_reproductions","warm_place_returns","obsolete_places","plans_deferred","choices_with_forecast","useful_reproductions")}
        foresight["remembered_practices"]=sum(len(p.foresight.practices)+len(p.foresight.consolidated) for p in alive)
        for k in ("consolidated_practices","durable_recalls","multi_step_plans","practical_failed","practical_missing_memory","practical_interrupted"):
            foresight[k]=int(forecast[k])
        cognition=Counter()
        for p in self.people:
            cognition.update(p.cognition.stats)
        cognition_report={"mean_living_confidence":round(sum(p.cognition.confidence() for p in alive)/max(1,len(alive)),4),
                          "mean_living_progress":round(sum(p.cognition.progress for p in alive)/max(1,len(alive)),4),
                          "mean_living_frustration":round(sum(p.cognition.frustration for p in alive)/max(1,len(alive)),4),
                          **{k:int(cognition[k]) for k in ("discovery_successes","confirmed_successes","useful_successes","failed_attempts",
                          "environment_comparisons","trend_guided_choices","joint_invitations","joint_invitations_accepted","joint_participations",
                          "demonstrations_witnessed","demonstrations_received","joint_reproductions","pursuit_steps","capture_attempts","captures")}}
        return {"day":self.model.day,"local_second":round(self.frame_time,3),
                "date":self.model.calendar_time(self.model.day+self.frame_time/DAY_SECONDS).isoformat(),
                "development":{"initial_population":len(self.people),"alive":len(alive),
                               "dead":len(self.people)-len(alive),
                               "adults_alive":sum(not p.child for p in alive),
                               "children_alive":sum(p.child for p in alive),
                               "deaths_by_cause":dict(Counter(p.death or "unknown" for p in self.people if not p.body.alive)),
                               "decisions":sum(p.bot.decisions for p in self.people),"research":research,"foresight":foresight,"cognition":cognition_report},
                "water":self.materials.water_report(self.people)|{
                    "direct_drunk_l":round(self.ledger["water_l_drunk"]-self.ledger["vessel_water_l_drunk"],6),
                    "critical_person_hours":round(sum(p.counters["critical_thirst_seconds"] for p in self.people)/3600.,3),
                    "source_empty_attempts":sum(p.counters["water_source_empty"] for p in self.people),
                    "failed_paths":sum(p.counters["water_paths_failed"] for p in self.people)},
                "food_processing":{k:round(float(stats[k]),6) for k in (
                    "carcasses_from_fire","harvested_fruit_kg","food_cooked_meat","food_cooked_carcass","food_cooked_fruit","food_cooked_berries",
                    "food_burned_items","food_burned_kg","cooked_then_burned","fruit_softened","food_soaked_l",
                    "meat_raw_kg_eaten","meat_cooked_kg_eaten","fruit_raw_kg_eaten","fruit_cooked_kg_eaten","fruit_softened_kg_eaten")},
                "fire":{"successful_ignitions":int(stats["human_ignitions"]),
                        "spark_ignitions":int(stats["spark_ignitions"]),
                        "fire_transfer_ignitions":int(stats["contact_ignitions"]),
                        "sparks":int(stats["sparks"]),
                        "spark_no_suitable_fuel":int(stats["spark_no_suitable_fuel"]),
                        "spark_with_suitable_fuel":int(stats["spark_with_suitable_fuel"]),
                        "human_ground_fire_hours":round(stats["human_ground_fire_seconds"]/3600.,4),
                        "human_held_fire_hours":round(stats["human_held_fire_seconds"]/3600.,4)},
                "tools":{"sharp_flakes_produced":int(stats["flakes_created"]),
                         "distinct_manufactured_tools_used":len(self.materials.used_manufactured_tools),
                         "successful_tool_uses":int(stats["successful_tool_uses"])},
                "warmth":{"clothing":{"effective_items":len(self.effective_clothing),
                                      "people_warmed":len(self.clothing_users),
                                      "person_hours":round(self.ledger["clothing_warm_person_seconds"]/3600.,3),
                                      "wrapped_actions":sum(p.counters["material_wrapped"] for p in self.people),
                                      "worn_person_hours":round(self.ledger["cover_worn_seconds"]/3600.,3),
                                      "worn_cold_person_hours":round(self.ledger["cover_worn_cold_seconds"]/3600.,3),
                                      "insufficient_cold_person_hours":round(self.ledger["cover_insufficient_cold_seconds"]/3600.,3),
                                      "mean_worn_heat_gain_c":round(self.ledger["cover_heat_c_seconds"]/max(1.,self.ledger["cover_worn_seconds"]),3)},
                          "ground_fire":{"effective_sources":len(self.effective_ground_fires),
                                         "people_warmed":len(self.ground_fire_users),
                                         "person_hours":round(self.ledger["ground_fire_warm_person_seconds"]/3600.,3),
                                         "exposure_person_hours":round(self.ledger["ground_fire_exposure_seconds"]/3600.,3),
                                         "all_fire_exposure_person_hours":round(self.ledger["all_fire_warm_seconds"]/3600.,3)}},
                "community":{"distinct_contact_pairs":len(self.social_pairs),
                             "contact_encounters":int(self.ledger["social_encounters"]),
                             "contact_pair_hours":round(self.ledger["social_pair_seconds"]/3600.,3),
                             "food_shares":sum(p.counters["sharing_successes"] for p in self.people),
                             "shared_food_kg":round(sum(p.counters["food_shared_kg"] for p in self.people),3),
                             "observed_successes":sum(p.counters["observed_successes"] for p in self.people),
                             "successful_imitations":sum(p.counters["imitation_successes"] for p in self.people)}}

    def progress_report(self):
        final=self.progress()
        history=list(self.history)
        if history and (history[-1]["day"],history[-1]["local_second"])==(final["day"],final["local_second"]):
            history[-1]=final
        else:
            history.append(final)
        return {"version":VERSION,"seed":self.model.seed,
                "world_fingerprint":self.model.world["meta"]["fingerprint"],
                "start_date":self.model.calendar_time(0).isoformat(),
                **final,"death_diagnostics":[p.death_factors for p in self.people if p.death_factors],"thirst_death_diagnostics":[p.death_diagnostic for p in self.people if p.death_diagnostic],"history":history,"performance":{key:round(value,3) for key,value in self.performance.items()}}

    def report(self):
        result=self.summary() | {"version":VERSION,"seed":self.model.seed,"world_fingerprint":self.model.world["meta"]["fingerprint"],
                                "step_seconds":STEP,"grid_m":CELL,"habitat_radius_m":self.region.radius,"founder_count":len(self.people),"ledger":dict(self.ledger),"history":self.history,
                                "mutual_bond_offers":self.bond_agreements,"mutual_offspring_offers":self.offspring_agreements,
                                "events":list(self.events),"key_events":list(self.key_events),"first_events":list(self.milestones.values()),"start_date":self.model.calendar_time(0).isoformat(),"weather":self.weather.report(),"materials":self.materials.report()}
        result["water"]=self.progress()["water"]
        result["food_processing"]=self.progress()["food_processing"]
        result["death_diagnostics"]=[p.death_factors for p in self.people if p.death_factors]
        result["thirst_death_diagnostics"]=[p.death_diagnostic for p in self.people if p.death_diagnostic]
        result["food_caches"]=[{"x_m":self.nav.xy(cell)[0],"y_m":self.nav.xy(cell)[1],
                                "kg_by_food":{str(f):float(stock[f]) for f in range(1,5)}} for cell,stock in sorted(self.cache.items())]
        result["food_balance_error_kg"]=float(self.ledger["plant_kg_removed"]-self.ledger["food_kg_eaten"]-
                                              self.ledger["food_kg_spoiled"]-result["cached_food_kg"]-
                                              sum(float(p.carried.sum()) for p in self.people))
        result["individuals"]=[{"name":p.name,"seed":p.bot.seed,"drives":vars(p.bot.drives),"age_days":p.age_days,
                                "child":p.child,"sex":p.sex,"family":[self.people[i].name for i in p.family],"base_curiosity":p.base_curiosity,
                                "affinities":{self.people[i].name:v for i,v in p.affinities.items()},
                                "peer_memories":{self.people[i].name:{"cell":list(c),"tick":tick} for i,(c,tick) in p.peer_memories.items()},
                                "death":p.death,"learned_features":len(p.bot.weights),"known_cells":len(p.known_cells),
                                "remembered_food_cells":len(p.body.memory.food),"remembered_water_cells":len(p.body.memory.water),
                                "mood_signal":p.mood,"fear_signal":p.fear,"cold_stress":p.thermal_load,"heat_stress":p.heat_load,"ambient_c":p.ambient,"felt_c":p.felt,"known_fire_cells":len(p.known_fires),"known_materials":len(p.material_seen),"insulation":p.insulation,
                                "held_materials":[self.materials.items[i].kind for i in p.hands if i in self.materials.items],
                                "wrapped_material":self.materials.worn(p).kind if self.materials.worn(p) else None,
                                "material_trials":[{"action":k[0],"observed_materials":list(k[1]),"result":k[2],"count":n} for k,n in sorted(p.material_trials.items())],
                                "peer_affinity":p.peer_affinity,"warmth_memory_c":dict(p.warmth_memory),"warmth_trials":dict(p.warmth_trials),
                                "cognition":p.cognition.snapshot(details=True),"counters":dict(p.counters),
                                "observed_peer_successes":dict(p.witnessed),"damage":dict(p.body.cumulative_damage),
                                "carried_food_kg":float(p.carried.sum()),"skills":[{"cue":k[0],"action":POP_ACTIONS[k[1]],"trials":n,
                                                                              "relief":p.skill_relief[k]} for k,n in sorted(p.skill_trials.items())]}
                               for p in self.people]
        return result

    def research_report(self):
        combined={}
        for p in self.people:
            for (action,materials,result),entry in p.inquiry.findings.items():
                key=(action,materials,result)
                row=combined.setdefault(key,{"action":POP_ACTIONS[action],"materials":list(materials),"result":result,
                    "first_tick":None,"first_observer":None,"observations":0,"tests":0,"successful_tests":0,
                    "reproductions":0,"witnessed":0,"practical_reproductions":0,"useful_reproductions":0,"observing_people":[],"reproducing_people":[],"witnessing_people":[]})
                if entry["observations"]:
                    row["observing_people"].append(p.name)
                    if row["first_tick"] is None or entry["first_tick"]<row["first_tick"]:
                        row["first_tick"]=entry["first_tick"]
                        row["first_observer"]=p.name
                if entry["reproductions"]:
                    row["reproducing_people"].append(p.name)
                if entry["witnessed"]:
                    row["witnessing_people"].append(p.name)
                for k in ("observations","tests","successful_tests","reproductions","witnessed","practical_reproductions","useful_reproductions"):
                    row[k]+=entry[k]
        repeat_results=Counter()
        for p in self.people:
            repeat_results.update(p.foresight.repeat_results)
        rows=sorted(combined.values(),key=lambda row:(-row["reproductions"],-row["tests"],row["action"],row["result"],row["materials"]))
        return {"version":VERSION,"seed":self.model.seed,
                "distinct_observed_signatures":sum(row["observations"]>0 and row["result"]!=NO_EFFECT for row in rows),
                "distinct_reproduced_signatures":sum(row["reproductions"]>0 for row in rows),
                "cognition":self.progress()["development"]["cognition"],"individual_cognition":{p.name:p.cognition.snapshot() for p in self.people},
                "planned_repetition_results":[{"action":POP_ACTIONS[a],"expected":expected,"actual":actual,"matched":matched,"count":n}
                    for (a,expected,actual,matched),n in repeat_results.most_common()],
                "findings":rows}

    def save(self,directory,elapsed_seconds=None,*,detailed=False,language="en"):
        directory=Path(directory)
        directory.mkdir(parents=True,exist_ok=True)
        path=directory/"population_report.json"
        report=self.report() if detailed else self.progress_report()
        if elapsed_seconds is not None:
            report["elapsed_wall_seconds"]=round(elapsed_seconds,3)
        temporary=path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        temporary.replace(path)
        findings=directory/"research_report.json"
        temporary=findings.with_suffix(".json.tmp")
        research=self.research_report()
        temporary.write_text(json.dumps(research,indent=2,allow_nan=False),encoding="utf-8")
        temporary.replace(findings)
        save_readable_reports(directory,report,research,language)
        if not detailed:
            return path
        for p in self.people:
            snapshot=p.bot.snapshot() | {"spatial_memory":p.body.memory.snapshot(),"known_cells":[list(c) for c in sorted(p.known_cells)],
                                         "known_shelter":[list(c) for c in sorted(p.known_shelter)],"warmth_memory_c":dict(p.warmth_memory),"peer_affinity":p.peer_affinity,"family":[self.people[i].name for i in p.family],
                                         "peer_memories":{self.people[i].name:{"cell":list(c),"tick":tick} for i,(c,tick) in p.peer_memories.items()},
                                         "affinities":{self.people[i].name:v for i,v in p.affinities.items()},"observed_materials":[[i,list(c)] for i,c in sorted(p.material_seen.items())],"known_fire_cells":[list(c) for c in sorted(p.known_fires)],"observed_peer_successes":dict(p.witnessed),"cognition":p.cognition.snapshot(details=True)}
            (directory/(p.name.lower()+"-world-model.json")).write_text(json.dumps(snapshot,allow_nan=False),encoding="utf-8")
        return path


def population_directory(output):
    return Path(output)/"population"/new_run_directory(output).name


def compact_progress_line(progress):
    d,f,t,w,c=(progress[k] for k in ("development","fire","tools","warmth","community"))
    return (f"Day {progress['day']+progress['local_second']/DAY_SECONDS:.2f} | "
            f"{d['alive']}/{d['initial_population']} alive | fire {f['successful_ignitions']} | "
            f"tools used {t['distinct_manufactured_tools_used']} | water {progress['water']['drunk_l']:.1f} L from vessels | "
            f"warmth {w['clothing']['effective_items']} covers, {w['ground_fire']['effective_sources']} fires | "
            f"community {c['contact_encounters']} encounters, {c['food_shares']} shares, "
            f"{c['successful_imitations']} successful imitations | "
            f"research {d.get('research',{}).get('intentional_tests',0)} tests, "
            f"{d.get('research',{}).get('reproduced_results',0)} repeated findings | "
            f"{d.get('cognition',{}).get('joint_reproductions',0)} joint, {d.get('cognition',{}).get('captures',0)} captures")


def run_headless(world,output,days,seed=None,language="en"):
    with SystemAwake() as awake:
        awake.set_active(True)
        return _run_headless(world,output,days,seed,language)


def _run_headless(world,output,days,seed=None,language="en"):
    start=time.perf_counter()
    model=Ecosystem(world,seed,calendar_offset_days=SUMMER_START,habitat_radius=COMMUNITY_RADIUS)
    population=Population(model,community=True)
    directory=population_directory(output)
    import os
    population.performance["simulation_pid"]=os.getpid()
    population.performance["startup_seconds"]=time.perf_counter()-start
    print(display(f"Genesis Population {VERSION} | seed {model.seed} | {len(population.people)} independent learners in shared habitat",language),flush=True)
    try:
        for _ in range(days):
            population.advance(DAY_SECONDS)
            if population.all_dead:
                print(display(compact_progress_line(population.progress()),language),flush=True)
                break
            phase=time.perf_counter()
            model.step()
            population.new_day()
            population.performance["daily_ecosystem_seconds"]+=time.perf_counter()-phase
            print(display(compact_progress_line(population.progress()),language),flush=True)
            if population.all_dead:
                break
    except KeyboardInterrupt:
        pass
    finally:
        path=population.save(directory,time.perf_counter()-start,language=language)
        print(display("Final observation",language)+":",path,flush=True)
    return path
