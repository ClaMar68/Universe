from collections import Counter, deque
from dataclasses import dataclass
from math import ceil, cos, exp, hypot, pi
import numpy as np

from .solar import DAY_SECONDS
from .weather import atmosphere

SUMMER_START = 181
FIRE_CELL = 8.


@dataclass(frozen=True)
class WeatherFrame:
    ambient: float
    rain: float
    cloud: float
    wind: tuple
    storm: bool
    flash: tuple | None
    fires: tuple
    charred: tuple
    strikes: int
    ignitions: int
    burned_kg: float


class LocalWeather:
    def __init__(self, model, tree_fuel=False):
        self.model=model
        self.wildlife=model.wildlife
        self.region=self.wildlife.region
        self.radius=self.region.radius
        self.axis=np.arange(-self.radius+FIRE_CELL/2,self.radius,FIRE_CELL)
        x,y=np.meshgrid(self.axis,self.axis)
        self.shape=x.shape
        self.land=(self.region.river_distance(x,y)>self.region.site.river_width_m/2+FIRE_CELL*.71)&~self.region.cave_footprint(x,y)&(self.region.sample(x,y)[1]>1)
        for dx,dy in ((-4,-4),(-4,4),(4,-4),(4,4)):
            self.land&=~self.region.cave_footprint(x+dx,y+dy)
        self.rng=np.random.default_rng(model.seed^0xBAFE129)
        wood=np.zeros(self.shape)
        self.wood_fuel=np.zeros(self.shape)
        self.strike_weights=np.ones(self.shape)
        for obj in self.region.obstacles:
            if obj.kind=="tree":
                a,b=self.index(obj.x,obj.y)
                if self.inside(a,b):
                    if tree_fuel:
                        self.wood_fuel[b,a]+=min(180.,max(6.,pi*obj.radius**2*obj.height*420.*.19))
                        self.strike_weights[b,a]+=obj.height*.65
                    else:
                        wood[b,a]+=18.
        self.fuel=(self.rng.uniform(6.,15.,self.shape)+wood)*self.land
        self.initial_fuel=self.fuel.copy()
        local_budget=self.wildlife.food_budget[0]
        self.fuel*=min(1.,float(local_budget[:,8].sum())/max(1.,self.fuel.sum()))
        self.initial_fuel=self.fuel.copy()
        self.tree_fuel_enabled=tree_fuel
        self.wood_fuel*=self.land
        self.initial_wood_fuel=self.wood_fuel.copy()
        self.wood_moisture=np.full(self.shape,.24)
        self.burn_age=np.zeros(self.shape)
        self.moisture=self.rng.uniform(.11,.29,self.shape)
        self.burning=np.zeros(self.shape,bool)
        self.charred=np.zeros(self.shape,bool)
        self.burned_sites=set()
        self.events=deque(maxlen=400)
        self.stats=Counter()
        self.fire_frame=()
        self.material_fires=()
        self.char_frame=()
        self.last_strike=None
        self.day=-1
        self.new_day()

    def index(self,x,y):
        return int((x+self.radius)//FIRE_CELL),int((y+self.radius)//FIRE_CELL)

    def inside(self,a,b):
        return 0<=b<self.shape[0] and 0<=a<self.shape[1]

    def xy(self,a,b):
        return float(self.axis[a]),float(self.axis[b])

    def new_day(self):
        self.day=self.model.day
        self.strike_index=0
        self.schedule=[]
        self.storm_start=self.storm_end=-1.
        self.rain_pattern=1.
        self.drizzle_start=self.drizzle_end=-1.
        self.drizzle_rate=0.
        t=float(self.model.temperature[self.model.start])
        soil=float(self.model.soil[self.model.start]/max(1.,self.model.soil_capacity[self.model.start]))
        annual=float(self.model.rain[self.model.start])
        rng=np.random.default_rng(self.model.seed^0x8271A^(self.day*0x9E3779B1))
        chance=float(np.clip((t-13)/26,0,.68)*np.clip(annual/900,.25,1.1)*np.clip(soil+.35,.25,1.))
        if rng.random()<chance:
            self.stats["storm_days"]+=1
            self.storm_start=float(rng.uniform(4.5,10.)*3600)
            self.storm_end=self.storm_start+float(rng.uniform(.8,2.4)*3600)
            self.storm_peak=float(rng.uniform(.15,2.2) if rng.random()<.30 else rng.uniform(3.,16.))
            cx,cy=rng.uniform(-self.radius,self.radius,2)
            self.rain_pattern=.12+.88*np.exp(-((np.meshgrid(self.axis,self.axis)[0]-cx)**2+(np.meshgrid(self.axis,self.axis)[1]-cy)**2)/(2*(self.radius*.7)**2))
            valid=np.argwhere(np.ones(self.shape,bool))
            if len(valid):
                location_rng=np.random.default_rng(self.model.seed^0x232BC9^(self.day*0x85EBCA6B))
                probability=self.strike_weights.ravel()/self.strike_weights.sum()
                for timestamp in sorted(rng.uniform(self.storm_start-480,self.storm_end,int(rng.integers(10,25)))):
                    index=rng.integers(len(valid))
                    if self.tree_fuel_enabled:
                        index=location_rng.choice(len(valid),p=probability)
                    b,a=map(int,valid[index])
                    self.schedule.append((float(timestamp),a,b))
        regional_rain=float(self.model.recent_rain[self.model.start])
        if regional_rain>.8 and rng.random()<.42:
            self.drizzle_start=float(rng.uniform(0.,19.)*3600)
            duration=float(rng.uniform(1.,4.))
            self.drizzle_end=self.drizzle_start+duration*3600
            self.drizzle_rate=min(4.,regional_rain/duration)
        self.stats["days_planned"]+=1

    def atmosphere(self, second):
        i=self.model.start
        wind,_,cloud=atmosphere(self.model.day,second/DAY_SECONDS,float(self.model.recent_rain[i]),
                                float(self.model.soil[i]/max(1.,self.model.soil_capacity[i])),self.model.seed)
        storm=self.storm_start<=second<self.storm_end if self.storm_end>=0 else False
        strength=0.
        if storm:
            phase=(second-self.storm_start)/(self.storm_end-self.storm_start)
            strength=min(1.,4*phase,4*(1-phase))
            cloud=max(cloud,.65+.34*strength)
            wind=tuple(v*(1+strength*.85) for v in wind)
        rain=float(self.storm_peak*strength) if storm else 0.
        if self.drizzle_start<=second<self.drizzle_end:
            rain+=self.drizzle_rate
            cloud=max(cloud,.74)
        hour=(8.+second/3600)%24.
        ambient=float(self.model.temperature[i])+5.5*cos(2*pi*(hour-15)/24)-3.4*strength
        return ambient,rain,float(cloud),wind,storm

    def microclimate(self,x,y,shelter,second):
        ambient,rain,cloud,wind,storm=self.atmosphere(second)
        heat,smoke,nearest=self.exposure(x,y,shelter,wind)
        if shelter:
            mean=float(self.model.mean_temp[self.model.start])
            _,n=self.region.coordinates_sn(x,y)
            depth=max(0.,float(n)-self.region.site.cave_mouth_m)
            mix=.18+.40*exp(-depth/7.)
            ambient=mean+mix*(ambient-mean)+1.2
            felt=ambient+heat
        else:
            hour=(8.+second/3600)%24.
            solar=max(0.,cos(2*pi*(hour-12)/24))
            felt=ambient+3.5*solar*(1-cloud)-min(3.,rain*.32)+heat
        return ambient,felt,heat,smoke,nearest

    def exposure(self,x,y,shelter,wind):
        heat=smoke=0.
        nearest=None
        if not shelter:
            wx,wy=wind
            speed=max(.01,hypot(wx,wy))
            for fx,fy,intensity in self.fire_frame:
                d=hypot(x-fx,y-fy)
                if d>55.:
                    continue
                heat+=intensity*min(42.,260./max(4.,d)**1.55)
                downwind=(wx*(x-fx)+wy*(y-fy))/speed
                if downwind>=-3:
                    smoke+=intensity*max(0.,1-d/45.)*max(0.,1-abs(-wy*(x-fx)+wx*(y-fy))/speed/14.)
                if nearest is None or d<nearest[0]:
                    nearest=(d,fx,fy)
        for fx,fy,intensity in self.material_fires:
            d=hypot(x-fx,y-fy)
            if d<=12.:
                heat+=intensity*min(36.,100./max(1.0,d)**1.5)
                smoke+=intensity*max(0.,1-d/12.)*(.65 if shelter else .30)
                if nearest is None or d<nearest[0]:
                    nearest=(d,fx,fy)
        return min(70.,heat),min(1.,smoke),nearest

    def strike(self,a,b,second):
        x,y=self.xy(a,b)
        self.last_strike=(self.model.day,second,x,y)
        self.stats["lightning_strikes"]+=1
        self.events.append(dict(kind="lightning",day=self.model.day,second=second,x=x,y=y))
        if self.land[b,a] and self.fuel[b,a]+self.wood_fuel[b,a]>.4 and not self.burning[b,a]:
            chance=.70*max(0.,1-self.moisture[b,a]/.38)**1.5
            if self.rng.random()<chance:
                self.burning[b,a]=True
                self.stats["lightning_ignitions"]+=1
                self.events.append(dict(kind="ignition",day=self.model.day,second=second,x=x,y=y))

    def debit(self,food,amount,patch=None):
        w=self.wildlife
        i=w.home[0]
        budget=w.food_budget[0]
        if patch is None:
            available=float(budget[:,food].sum())
            take=min(amount,available,float(self.model.food[food,i]))
            if available>0:
                budget[:,food]*=1-take/available
        else:
            take=min(amount,float(budget[patch,food]),float(self.model.food[food,i]))
            budget[patch,food]-=take
        self.model.food[food,i]-=take
        w.food_reference[0][food]-=take
        return take

    def advance(self,second,elapsed):
        ambient,rain,cloud,wind,storm=self.atmosphere(second)
        self.moisture=np.clip(self.moisture+elapsed/3600*(rain*self.rain_pattern*.085-max(0.,ambient-5)*.00035*(1-.5*cloud)),.025,.95)
        self.wood_moisture=np.clip(self.wood_moisture+elapsed/3600*(rain*self.rain_pattern*.012-max(0.,ambient-5)*.00008*(1-.5*cloud)),.04,.95)
        while self.strike_index<len(self.schedule) and self.schedule[self.strike_index][0]<=second:
            stamp,a,b=self.schedule[self.strike_index]
            self.strike_index+=1
            self.strike(a,b,stamp)
        if not self.burning.any():
            self.fire_frame=()
            self.wildlife.fire_positions=()
            return
        burning=self.burning.copy()
        dry=np.clip(1.-self.moisture/.70,0.,1.)
        potential=np.minimum(self.fuel,elapsed*.010*dry*burning)
        consumed=self.debit(8,float(potential.sum()))
        if potential.sum()>0:
            self.fuel-=potential*(consumed/float(potential.sum()))
        self.stats["fuel_kg_burned"]+=consumed
        wood_dry=np.clip(1.-self.wood_moisture/.80,0.,1.)
        wood_consumed=np.minimum(self.wood_fuel,elapsed*.0030*wood_dry*burning)
        self.wood_fuel-=wood_consumed
        self.stats["standing_wood_kg_burned"]+=float(wood_consumed.sum())
        self.burn_age[burning]+=elapsed
        self.stats["burning_cell_seconds"]+=float(burning.sum())*elapsed
        self.stats["longest_cell_fire_seconds"]=max(self.stats["longest_cell_fire_seconds"],float(self.burn_age.max()))
        new_char=(self.initial_fuel-self.fuel)>np.maximum(.3,self.initial_fuel*.12)
        new_char|=(self.initial_wood_fuel-self.wood_fuel)>np.maximum(.3,self.initial_wood_fuel*.12)
        changed=new_char & ~self.charred
        self.charred|=new_char
        if changed.any():
            for j,site in enumerate(self.wildlife.food_sites):
                a,b=self.index(site.x,site.y)
                if j not in self.burned_sites and self.inside(a,b) and self.charred[b,a]:
                    self.burned_sites.add(j)
                    amount=self.debit(site.food,float(self.wildlife.food_budget[0][j,site.food]),j)
                    self.stats["edible_kg_burned"]+=amount
                    self.wildlife.patch_weights[0][j,:]=0.
            self.char_frame=tuple(self.xy(int(a),int(b)) for b,a in np.argwhere(self.charred))
        wx,wy=wind
        for b,a in np.argwhere(burning):
            surface_active=self.fuel[b,a]>=.03 and self.moisture[b,a]<=.62 and consumed>1e-10
            wood_active=self.wood_fuel[b,a]>=.05 and self.wood_moisture[b,a]<.76 and wood_consumed[b,a]>1e-10
            if not (surface_active or wood_active):
                self.burning[b,a]=False
                self.events.append(dict(kind="extinguished",day=self.model.day,second=second,x=self.xy(a,b)[0],y=self.xy(a,b)[1],duration_s=float(self.burn_age[b,a])))
                self.burn_age[b,a]=0.
                continue
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                x,y=int(a+dx),int(b+dy)
                if self.inside(x,y) and self.land[y,x] and self.fuel[y,x]+self.wood_fuel[y,x]>.15 and not self.burning[y,x]:
                    hazard=max(0.,1-self.moisture[y,x]/.40)**2 * max(.15,1+(dx*wx+dy*wy)/8.) * .00048
                    if self.rng.random()<1-exp(-elapsed*hazard):
                        self.burning[y,x]=True
                        self.stats["spread_cells"]+=1
        self.fire_frame=tuple((*self.xy(int(a),int(b)),float(max(.10,dry[b,a] if self.fuel[b,a]>.03 else 0.,wood_dry[b,a] if self.wood_fuel[b,a]>.05 else 0.))) for b,a in np.argwhere(self.burning))
        self.wildlife.fire_positions=tuple((x,y) for x,y,_ in self.fire_frame)

    def frame(self,second):
        ambient,rain,cloud,wind,storm=self.atmosphere(second)
        flash=None
        if self.last_strike and self.last_strike[0]==self.model.day:
            stamp=ceil(self.last_strike[1]/30.)*30.
            if 0<=second-stamp<.8:
                flash=(stamp,*self.last_strike[2:])
        return WeatherFrame(ambient,rain,cloud,wind,storm,flash,self.fire_frame,self.char_frame,
                            self.stats["lightning_strikes"],self.stats["lightning_ignitions"],self.stats["fuel_kg_burned"]+self.stats["standing_wood_kg_burned"])

    def report(self):
        return {"statistics":dict(self.stats),"active_cells":len(self.fire_frame),"charred_cells":len(self.char_frame),
                "burned_food_sites":len(self.burned_sites),"remaining_fuel_kg":float(self.fuel.sum()),
                "standing_wood_initial_kg":float(self.initial_wood_fuel.sum()),"standing_wood_remaining_kg":float(self.wood_fuel.sum()),
                "standing_wood_balance_error_kg":float(self.initial_wood_fuel.sum()-self.wood_fuel.sum()-self.stats["standing_wood_kg_burned"]),"events":list(self.events)}
