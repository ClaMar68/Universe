from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import json
import signal
import time
import numpy as np


from .solar import calendar_time, year_phase, daylight_energy, TROPICAL_YEAR
from .habitat import select_habitat

VERSION = "2.1"
YEAR = TROPICAL_YEAR
PLANTS = ("grass_leaves", "fruit", "berries", "nuts_seeds", "roots_tubers", "toxic_plants", "aquatic_producers")
FOODS = PLANTS + ("mushrooms", "land_detritus", "water_detritus", "eggs")
GUILDS = ("insects", "aquatic_invertebrates", "small_mammals", "birds", "large_herbivores", "fish", "predators")
PLANT_DENSITY = np.array([130000, 180000, 30000, 175000, 21000, 13000, 25000.])
PLANT_RATE = np.array([.032, .0028, .009, .0023, .017, .014, .075])
PLANT_LOSS = np.array([.0035, .00009, .00065, .00008, .0025, .002, .012])
FOOD_DECAY = np.array([.027, .12, .17, .013, .018, .035, .08, .20])


@dataclass(frozen=True)
class Guild:
    density: float
    initial: float
    mass: float
    intake: float
    water: float
    juvenile_days: float
    adult_days: float
    old_days: float
    offspring_per_adult_year: float
    move_per_week: float
    diet: tuple
    aquatic: bool = False


SPECS = (
    Guild(500000, 80000, .0003, .00007, .000003, 18, 75, 22, 38, .025, ((0,.45),(1,.12),(2,.09),(5,.03),(8,.31))),
    Guild(900000, 180000, .0004, .00009, 0, 25, 100, 30, 30, .015, ((6,.65),(9,.35)), True),
    Guild(115, 18, .45, .035, .15, 70, 680, 240, 14, .012, ((0,.50),(2,.14),(3,.19),(4,.17))),
    Guild(95, 14, .085, .021, .04, 55, 1050, 420, 10, .09, ((0,.10),(1,.12),(2,.13),(3,.24),(11,.41))),
    Guild(13, 2.4, 18, 1.0, 5, 365, 2600, 850, 1.7, .05, ((0,.82),(1,.05),(2,.05),(4,.08))),
    Guild(16000, 2100, .12, .009, 0, 170, 1100, 400, 18, .055, ((6,.42),(12,.58)), True),
    Guild(.85, .12, 1.5, .13, .45, 205, 1600, 570, 3.2, .07, ((10,.07),(11,.035),(13,.72),(14,.175))),
)
AGE_MASS = np.array([.38,1.,.88])
AGE_NEED = np.array([.65,1.,.87])
EGG_MASS = SPECS[3].mass * AGE_MASS[0]
PREY_CAPTURE = np.array([.055,.052,.025,.016,.005,.012,.005])
EDIBLE = (0,1,2,3,4,7)
HUMAN_FOOD_NAMES = tuple(FOODS[i] for i in EDIBLE)


