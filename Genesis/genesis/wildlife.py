from dataclasses import dataclass
import numpy as np
from .habitat import HabitatRegion
from .solar import calendar_time, sun_state, DAY_SECONDS

VISUAL_GUILDS = (0, 2, 3, 4, 5, 6)
LIMITS = {0:24, 2:24, 3:24, 4:12, 5:32, 6:8}
TICK = 900.
SENSE = np.array([14, 0, 40, 65, 75, 22, 75.])
HOME_RANGE = np.array([18., 0., 48., 80., 110., 110., 140.])
WATER_SENSE = np.array([14., 0., 100., 135., 120., 0., 110.])
SPEED = np.array([.25, 0, .8, 2.8, 1.15, .55, 1.7])
DIETS = {0:(0,1,2,8), 2:(0,2,3,4), 3:(0,1,2,3), 4:(0,1,2,4), 5:(6,9), 6:()}
RIPARIAN = {0:1.6,2:3.0,3:2.6,4:2.0,5:1.0,6:1.5}
GESTATION = {0:12, 2:30, 3:21, 4:180, 5:25, 6:63}
ACTIONS = ("rest", "explore", "forage", "drink", "flee", "hunt")
HERBIVORES = ("deer","wild_sheep","wild_goat","wild_horse","wild_cattle","deer")
HERBIVORE_MASS = {"deer":18.,"wild_sheep":13.,"wild_goat":10.,"wild_horse":75.,"wild_cattle":95.}


@dataclass(frozen=True)
class WildlifeFrame:
    identity: int
    guild: int
    x: float
    y: float
    heading: float
    action: str
    hunger: float
    thirst: float
    health: float
    fatigue: float
    moving: bool
    age_days: float
    species: str = ""


class PatchIndex:
    def __init__(self,points):
        self.points=points
        self.order=np.argsort(points[:,0],kind="stable")
        self.x=points[self.order,0]

    def nearest(self,position,sense,available):
        left=np.nextafter(position[0]-sense,-np.inf)
        right=np.nextafter(position[0]+sense,np.inf)
        lo,hi=np.searchsorted(self.x,(left,right))
        ids=self.order[lo:hi]
        ids=ids[available[ids]]
        if not len(ids):
            return -1
        ids=np.sort(ids)
        distances=np.linalg.norm(self.points[ids]-position,axis=1)
        index=int(distances.argmin())
        return int(ids[index]) if distances[index]<sense else -1