class Ecosystem:
    def __init__(self, world, seed=None, calendar_offset_days=0, habitat_radius=256.):
        self.world = world
        self.habitat_radius = habitat_radius
        meta = world["meta"]
        self.w, self.h = int(meta["width"]), int(meta["height"])
        self.seed = int(meta["seed"])+73019 if seed is None else int(seed)
        if not 0 <= self.seed < 2**64:
            raise ValueError("Ecosystem seed must be in [0, 2**64)")
        self.rng = np.random.default_rng(self.seed)
        self.day = 0
        self.calendar_offset_days = int(calendar_offset_days)
        self.cell_area = float(meta["cell_km"])**2
        all_biome = np.asarray(world["biome"])
        self.indices = np.flatnonzero(all_biome != 0)
        self.n = len(self.indices)
        self.inverse = np.full(self.w*self.h,-1,dtype=np.int32)
        self.inverse[self.indices] = np.arange(self.n)
        self.biome = all_biome[self.indices]
        self.land = self.biome >= 2
        self.site = select_habitat(world)
        self.start = int(self.inverse[self.site.cell if self.site else meta["start"]])
        if self.start<0:
            raise ValueError("World start must be on land")
        self.mean_temp = self._extract("temperature")
        self.rain = self._extract("rain")
        self.flow = self._extract("flow") * self._extract("river")
        self.fertility = self._extract("fertility")/100
        self.fresh_access = (self._extract("resources",int)&1)>0
        self.latitude = float(meta.get("center_latitude_deg",37.)) + (self.h/2-self.indices//self.w-.5)*float(meta["cell_km"])/111.2
        self.season_shift = np.where(self.latitude<0,YEAR/2,0.)
        self.amplitude = np.clip(np.abs(self.latitude)*.28,3,20)
        river_width_m = np.clip(4*np.sqrt(self.flow),0,100)
        self.water_area = np.where(self.biome==1,self.cell_area*.82,river_width_m/1000*float(meta["cell_km"]))
        freshwater=self.indices[self.water_area>0]
        origin=int(self.site.cell if self.site else meta["start"])
        if len(freshwater):
            distance=np.hypot(freshwater%self.w-origin%self.w,freshwater//self.w-origin//self.w)
            nearest=int(np.argmin(distance))
            self.nearest_water={"cell_index":int(freshwater[nearest]),"center_distance_km":float(distance[nearest]*meta["cell_km"])}
        else:
            self.nearest_water=None
        self.land_area = np.where(self.land,np.maximum(0,self.cell_area-self.water_area),0.)
        self.edges = self._build_edges()
        self.plant_cap, self.animal_cap = self._capacities()
        self.plants = self.plant_cap * self.rng.uniform(.33,.69,(len(PLANTS),self.n))
        self.seeds = self.plants*.018
        self.food = np.zeros((len(FOODS),self.n))
        self.food[0] = self.plants[0]*.15
        self.food[4] = self.plants[4]*.10
        self.food[5] = self.plants[5]*.10
        self.food[6] = self.plants[6]*.25
        self.food[8] = self.plants[:6].sum(axis=0)*.10
        self.food[9] = self.plants[6]*.2
        if self.site is not None:
            phase=(year_phase(self.calendar_time(0))*YEAR+self.season_shift[self.start])%YEAR
            initial_stocks=((2,.0012),(3,.012)) if not self.calendar_offset_days else (
                (1,.025*float(self._window(phase,208,37,120,280))),
                (2,.0012+.035*float(self._window(phase,173,42,100,257))),
                (3,.012+.020*float(self._window(phase,257,38,195,320))))
            for i,fraction in initial_stocks:
                carry=self.plants[i,self.start]*fraction
                self.plants[i,self.start]-=carry
                self.food[i,self.start]+=carry
        self.fungi = self.food[8]*.008
        self.animals = np.empty((len(GUILDS),3,self.n))
        for i,spec in enumerate(SPECS):
            population = self.animal_cap[i]*(spec.initial/spec.density)*self.rng.uniform(.7,1.3,self.n)
            self.animals[i] = np.array([.25,.65,.10])[:,None]*population
        self.eggs = np.zeros((21,self.n))
        self.soil_capacity = np.where(self.land,65+145*self.fertility,0.)
        self.soil = self.soil_capacity*.64
        self.snow = np.zeros(self.n)
        self.puddle_capacity = self.land_area*1e6*(.22+.9*self.fertility)
        self.puddles = self.puddle_capacity*.35
        self.surface_water = self.puddles+self._perennial_water(np.full(self.n,-1.))
        self.temperature = self.mean_temp - self.amplitude
        self.recent_rain = np.zeros(self.n)
        if self.calendar_offset_days:
            phase=(year_phase(self.calendar_time(0))*YEAR+self.season_shift)%YEAR
            self.temperature=self.mean_temp+self.amplitude*np.sin(2*np.pi*(phase-80)/YEAR)
        self.last_water_satisfaction = np.ones((len(GUILDS),self.n))
        self.last_food_satisfaction = np.ones_like(self.last_water_satisfaction)
        self.last_production = np.zeros(self.n)
        self.deaths = {k:np.zeros(len(GUILDS)) for k in ("natural","hunger","thirst","predation","extinction")}
        self.births = np.zeros(len(GUILDS))
        self.wildlife = None
        if self.site is not None:
            from .wildlife import LocalWildlife
            self.wildlife = LocalWildlife(self)
        self.history = [self.summary()]
        self.start_history = [self.summary(self.start)]
        self.extinctions = []

    def calendar_time(self,days,hour_offset=0.):
        return calendar_time(self.calendar_offset_days+days,hour_offset)

    def _extract(self,name,dtype=float):
        return np.asarray(self.world[name],dtype=dtype)[self.indices]

    def _build_edges(self):
        edges=[]
        for dy,dx in ((0,-1),(0,1),(-1,0),(1,0)):
            y=self.indices//self.w+dy
            x=self.indices%self.w+dx
            valid=(x>=0)&(x<self.w)&(y>=0)&(y<self.h)
            source=np.flatnonzero(valid)
            dest=self.inverse[y[valid]*self.w+x[valid]]
            keep=dest>=0
            edges.append((source[keep],dest[keep]))
        return edges

    def _capacities(self):
        biome_factors = np.array([
            [0,0,0,0,0,0],
            [0,0,0,0,0,0],
            [1,.19,.52,.19,.75,.55],
            [.56,1,1,1,.65,.8],
            [.55,.42,.55,.44,.60,.65],
            [.32,.08,.19,.09,.38,.30],
            [.75,.52,.64,.32,.72,.72],
            [.12,.014,.08,.012,.14,.12],
            [.008,0,0,0,.01,.004],
            [.08,.015,.05,.015,.08,.07],
        ])
        fertile = .13+.87*self.fertility
        land_factor = biome_factors[self.biome].T*fertile
        plant_cap=np.empty((len(PLANTS),self.n))
        plant_cap[:6] = PLANT_DENSITY[:6,None]*land_factor*self.land_area
        plant_cap[6] = PLANT_DENSITY[6]*self.water_area
        hab = self._extract("habitats",int)
        capacities = []
        for i,s in enumerate(SPECS):
            if s.aquatic:
                density_factor = np.clip((self.mean_temp+5)/16,.08,1.)
                capacities.append(s.density*self.water_area*density_factor)
            else:
                bit = (5,0,1,2,0,0,3)[i]
                suitability = land_factor[0]*.7+land_factor[2]*.3
                if i==4:
                    suitability = np.maximum(land_factor[0],.30*land_factor[2])
                factor=np.where((hab&(1<<bit))!=0,1.,.18)
                suitability *= factor * np.where(self.fresh_access,1.,.68)
                capacities.append(s.density*self.land_area*suitability)
        return plant_cap,np.asarray(capacities)

    def _spread(self,values,eligible,rate):
        counts=np.zeros(self.n)
        for source,dest in self.edges:
            valid=eligible[dest]&eligible[source]
            counts[source[valid]]+=1
        outgoing=np.divide(values*rate,counts,out=np.zeros_like(values),where=counts>0)
        result=values.copy()
        for source,dest in self.edges:
            valid=eligible[dest]&eligible[source]
            s,d=source[valid],dest[valid]
            result[...,s]-=outgoing[...,s]
            result[...,d]+=outgoing[...,s]
        return np.maximum(result,0.)

    def _perennial_water(self,season):
        supply=np.where(self.fresh_access & self.land,self.land_area*1e6*.035,0.)
        supply+=np.where(self.biome==1,self.water_area*1e6*.035,0.)
        supply+=self.flow*86400*1000*.001
        return supply*np.clip(.85+.28*season,.40,1.2)

    def _climate(self):
        date=self.calendar_time(self.day)
        phase = (year_phase(date)*YEAR+self.season_shift)%YEAR
        season = np.sin(2*np.pi*(phase-80)/YEAR)
        self.temperature = self.mean_temp+self.amplitude*season+float(self.rng.normal(0,1.1))
        weather = self.rng.gamma(1.3,1/1.3,self.n)
        self.recent_rain = self.rain/YEAR*np.maximum(.3,1-.28*season)*weather
        snow = np.where(self.temperature<0,self.recent_rain,0.)
        self.snow += snow
        melt=np.minimum(self.snow,np.maximum(self.temperature,0)*.8)
        self.snow -= melt
        rain = self.recent_rain-snow+melt
        infiltrate=rain*.92
        overflow=np.maximum(self.soil+infiltrate-self.soil_capacity,0.)
        self.soil=np.minimum(self.soil+infiltrate,self.soil_capacity)
        sunlight=np.clip(daylight_energy(date,self.latitude)/.50,0.,1.)
        evap_potential=np.maximum(.12,.28+.075*np.maximum(self.temperature,0))*sunlight
        self.soil=np.maximum(0,self.soil-evap_potential*np.minimum(1,self.soil/35))
        self.puddles=np.minimum(self.puddle_capacity,self.puddles+(rain*.08+overflow*.06)*self.land_area*1e6)
        self.puddles=np.maximum(0,self.puddles-evap_potential*self.land_area*1e6*.065)
        self.surface_water=self.puddles+self._perennial_water(season)
        return phase,sunlight

    @staticmethod
    def _window(phase,center,width,first,last):
        return np.exp(-((phase-center)/width)**2)*((phase>=first)&(phase<=last))

    def _grow(self,phase,sunlight):
        warm=np.exp(-((self.temperature-19)/16)**2)*np.clip((self.temperature+1)/7,0,1)
        moisture=np.divide(self.soil,self.soil_capacity,out=np.zeros_like(self.soil),where=self.soil_capacity>0)
        land_climate=warm*np.clip(moisture*2.7,0,1)*sunlight
        aquatic_climate=np.clip((self.temperature+4)/16,0,1)*sunlight
        climate=np.broadcast_to(land_climate,self.plants.shape).copy()
        climate[-1]=aquatic_climate
        density=np.divide(self.plants,self.plant_cap,out=np.zeros_like(self.plants),where=self.plant_cap>0)
        crowd=np.clip(1-density,0,1)
        insect_count=self.animals[0].sum(axis=0)
        pollination=.22+.78*np.clip(insect_count/np.maximum(1,self.animal_cap[0]*.28),0,1)
        season=np.stack((np.ones(self.n),self._window(phase,208,37,120,280),
                         self._window(phase,173,42,100,257),
                         self._window(phase,257,38,195,320),.24+.76*self._window(phase,231,66,100,330),
                         np.ones(self.n),np.ones(self.n)))
        season[1:3]*=pollination
        potential=self.plants*PLANT_RATE[:,None]*climate*(.32+.68*crowd)
        seedlings=np.minimum(self.seeds*.034*climate*crowd,np.maximum(self.plant_cap-self.plants,0))
        self.seeds-=seedlings
        self.plants+=seedlings
        structure=np.minimum(potential*.38,np.maximum(self.plant_cap-self.plants,0))
        edible=potential*.53*season
        new_seeds=potential*.045*season
        self.plants+=structure
        self.food[:7]+=edible
        self.seeds+=new_seeds
        stress=np.clip(.13-moisture,0,.13)*.014
        mortality=self.plants*(PLANT_LOSS[:,None]+stress[None,:])
        mortality[-1]=self.plants[-1]*PLANT_LOSS[-1]
        seed_loss=self.seeds*.0009
        self.plants-=mortality
        self.seeds-=seed_loss
        self.food[8]+=(mortality[:6]+seed_loss[:6]).sum(axis=0)
        self.food[9]+=mortality[-1]+seed_loss[-1]
        decay=self.food[:8]*FOOD_DECAY[:,None]*np.clip(.60+.025*np.maximum(self.temperature,0),.5,1.5)
        self.food[:8]-=decay
        self.food[8]+=decay[:6].sum(axis=0)+decay[7]
        self.food[9]+=decay[6]
        decomposition=np.minimum(self.food[8],self.food[8]*.0022*land_climate)
        self.food[8]-=decomposition
        self.fungi+=decomposition*.12
        fungus_fruit=self.fungi*.028*land_climate
        self.fungi-=fungus_fruit
        self.food[7]+=fungus_fruit
        fungus_loss=self.fungi*.002
        self.fungi-=fungus_loss
        self.food[8]+=fungus_loss
        self.food[8]*=1-.0017*(.2+.8*warm)
        self.food[9]*=1-.007*(.25+.75*aquatic_climate)
        self.last_production=(structure+edible+new_seeds).sum(axis=0)
        if self.day%30==0:
            for i in range(len(PLANTS)):
                self.seeds[i]=self._spread(self.seeds[i],self.plant_cap[i]>0,.13 if i==6 else .045)
        return warm,phase

    def _animal_mass(self,i):
        return (self.animals[i]*AGE_MASS[:,None]).sum(axis=0)*SPECS[i].mass

    def _eat(self):
        count=self.animals.sum(axis=1)
        need=np.stack([(self.animals[i]*AGE_NEED[:,None]).sum(axis=0)*spec.intake for i,spec in enumerate(SPECS)])
        remaining=need.copy()
        prey=np.stack([self._animal_mass(i) for i in range(len(GUILDS))])
        stock=np.vstack((self.food,prey))
        access=np.array([.35,.42,.45,.30,.15,.25,.36,.38,.035,.28,.16,*PREY_CAPTURE])[:,None]
        available=stock*access
        prey_encounter=np.divide(count,count+.08*self.animal_cap,out=np.zeros_like(count),where=(count+.08*self.animal_cap)>0)
        available[len(FOODS):]*=prey_encounter
        taken=np.zeros_like(available)
        for _ in range(2):
            requested=np.zeros_like(available)
            demands=[]
            for i,spec in enumerate(SPECS):
                ids=np.array([p for p,_ in spec.diet])
                weights=np.array([p for _,p in spec.diet])[:,None]
                attractiveness=weights*np.divide(available[ids],available[ids]+remaining[i]*.3+1e-12)
                total=attractiveness.sum(axis=0)
                req=np.divide(attractiveness*remaining[i],total,out=np.zeros_like(attractiveness),where=total>0)
                requested[ids]+=req
                demands.append((ids,req))
            fraction=np.minimum(1,np.divide(available,requested,out=np.ones_like(available),where=requested>0))
            actual=requested*fraction
            available=np.maximum(available-actual,0.)
            taken+=actual
            for i,(ids,req) in enumerate(demands):
                remaining[i]=np.maximum(0,remaining[i]-(req*fraction[ids]).sum(axis=0))
        self.food-=taken[:len(FOODS)]
        self.food=np.maximum(self.food,0)
        egg_before=self.eggs.sum(axis=0)*EGG_MASS
        egg_fraction=np.divide(taken[10],egg_before,out=np.zeros(self.n),where=egg_before>0)
        self.eggs*=1-np.clip(egg_fraction,0,1)
        self.food[10]=self.eggs.sum(axis=0)*EGG_MASS
        for i in range(len(GUILDS)):
            loss=np.divide(taken[len(FOODS)+i],prey[i],out=np.zeros(self.n),where=prey[i]>0)
            dead=count[i]*np.clip(loss,0,1)
            self.deaths["predation"][i]+=dead.sum()
            self.animals[i]*=1-np.clip(loss,0,1)
        intake=need-remaining
        for i,spec in enumerate(SPECS):
            self.food[9 if spec.aquatic else 8]+=intake[i]*.18
        fed=np.divide(intake,need,out=np.ones_like(need),where=need>0)
        self.last_food_satisfaction=fed
        return fed

    def _drink(self):
        demand=np.stack([self.animals[i].sum(axis=0)*spec.water for i,spec in enumerate(SPECS)])
        total=demand.sum(axis=0)
        satisfied=np.clip(np.divide(self.surface_water,total,out=np.ones(self.n),where=total>0),0,1)
        consumed=total*satisfied
        self.surface_water-=consumed
        self.puddles=np.maximum(0,self.puddles-consumed)
        self.last_water_satisfaction=np.where(demand>0,satisfied[None,:],1.)
        return self.last_water_satisfaction

    def _kill(self,i,cause,fraction):
        dead=self.animals[i]*np.clip(fraction,0,1)
        self.animals[i]-=dead
        self.deaths[cause][i]+=dead.sum()
        self.food[9 if SPECS[i].aquatic else 8]+=(dead*AGE_MASS[:,None]).sum(axis=0)*SPECS[i].mass

    def _demography(self,fed,water,warm,phase):
        bird=3
        self.food[8]+=self.eggs.sum(axis=0)*.009*EGG_MASS
        self.eggs*=.991
        hatched=self.eggs[-1]*np.clip(warm*1.35,0,1)
        self.food[8]+=(self.eggs[-1]-hatched)*EGG_MASS
        self.eggs[1:]=self.eggs[:-1].copy()
        self.eggs[0]=0
        self.animals[bird,0]+=hatched
        self.births[bird]+=hatched.sum()
        for i,spec in enumerate(SPECS):
            self._kill(i,"hunger",(1-fed[i])**1.5*(.038 if i in (0,1) else .022))
            self._kill(i,"thirst",(1-water[i])**1.6*.065)
            stress=np.where(spec.aquatic,np.clip((-self.temperature-3)/22,0,.30),np.clip((-self.temperature-6)/35,0,.3))
            daily=np.array([.20/spec.juvenile_days,.08/spec.adult_days,1/spec.old_days])[:,None]
            self._kill(i,"natural",daily+stress*.008)
            maturation=self.animals[i,0]/spec.juvenile_days*np.clip(fed[i]*water[i],0,1)
            aging=self.animals[i,1]/spec.adult_days
            self.animals[i,0]-=maturation
            self.animals[i,1]+=maturation-aging
            self.animals[i,2]+=aging
            count=self.animals[i].sum(axis=0)
            crowd=np.divide(count,self.animal_cap[i],out=np.ones(self.n),where=self.animal_cap[i]>0)
            season=np.clip(warm*1.55,0,1)
            if i not in (0,1,5):
                season*=self._window(phase,142,85,32,280)
            reproduction=np.clip((fed[i]-.55)/.4,0,1)*np.clip((water[i]-.55)/.4,0,1)
            reproduction*=np.clip(1-crowd,0,1)*season
            potential=self.animals[i,1]*spec.offspring_per_adult_year/YEAR*reproduction*2
            intake=(self.animals[i]*AGE_NEED[:,None]).sum(axis=0)*spec.intake*fed[i]
            children=np.minimum(potential,intake*.22/(spec.mass*AGE_MASS[0]))
            if i==bird:
                self.eggs[0]+=children
            else:
                self.animals[i,0]+=children
                self.births[i]+=children.sum()
            if self.day%7==0:
                for age in range(3):
                    self.animals[i,age]=self._spread(self.animals[i,age],self.animal_cap[i]>0,spec.move_per_week)
            total=float(self.animals[i].sum())
            eggs=float(self.eggs.sum()) if i==bird else 0
            if 0<total+eggs<1 and (self.wildlife is None or self.wildlife.counts()[i]==0):
                self._kill(i,"extinction",1.)
                if i==bird:
                    self.food[8]+=self.eggs.sum(axis=0)*EGG_MASS
                    self.eggs.fill(0)
                self.extinctions.append({"day":self.day,"guild":GUILDS[i]})
        self.food[10]=self.eggs.sum(axis=0)*EGG_MASS

    def step(self):
        if self.wildlife is not None:
            self.wildlife.finish_day()
        self.day+=1
        phase,sunlight=self._climate()
        warm,phase=self._grow(phase,sunlight)
        fed=self._eat()
        water=self._drink()
        self._demography(fed,water,warm,phase)
        if self.wildlife is not None:
            self.wildlife.exchange()
            self.wildlife.start_day()
        date=self.calendar_time(self.day)
        if self.day%7==0 or (date.month==1 and date.day==1):
            self.history.append(self.summary())
            self.start_history.append(self.summary(self.start))

    def population(self):
        counts = self.animals.sum(axis=1)
        return self.wildlife.add_counts(counts) if self.wildlife is not None else counts

    def summary(self,index=None):
        select=slice(None) if index is None else index
        populations=self.population()[:,select].reshape(len(GUILDS),-1).sum(axis=1)
        foods=self.food[:,select].reshape(len(FOODS),-1).sum(axis=1)
        date=self.calendar_time(self.day)
        return {"day":self.day,"year":date.year-2025,"day_of_year":date.timetuple().tm_yday,"date":date.date().isoformat(),
                "animal_counts":dict(zip(GUILDS,map(float,populations))),
                "food_kg_dry":dict(zip(FOODS,map(float,foods))),
                "eggs":float(self.eggs[:,select].sum()),
                "plant_kg_dry":float(self.plants[:,select].sum()),
                "seed_kg_dry":float(self.seeds[:,select].sum()),
                "water_liters_available_today":float(self.surface_water[select].sum()),
                "temperature_c":float(np.mean(self.temperature[select])),
                "rain_mm_today":float(np.mean(self.recent_rain[select]))}

    def snapshot(self):
        return {"summary":self.summary(),"start":self.summary(self.start),
                "indices":self.indices,"width":self.w,"height":self.h,
                "food":self.food[list(EDIBLE)].sum(axis=0).copy(),
                "animals":self.population(),
                "water":self.surface_water.copy(),
                "plants":self.plants.sum(axis=0).copy(),
                "temperature":self.temperature.copy(),"snow":self.snow.copy(),
                "food_groups":self.food[:8].copy(),
                "eggs":self.eggs.sum(axis=0).copy(),
                "local_weather":(float(self.recent_rain[self.start]),float(self.soil[self.start]/max(1.,self.soil_capacity[self.start]))),
                "history":tuple(self.history)}

    def save(self,run_directory,elapsed_seconds):
        folder=Path(run_directory)
        folder.mkdir(parents=True,exist_ok=True)
        final=self.summary()
        initial=self.history[0]
        history=list(self.history)
        start_history=list(self.start_history)
        if history[-1]["day"]!=self.day:
            history.append(final)
            start_history.append(self.summary(self.start))
        report={"model":"Genesis ecosystem "+VERSION,"world_fingerprint":self.world["meta"]["fingerprint"],
                "seed":self.seed,"simulated_days":self.day,"elapsed_wall_seconds":round(elapsed_seconds,3),
                "population_unit":"expected cohort counts plus reserved living individual wildlife agents",
                "local_wildlife":self.wildlife.report() if self.wildlife else None,
                "biomass_unit":"kg approximate dry matter",
                "initial":initial,"final":final,"start_region":self.summary(self.start),
                "nearest_mapped_freshwater_to_start":self.nearest_water,
                "starting_habitat":self.site.as_dict() if self.site else None,
                "guilds":{g:{"births_or_hatches":float(self.births[i]),
                            "deaths":{k:float(v[i]) for k,v in self.deaths.items()},
                            "initial":initial["animal_counts"][g],"final":final["animal_counts"][g]}
                          for i,g in enumerate(GUILDS)},
                "extinctions":self.extinctions,"history":history,"start_region_history":start_history}
        path=folder/"ecosystem_report.json"
        path.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        np.savez_compressed(folder/"ecosystem_state.npz",day=self.day,seed=self.seed,
                            world_fingerprint=self.world["meta"]["fingerprint"],indices=self.indices,
                            shape=(self.h,self.w),plants=self.plants,seeds=self.seeds,food=self.food,
                            fungi=self.fungi,animals=self.animals,eggs=self.eggs,soil=self.soil,
                            snow=self.snow,puddles=self.puddles,surface_water=self.surface_water,
                            temperature=self.temperature,individual_counts=self.wildlife.add_counts(np.zeros((len(GUILDS),self.n))) if self.wildlife else np.zeros((len(GUILDS),self.n)))
        return path.resolve()


def new_run_directory(output):
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    return Path(output)/"ecosystem"/stamp


def run_headless(world,output,days,seed=None):
    if not 1<=days<=36500:
        raise ValueError("Ecosystem duration must be in [1,36500] days")
    start=time.perf_counter()
    model=Ecosystem(world,seed)
    print(f"Genesis Ecosystem {VERSION} | {model.n:,} habitat cells | seed {model.seed} | {days} days | no humans",flush=True)
    stopped=False
    def stop_after_day(signum,frame):
        nonlocal stopped
        stopped=True
    previous=signal.signal(signal.SIGINT,stop_after_day)
    try:
        for _ in range(days):
            model.step()
            if model.day%90==0 or model.day==days:
                report=model.summary()
                values=" | ".join(f"{g}: {v:,.0f}" for g,v in report["animal_counts"].items())
                print(f"Day {model.day:,}/{days:,} | {values}",flush=True)
            if stopped:
                print(f"Stopped at day {model.day:,}; saving current observation",flush=True)
                break
    finally:
        signal.signal(signal.SIGINT,previous)
    path=model.save(new_run_directory(output),time.perf_counter()-start)
    print("Final observation:",path,flush=True)
    return path