class LocalWildlife:
    def __init__(self, model):
        from .ecosystem import SPECS, AGE_MASS
        self.model = model
        self.specs = SPECS
        self.age_mass = AGE_MASS
        self.region = HabitatRegion(model.world, model.site,model.habitat_radius)
        self.rng = np.random.default_rng(model.seed ^ 0x7C0985)
        self.time = 0.
        self.end = 0.
        self.plan = None
        self.next_id = 1
        self.events = {name:0 for name in (*ACTIONS,"fed","water_found","birth","death","learned_food","learned_water","immigration","emigration")}
        self.radius = self.region.radius
        self.limits={g:round(n*(self.radius/256.)**2) for g,n in LIMITS.items()}
        self.resolution = 2.
        axis = np.arange(-self.radius, self.radius+1, self.resolution)
        self.axis = axis
        x,y = np.meshgrid(axis,axis)
        dist = self.region.river_distance(x,y)
        half = self.region.site.river_width_m/2
        land = (dist>half+1.6)&~self.region.cave_footprint(x,y)&(abs(x)<self.radius-2)&(abs(y)<self.radius-2)
        _,biome = self.region.sample(x,y)
        land &= biome>1
        for obj in self.region.obstacles:
            lo=np.maximum(0,np.floor((np.array([obj.x,obj.y])-obj.radius-3+self.radius)/self.resolution).astype(int))
            hi=np.minimum(len(axis),np.ceil((np.array([obj.x,obj.y])+obj.radius+3+self.radius)/self.resolution).astype(int)+1)
            xs,ys=np.meshgrid(axis[lo[0]:hi[0]],axis[lo[1]:hi[1]])
            land[lo[1]:hi[1],lo[0]:hi[0]] &= (xs-obj.x)**2+(ys-obj.y)**2>(obj.radius+1.6)**2
        water=(dist<half-1.6)&(abs(x)<self.radius-2)&(abs(y)<self.radius-2)
        self.land=land
        self.water=water
        self.land_points=np.column_stack((x[land],y[land]))
        self.water_points=np.column_stack((x[water],y[water]))
        self.bank_points=self.land_points[self.region.river_distance(*self.land_points.T)<half+5.] if len(self.land_points) else np.empty((0,2))
        self.bank_y=self.bank_points[:,1].copy()
        self.home = {g:int(model.inverse[model.site.river_cell]) if g==5 else model.start for g in VISUAL_GUILDS}
        self.area = {g:float(np.count_nonzero(water if g==5 else land))*self.resolution**2/1e6 for g in VISUAL_GUILDS}
        self.share = {g:min(1.,self.area[g]/max(1e-12,float((model.water_area if g==5 else model.land_area)[self.home[g]]))) for g in VISUAL_GUILDS}
        self.patches={}
        self.patch_weights={}
        self.boundaries={}
        self.food_sites=tuple(p for p in self.region.food_sites if self._land_at(p.x,p.y))
        self.site_count=len(self.food_sites)
        for g in (0,5):
            points=self.water_points if g==5 else self.land_points
            size=min(len(points),max(1,int(self.area[g]*350)))
            random_points=points[self.rng.choice(len(points),size,replace=False)] if len(points) else np.empty((0,2))
            if g==0:
                marked=np.array([(p.x,p.y) for p in self.food_sites],dtype=float).reshape(-1,2)
                self.patches[g]=np.concatenate((marked,random_points))
            else:
                self.patches[g]=random_points
            weights=self.rng.uniform(.25,1.75,(len(self.patches[g]),11))
            if g==0:
                weights[:,1:5]=0.
                for j,site in enumerate(self.food_sites):
                    weights[j,site.food]=site.radius**2
                for food in range(1,5):
                    if weights[:,food].sum()==0. and len(weights):
                        weights[:,food]=1.
            self.patch_weights[g]=weights/np.maximum(1e-12,weights.sum(axis=0))
            self.boundaries[g]=points[np.max(np.abs(points),axis=1)>self.radius-18.] if len(points) else points
        self.patch_indexes={g:PatchIndex(points) for g,points in self.patches.items()}
        self.food_budget={}
        self.food_reference={}
        self.habitat_weights={}
        for g in VISUAL_GUILDS:
            points=self.water_points if g==5 else self.land_points
            if len(points):
                bank=self.region.river_distance(*points.T)
                near=np.linalg.norm(points,axis=1)
                if g==5:
                    weights=.3+np.exp(-near/115.)
                else:
                    if self.radius<=256.:
                        food_density=np.zeros(len(points))
                        for site in self.food_sites:
                            if site.food in DIETS[g] or g==6:
                                food_density+=np.exp(-((points[:,0]-site.x)**2+(points[:,1]-site.y)**2)/(2*15.**2))
                    else:
                        density_grid=np.zeros(land.shape)
                        for site in self.food_sites:
                            if site.food in DIETS[g] or g==6:
                                ix,iy=np.rint((np.array((site.x,site.y))+self.radius)/self.resolution).astype(int)
                                x0,x1=max(0,ix-30),min(len(axis),ix+31)
                                y0,y1=max(0,iy-30),min(len(axis),iy+31)
                                density_grid[y0:y1,x0:x1]+=np.exp(-((axis[None,x0:x1]-site.x)**2+(axis[y0:y1,None]-site.y)**2)/(2*15.**2))
                        food_density=density_grid[land]
                    weights=.08+1.1*np.exp(-np.maximum(0.,bank-half)/40.)+6.5*food_density
                self.habitat_weights[g]=weights/weights.sum()
        self.carcass_sink=None
        self.fire_exposure=None
        self.population_species=False
        self.agents=[]
        self.human_positions=()
        self.fire_positions=()
        for g in VISUAL_GUILDS:
            i=self.home[g]
            expected=float(model.animals[g,:,i].sum())*self.share[g]*RIPARIAN[g]
            count=min(self.limits[g],int(expected+self.rng.random()))
            points=self.water_points if g==5 else self.land_points
            if not len(points):
                continue
            for _ in range(count):
                available=model.animals[g,:,i]>=1.
                if not available.any():
                    break
                weights=model.animals[g,:,i]*available
                age=int(self.rng.choice(3,p=weights/weights.sum()))
                model.animals[g,age,i]-=1
                spec=SPECS[g]
                age_days=float(self.rng.uniform(0,(spec.juvenile_days,spec.adult_days,spec.old_days)[age]))+sum((spec.juvenile_days,spec.adult_days,spec.old_days)[:age])
                self._add(g,points[self.rng.choice(len(points),p=self.habitat_weights[g])],age_days)
        self.initial=self.counts()
        self.start_day()

    def _land_at(self,x,y):
        ix=int(round((x+self.radius)/self.resolution))
        iy=int(round((y+self.radius)/self.resolution))
        return 0<=ix<len(self.axis) and 0<=iy<len(self.axis) and bool(self.land[iy,ix])

    def plant_frame(self):
        stock=self.food_budget.get(0)
        if stock is None:
            return ()
        return tuple(float(stock[j,p.food]) for j,p in enumerate(self.food_sites))

    def enable_population_species(self):
        if self.population_species:
            return
        self.population_species=True
        for v in self.agents:
            if v["g"]==2:
                v["species"]="rabbit"
        local=[v for v in self.agents if v["g"]==4]
        rng=np.random.default_rng(self.model.seed^0x411B6A9)
        stock=self.model.animals[4,:,self.home[4]]
        for k,v in enumerate(local):
            v["species"]=HERBIVORES[k%len(HERBIVORES)]
        for k,species in enumerate(HERBIVORES):
            if k<len(local):
                local[k]["species"]=species
                continue
            available=stock*(stock>=1.)
            if available.sum()<1 or not len(self.land_points):
                break
            stage=int(rng.choice(3,p=available/available.sum()))
            stock[stage]-=1
            spec=self.specs[4]
            durations=(spec.juvenile_days,spec.adult_days,spec.old_days)
            age=sum(durations[:stage])+float(rng.uniform(0.,durations[stage]))
            point=self.land_points[rng.choice(len(self.land_points),p=self.habitat_weights[4])]
            self._add(4,point,age,species)
        self.initial=self.counts()
        self.plan=None
        self.time=self.end=0.
        self._plan()

    def mass(self,v):
        spec=self.specs[v["g"]]
        base=HERBIVORE_MASS.get(v.get("species"),spec.mass)
        age=v["age"]
        if not self.population_species:
            return spec.mass
        if age<spec.juvenile_days:
            return base*(.28+.72*age/spec.juvenile_days)
        return base

    def demand(self,v,kind):
        spec=self.specs[v["g"]]
        base=getattr(spec,kind)
        if self.population_species and v["g"]==4:
            return base*(self.mass(v)/spec.mass)**.75
        return base

    def _add(self,g,pos,age,species=None):
        if self.population_species and species is None:
            species=str(self.rng.choice(HERBIVORES)) if g==4 else "rabbit" if g==2 else ""

        self.agents.append({"id":self.next_id,"g":g,"pos":np.array(pos,float),"age":age,"species":species or "","range_center":np.array(pos,float),
            "sex":int(self.rng.integers(2)),"hunger":float(self.rng.uniform(.25,.68)),
            "thirst":float(self.rng.uniform(.1,.55)) if g!=5 else 0.,
            "fatigue":float(self.rng.uniform(.05,.4)),"health":1.,"food":None,"water":None,
            "fear":0.,"danger":None,"heading":float(self.rng.uniform(0,360)),"pregnant":0.,"action":"explore"})
        self.next_id+=1

    def counts(self):
        return np.bincount([a["g"] for a in self.agents],minlength=7).astype(float)

    def add_counts(self, counts):
        for a in self.agents:
            counts[a["g"],self.home[a["g"]]]+=1
        return counts

    def start_day(self):
        self.time=0.
        self.end=0.
        self.plan=None
        self.water_budget={}
        for g in (0,5):
            i=self.home[g]
            current=self.model.food[:,i].copy()
            if g not in self.food_budget:
                self.food_budget[g]=self.patch_weights[g]*current[None,:]*self.share[g]
            else:
                budget=self.food_budget[g]
                delta=(current-self.food_reference[g])*self.share[g]
                budget+=self.patch_weights[g]*np.maximum(delta,0.)[None,:]
                totals=budget.sum(axis=0)
                remaining=np.minimum(current,np.maximum(0.,totals+np.minimum(delta,0.)))
                ratio=np.divide(remaining,totals,out=np.zeros_like(totals),where=totals>0)
                budget*=ratio[None,:]
            self.food_reference[g]=current
        self.water_budget=self.model.surface_water[self.home[5]]*self.share[5]
        self._plan()

    def _valid(self, paths, aquatic):
        ix=np.rint((paths[...,0]+self.radius)/self.resolution).astype(int)
        iy=np.rint((paths[...,1]+self.radius)/self.resolution).astype(int)
        n=len(self.axis)
        inside=(ix>=0)&(ix<n)&(iy>=0)&(iy<n)
        if not inside.all():
            ix=np.clip(ix,0,n-1)
            iy=np.clip(iy,0,n-1)
        valid=inside.copy()
        for mask,terrain in ((aquatic,self.water),(~aquatic,self.land)):
            if mask.any():
                valid[mask]&=terrain[iy[mask],ix[mask]]
        return valid.all(axis=-1)

    def _choose_end(self,p,candidates,goals,aquatic):
        fractions=np.linspace(0,1,29)
        scores=np.linalg.norm(candidates-goals[:,None],axis=2)
        rows=np.arange(len(p))
        best=np.argmin(scores,axis=1)
        first=candidates[rows,best]
        paths=p[:,None,None]+(first-p)[:,None,None]*fractions[None,None,:,None]
        valid=self._valid(paths,aquatic)[:,0]
        other=~valid
        if other.any():
            origin=p[other,None,None]
            paths=origin+(candidates[other]-p[other,None])[:,:,None]*fractions[None,None,:,None]
            all_valid=self._valid(paths,aquatic[other])
            best[other]=np.argmin(scores[other]+np.where(all_valid,0.,1e8),axis=1)
        return candidates[rows,best]

    def _nearest_bank(self,position,sense):
        lo,hi=np.searchsorted(self.bank_y,(position[1]-sense,position[1]+sense))
        points=self.bank_points[lo:hi]
        if not len(points):
            return None
        distances=np.linalg.norm(points-position,axis=1)
        i=int(distances.argmin())
        return points[i] if distances[i]<sense else None

    def _plan(self):
        if not self.agents:
            self.plan=None
            self.end=DAY_SECONDS
            return
        a=self.agents
        g=np.array([v["g"] for v in a],int)
        p=np.array([v["pos"] for v in a])
        n=len(a)
        now=self.model.calendar_time(self.model.day+self.time/DAY_SECONDS)
        _,sun,_az,_hours=sun_state(now,float(self.model.latitude[self.model.start]))
        active=(sun>-8)|(np.isin(g,(2,6)))|(g==5)
        predators=np.flatnonzero(g==6)
        prey_groups={6:np.flatnonzero(np.isin(g,(0,2,3))),3:np.flatnonzero(g==0)}
        humans=np.asarray(self.human_positions,dtype=float).reshape(-1,2)
        fires=np.asarray(self.fire_positions,dtype=float).reshape(-1,2)
        food_options={}
        def closest(indices,position,sense,exclude_zero=False):
            if not len(indices):
                return None
            distances=np.linalg.norm(position-p[indices],axis=1)
            valid=(distances<sense)&((distances>0) if exclude_zero else True)
            if not valid.any():
                return None
            return int(indices[np.argmin(np.where(valid,distances,np.inf))])
        goals=p.copy()
        actions=[]
        chosen_food=np.full(n,-1,int)
        chosen_patch=np.full(n,-1,int)
        for j,v in enumerate(a):
            k=g[j]
            sense=SENSE[k]*(.5 if sun<-8 and k not in (2,5,6) else 1.)
            danger=closest(predators,p[j],sense) if k in (2,3,4,0) else None
            prey=closest(prey_groups[k],p[j],sense,True) if k in prey_groups and v["hunger"]>.34 else None
            human_dist=np.linalg.norm(humans-p[j],axis=1) if len(humans) and k in (2,3,4) else np.empty(0)
            fire_dist=np.linalg.norm(fires-p[j],axis=1) if len(fires) and k!=5 else np.empty(0)
            if len(fire_dist) and fire_dist.min()<18.:
                threat=fires[fire_dist.argmin()]
                away=p[j]-threat
                goals[j]=p[j]+away/max(1.,np.linalg.norm(away))*45.
                v["fear"]=1.
                v["danger"]=threat.copy()
                action="flee"
            elif len(human_dist) and human_dist.min()<(6. if k==2 else 9.):
                threat=humans[human_dist.argmin()]
                away=p[j]-threat
                goals[j]=p[j]+away/max(1.,np.linalg.norm(away))*35.
                v["fear"]=1.
                v["danger"]=threat.copy()
                action="flee"
            elif danger is not None:
                target=p[j]-p[danger]
                goals[j]=p[j]+target/max(1.,np.linalg.norm(target))*60
                v["fear"]=1.
                v["danger"]=p[danger].copy()
                action="flee"
            elif v["fear"]>.25 and v["danger"] is not None and np.linalg.norm(p[j]-v["danger"])<sense*.7:
                target=p[j]-v["danger"]
                goals[j]=p[j]+target/max(1.,np.linalg.norm(target))*40
                action="flee"
            elif k!=5 and v["thirst"]>(.80 if k==0 else .33):
                points=self.bank_points
                if len(points):
                    water_sense=max(sense,WATER_SENSE[k])
                    nearest=self._nearest_bank(p[j],water_sense)
                    if nearest is not None or v["water"] is not None:
                        goals[j]=nearest if nearest is not None else v["water"]
                        action="drink"
                    else:
                        action="explore"
                else:
                    action="explore"
            elif prey is not None:
                goals[j]=p[prey]
                action="hunt"
            elif v["hunger"]>.28 and DIETS[k]:
                if k not in food_options:
                    group=5 if k==5 else 0
                    stock=self.food_budget[group]
                    options=np.array(DIETS[k],int)
                    points=self.patches[group]
                    available=stock[:,options].sum(axis=1)>1e-12
                    food_options[k]=stock,options,points,available,self.patch_indexes[group]
                stock,options,points,available,index=food_options[k]
                if len(points):
                    ix=index.nearest(p[j],sense,available)
                    if ix<0 and v["food"] is not None:
                        remembered=int(np.argmin(np.linalg.norm(points-v["food"],axis=1)))
                        if available[remembered]:
                            ix=remembered
                        else:
                            v["food"]=None
                    if ix>=0:
                        goals[j]=points[ix]
                        chosen_patch[j]=ix
                        chosen_food[j]=int(options[np.argmax(stock[ix,options])])
                        action="forage"
                    else:
                        action="explore"
                else:
                    v["food"]=None
                    action="explore"
            elif v["fatigue"]>.76 or not active[j] or (v["hunger"]<.26 and self.rng.random()<.30):
                action="rest"
            else:
                action="explore"
            if action=="explore":
                angle=self.rng.uniform(0,2*np.pi)
                offset=np.array([np.cos(angle),np.sin(angle)])*self.rng.uniform(8,min(65.,HOME_RANGE[k]))
                home=v["range_center"]
                if v["food"] is not None and np.linalg.norm(v["food"]-home)>HOME_RANGE[k]:
                    v["range_center"]=home=home+.20*(v["food"]-home)
                extent=HOME_RANGE[k]*(1+min(2.,2.*max(0.,max(v["hunger"],v["thirst"])-.6)))
                if np.linalg.norm(p[j]-home)>extent:
                    goals[j]=home+offset*.35
                else:
                    goals[j]=p[j]+offset
                    delta=goals[j]-home
                    radius=np.linalg.norm(delta)
                    if radius>extent:
                        goals[j]=home+delta*(extent/radius)
            actions.append(action)
        vec=goals-p
        distance=np.linalg.norm(vec,axis=1)
        direction=np.arctan2(vec[:,1],vec[:,0])
        urgent=any(v["g"]==6 and action=="hunt" or action=="flee" for v,action in zip(a,actions))
        duration_step=min(60. if urgent else TICK,DAY_SECONDS-self.time)
        speed=SPEED[g]*np.where(np.array(actions)=="flee",2.5,1.)
        max_move=np.minimum(np.minimum(distance,np.where(g==5,35.,np.where(g==0,18.,55.))),speed*duration_step)
        max_move=np.maximum(0.,max_move)
        offsets=np.array([0.,.42,-.42,.85,-.85,1.5,-1.5,2.4,-2.4,np.pi])
        angles=direction[:,None]+offsets
        directions=np.stack((np.cos(angles),np.sin(angles)),axis=-1)
        candidates=np.concatenate((p[:,None]+directions*max_move[:,None,None],
                                  p[:,None]+directions*(max_move*.35)[:,None,None],p[:,None]),axis=1)
        end=self._choose_end(p,candidates,goals,g==5)
        end[np.array(actions)=="rest"]=p[np.array(actions)=="rest"]
        delta=end-p
        length=np.linalg.norm(delta,axis=1)
        moving=length>.05
        heading=np.where(moving,np.degrees(np.arctan2(-delta[:,0],delta[:,1])),[v["heading"] for v in a])
        duration=np.maximum(.01,length/speed)
        self.plan=(p,end,heading,actions,chosen_food,chosen_patch,duration)
        self.end=self.time+duration_step

    def _consume(self,v,food,patch):
        g=v["g"]
        group=5 if g==5 else 0
        i=self.home[g]
        if food<0:
            return
        need=self.demand(v,"intake")
        taken=min(need*v["hunger"],self.food_budget[group][patch,food],self.model.food[food,i])
        if taken<=0:
            v["food"]=None
            return
        self.food_budget[group][patch,food]-=taken
        self.model.food[food,i]-=taken
        self.food_reference[group][food]-=taken
        waste=9 if g==5 else 8
        self.model.food[waste,i]+=taken*.18
        self.food_reference[group][waste]+=taken*.18
        v["hunger"]=max(0.,v["hunger"]-taken/need)
        if g==0:
            hydration=min(self.model.surface_water[i],self.specs[g].water*taken/need)
            self.model.surface_water[i]-=hydration
            self.model.puddles[i]=max(0.,self.model.puddles[i]-hydration)
            v["thirst"]=max(0.,v["thirst"]-hydration/max(self.specs[g].water,1e-12))
        if v["food"] is None:
            self.events["learned_food"]+=1
        v["food"]=v["pos"].copy()
        self.events["fed"]+=1

    def _die(self,v,cause,carcass=True,remaining=None):
        g=v["g"]
        if cause not in self.model.deaths:
            self.model.deaths[cause]=np.zeros(len(self.specs))
        self.model.deaths[cause][g]+=1
        if carcass or remaining is not None:
            mass=self.mass(v)*.7 if remaining is None else remaining
            kept=bool(self.carcass_sink and g in (2,3,4,6) and self.carcass_sink(v,mass,cause))
            if not kept:
                self.model.food[9 if g==5 else 8,self.home[g]]+=mass
        self.events["death"]+=1

    def human_capture(self,identity,seconds,position,ability,random_value,can_reach):
        index=next((i for i,v in enumerate(self.agents) if v["id"]==identity and v["g"] in (2,3)),None)
        if index is None:
            return False
        animal=self.agents[index]
        location=animal["pos"]
        moving=False
        if self.plan is not None:
            start,end,heading,actions,food,patch,duration=self.plan
            fraction=float(np.clip((seconds-self.time)/duration[index],0.,1.))
            location=start[index]+(end[index]-start[index])*fraction
            moving=fraction<1. and np.linalg.norm(end[index]-start[index])>.05
        gap=float(np.linalg.norm(location-np.asarray(position)))
        chance=(.32 if animal["g"]==2 else .12)*ability*(.40 if moving else 1.)*(1.-.4*gap/1.5)
        if gap>1.5 or not can_reach(location) or random_value>=chance:
            return False
        animal["pos"]=np.asarray(location).copy()
        self._die(animal,"human_capture")
        self.agents.pop(index)
        if self.plan is not None:
            keep=np.arange(len(start))!=index
            self.plan=(start[keep],end[keep],heading[keep],[a for i,a in enumerate(actions) if i!=index],
                       food[keep],patch[keep],duration[keep]) if self.agents else None
        self.events["human_capture"]=self.events.get("human_capture",0)+1
        return True

    def _complete(self):
        if self.plan is None:
            return
        p,end,heading,actions,food,patch,duration=self.plan
        a=self.agents
        elapsed=(self.end-self.time)/DAY_SECONDS
        half=self.region.site.river_width_m/2
        for j,v in enumerate(a):
            g=v["g"]
            v["pos"]=end[j].copy()
            v["heading"]=float(heading[j])
            v["action"]=action=actions[j]
            v["age"]+=elapsed
            v["hunger"]+=elapsed
            v["thirst"]+=elapsed*(.25 if g==0 else 1.6) if g!=5 else 0.
            v["fatigue"]=float(np.clip(v["fatigue"]+elapsed*(1.9 if action!="rest" else -4.),0,1))
            v["fear"]=max(0.,v["fear"]-elapsed*3)
            self.events[action]+=1
            if action=="forage" and patch[j]>=0 and np.linalg.norm(self.patches[5 if g==5 else 0][patch[j]]-v["pos"])<3.:
                self._consume(v,int(food[j]),int(patch[j]))
            if action=="drink" and self.region.river_distance(*v["pos"])<half+5.5:
                i=self.home[5]
                need=self.demand(v,"water")
                taken=min(need*v["thirst"],self.water_budget,self.model.surface_water[i])
                if taken>0:
                    self.model.surface_water[i]-=taken
                    self.model.puddles[i]=max(0.,self.model.puddles[i]-taken)
                    self.water_budget-=taken
                    v["thirst"]=max(0.,v["thirst"]-taken/max(need,1e-12))
                    if v["water"] is None:
                        self.events["learned_water"]+=1
                    v["water"]=v["pos"].copy()
                    self.events["water_found"]+=1
        killed=set()
        pos=np.array([v["pos"] for v in a])
        for j,v in enumerate(a):
            if actions[j]!="hunt" or j in killed:
                continue
            eligible=(0,2,3) if v["g"]==6 else (0,)
            distances=np.linalg.norm(pos-v["pos"],axis=1)
            choices=[i for i,b in enumerate(a) if i not in killed and i!=j and b["g"] in eligible and distances[i]<2.5]
            if choices and self.rng.random()<.65:
                i=min(choices,key=lambda index:distances[index])
                prey=a[i]
                killed.add(i)
                bite=min(v["hunger"]*self.demand(v,"intake"),self.mass(prey)*.7)
                v["hunger"]=max(0.,v["hunger"]-bite/self.demand(v,"intake"))
                self._die(prey,"predation",False,remaining=max(0.,self.mass(prey)*.7-bite))
        survivors=[]
        for j,v in enumerate(a):
            if j in killed:
                continue
            g=v["g"]
            spec=self.specs[g]
            stress=max(0.,v["hunger"]-1.)*.3+max(0.,v["thirst"]-1.)*.65
            cold=max(0.,-float(self.model.temperature[self.home[g]])-6)/35
            v["health"]=float(np.clip(v["health"]+elapsed*(.10 if stress==0 else -stress)-elapsed*cold*.03,0.,1.))
            fire_damage=0.
            if g!=5 and getattr(self,"fire_exposure",None) and self.fire_positions:
                temperature=self.fire_exposure(*v["pos"])
                fire_damage=max(0.,temperature-65.)/120.*elapsed*DAY_SECONDS/900.
                v["health"]=max(0.,v["health"]-fire_damage)
            if v["health"]<=0:
                cause="fire" if fire_damage>0. and fire_damage>elapsed*(stress+cold*.03) else "thirst" if v["thirst"]>v["hunger"] else "hunger"
                self._die(v,cause)
            elif v["age"]>spec.juvenile_days+spec.adult_days+spec.old_days:
                self._die(v,"natural")
            else:
                survivors.append(v)
        self.agents=survivors

    def advance(self,seconds,*,return_frame=True):
        seconds=float(np.clip(seconds,0,DAY_SECONDS))
        while self.end<=seconds and self.time<DAY_SECONDS:
            self._complete()
            self.time=self.end
            if self.time>=DAY_SECONDS:
                self.plan=None
                break
            self._plan()
        return self.frame(seconds) if return_frame else None

    def finish_day(self):
        self.advance(DAY_SECONDS)
        counts=self.counts()
        for v in list(self.agents):
            g=v["g"]
            spec=self.specs[g]
            if v["pregnant"]>0:
                v["pregnant"]-=1
                if v["pregnant"]<=0 and counts[g]<self.limits[g] and v["health"]>.6:
                    self._add(g,v["pos"],0.,v.get("species") or None)
                    counts[g]+=1
                    self.model.births[g]+=1
                    self.events["birth"]+=1
            elif v["sex"]==0 and v["age"]>=spec.juvenile_days and v["health"]>.8 and v["hunger"]<.55 and v["thirst"]<.65:
                mate=any(b["g"]==g and b.get("species")==v.get("species") and b["sex"]==1 and b["age"]>=spec.juvenile_days and b["health"]>.7 and np.linalg.norm(b["pos"]-v["pos"])<SENSE[g] for b in self.agents)
                if mate and counts[g]<self.limits[g] and self.model.temperature[self.home[g]]>0 and self.rng.random()<min(.5,spec.offspring_per_adult_year/365*2):
                    v["pregnant"]=float(GESTATION[g])

    def exchange(self):
        counts=self.counts()
        for v in list(self.agents):
            g=v["g"]
            if np.max(np.abs(v["pos"]))>self.radius-18 and self.rng.random()<self.specs[g].move_per_week/7:
                spec=self.specs[g]
                age=0 if v["age"]<spec.juvenile_days else 1 if v["age"]<spec.juvenile_days+spec.adult_days else 2
                self.model.animals[g,age,self.home[g]]+=1
                self.agents=[b for b in self.agents if b is not v]
                self.events["emigration"]+=1
                counts[g]-=1
        for g in VISUAL_GUILDS:
            i=self.home[g]
            spec=self.specs[g]
            stock=self.model.animals[g,:,i]
            expected=stock.sum()*self.share[g]*RIPARIAN[g]
            rate=expected*spec.move_per_week/7.
            arrivals=min(max(0,self.limits[g]-int(counts[g])),int(self.rng.poisson(min(10.,rate))))
            points=self.boundaries[5 if g==5 else 0]
            if not len(points):
                continue
            for _ in range(arrivals):
                weights=stock*(stock>=1.)
                if weights.sum()<1:
                    break
                age=int(self.rng.choice(3,p=weights/weights.sum()))
                stock[age]-=1
                duration=(spec.juvenile_days,spec.adult_days,spec.old_days)
                age_days=sum(duration[:age])+float(self.rng.uniform(0,duration[age]))
                self._add(g,points[self.rng.integers(len(points))],age_days)
                self.events["immigration"]+=1

    def close_sightings(self,seconds,centers,radius=28.):
        if not self.agents:
            return tuple(() for _ in centers)
        if self.plan is None:
            xy=np.asarray([v["pos"] for v in self.agents])
            moving=np.zeros(len(self.agents),bool)
        else:
            p,end,heading,actions,food,patch,duration=self.plan
            f=np.clip((seconds-self.time)/duration,0.,1.)
            xy=p+(end-p)*f[:,None]
            moving=(np.linalg.norm(end-p,axis=1)>.05)&(f<1.)
        delta=xy[None,:,:]-np.asarray(centers,dtype=float).reshape(-1,1,2)
        near=np.sum(delta*delta,axis=2)<=radius*radius
        return tuple(tuple((self.agents[j]["id"],self.agents[j]["g"],float(xy[j,0]),
                            float(xy[j,1]),bool(moving[j])) for j in np.flatnonzero(row))
                     for row in near)

    def frame(self,seconds,*,guild=None):
        if self.plan is None:
            return tuple(WildlifeFrame(v["id"],v["g"],*map(float,v["pos"]),v["heading"],v["action"],v["hunger"],v["thirst"],v["health"],v["fatigue"],False,v["age"],v.get("species","")) for v in self.agents if guild is None or v["g"]==guild)
        p,end,heading,actions,food,patch,duration=self.plan
        f=np.clip((seconds-self.time)/duration,0.,1.)
        xy=p+(end-p)*f[:,None]
        moving=(np.linalg.norm(end-p,axis=1)>.05)&(f<1.)
        return tuple(WildlifeFrame(v["id"],v["g"],*map(float,xy[j]),float(heading[j]),actions[j],v["hunger"],v["thirst"],v["health"],v["fatigue"],bool(moving[j]),v["age"],v.get("species","")) for j,v in enumerate(self.agents) if guild is None or v["g"]==guild)

    def report(self):
        return {"initial":self.initial.tolist(),"living":self.counts().tolist(),"events":dict(self.events),"completed_local_seconds":self.time,
                "scope":"Riparian-weighted sample reserved from continental cohorts; flexible home ranges and water/food perception; exchange across boundary; guild-level biology",
                "food_sites":[{"x":p.x,"y":p.y,"food":p.food,"kg_dry":v} for p,v in zip(self.food_sites,self.plant_frame())],
                "agents":[{k:(v.tolist() if isinstance(v,np.ndarray) else v) for k,v in a.items()} for a in self.agents]}
