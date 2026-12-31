from dataclasses import dataclass, asdict
import numpy as np
from .terrain import Terrain, _smooth, _noise
from .inhabitant import LocalRegion, BODY_RADIUS, BODY_HEIGHT


@dataclass(frozen=True)
class HabitatSite:
    river_cell: int
    downstream_cell: int
    cell: int
    origin_km: tuple
    river_km: tuple
    downstream: tuple
    shore: tuple
    river_width_m: float
    river_elevation_m: float
    river_slope: float
    bank_distance_m: float
    cave_mouth_m: float = 10.
    cave_depth_m: float = 32.

    def as_dict(self):
        data=asdict(self)
        data["spawn_to_water_m"]=self.bank_distance_m-self.river_width_m/2
        data["cave_entrance_to_water_m"]=self.bank_distance_m+self.cave_mouth_m-self.river_width_m/2
        return data


@dataclass(frozen=True)
class FoodSite:
    x: float
    y: float
    food: int
    radius: float
    seed: int


def select_habitat(world):
    if not all(k in world for k in ("elevation","water_surface","downstream","river","flow")):
        return None
    t=Terrain(world)
    start=world["meta"]["start"]
    reference=np.array(t.coordinates(start%t.w,start//t.w),float)
    candidates=[]
    for i,r in enumerate(world["river"]):
        if not r:
            continue
        j=world["downstream"][i]
        if j<0 or world["biome"][i]<2 or world["biome"][j]<2:
            continue
        if world["biome"][i] not in (2,3,4,6) or world["fertility"][i]<20:
            continue
        a=np.array(t.coordinates(i%t.w,i//t.w),float)
        b=np.array(t.coordinates(j%t.w,j//t.w),float)
        delta=b-a
        length=np.linalg.norm(delta)
        if length<.6:
            continue
        direction=delta/length
        slope=(world["elevation"][j]-world["elevation"][i])/(length*1000)
        if slope>.001 or slope<-.035:
            continue
        fraction=float(np.clip((reference-a)@delta/(length*length),.16,.84))
        center=a+fraction*delta
        normal=np.array((-direction[1],direction[0]))
        if (reference-center)@normal<0:
            normal=-normal
        width=float(np.clip(4*np.sqrt(world["flow"][i]),4,100))
        distance=width/2+57.
        for shore in (normal,-normal):
            origin=center+shore*distance/1000
            if np.any(np.abs(origin)+.35>np.asarray(t.extent_km)/2):
                continue
            offsets=np.array([[0,0],[.26,.26],[-.26,.26],[-.26,-.26],[.26,-.26]])
            if any(t.cell_index(*(origin+p))<0 or world["biome"][t.cell_index(*(origin+p))]<2 for p in offsets):
                continue
            cell=t.cell_index(*origin)
            river_elev=float(world["elevation"][i]+fraction*(world["elevation"][j]-world["elevation"][i]))
            site=HabitatSite(i,j,cell,tuple(map(float,origin)),tuple(map(float,center)),tuple(map(float,direction)),tuple(map(float,shore)),width,river_elev,float(slope),distance)
            candidates.append((float(np.linalg.norm(origin-reference)),i,site))
            break
    return min(candidates,key=lambda x:(x[0],x[1]))[2] if candidates else None


class HabitatRegion(LocalRegion):
    def __init__(self,world,site=None,habitat_radius=256.):
        self.site=site or select_habitat(world)
        if self.site is None:
            raise ValueError("No suitable mapped river bank for the starting habitat")
        self.axis_s=np.array(self.site.downstream)
        self.axis_n=np.array(self.site.shore)
        self._river_course(world)
        super().__init__(world,origin_km=self.site.origin_km,biome_index=self.site.cell,habitat_radius=habitat_radius)
        self.food_sites=self._food_sites()

    def coordinates_sn(self,x,y):
        return np.asarray(x)*self.axis_s[0]+np.asarray(y)*self.axis_s[1],np.asarray(x)*self.axis_n[0]+np.asarray(y)*self.axis_n[1]

    def xy(self,s,n):
        return np.asarray(s)*self.axis_s[0]+np.asarray(n)*self.axis_n[0],np.asarray(s)*self.axis_s[1]+np.asarray(n)*self.axis_n[1]

    def _river_course(self,world):
        t=Terrain(world)
        a,b=self.site.river_cell,self.site.downstream_cell
        downstream=np.asarray(world["downstream"])
        rivers=np.asarray(world["river"],bool)
        flow=np.asarray(world["flow"],float)
        upstream={}
        for i in np.flatnonzero(rivers):
            j=int(downstream[i])
            if j>=0 and (j not in upstream or flow[i]>flow[upstream[j]]):
                upstream[j]=int(i)
        def point(i):
            x,y=t.coordinates(i%t.w,i//t.w)
            xy=(np.array((x,y))-self.site.origin_km)*1000.
            return float(xy@self.axis_s),float(xy@self.axis_n),float(world["elevation"][i])
        before=[a]
        after=[b]
        seen={a,b}
        for _ in range(12):
            i=upstream.get(before[-1],-1)
            if i<0 or i in seen or point(i)[0]>=point(before[-1])[0]-10.:
                break
            before.append(i)
            seen.add(i)
            if point(i)[0]<-16000:
                break
        for _ in range(12):
            i=int(downstream[after[-1]])
            if i<0 or i in seen or point(i)[0]<=point(after[-1])[0]+10.:
                break
            after.append(i)
            seen.add(i)
            if point(i)[0]>16000 or not rivers[i]:
                break
        indices=before[::-1]+after
        course=np.asarray([point(i) for i in indices])
        course[:,2]=np.minimum.accumulate(course[:,2])
        self.river_cells=tuple(indices)
        self.river_stations=course[:,0]
        self.river_cross=course[:,1]
        self.river_heights=course[:,2]
        self.river_extent=(float(course[0,0]),float(course[-1,0]))

    def river_center(self,s):
        s=np.asarray(s)
        mapped=np.interp(s,self.river_stations,self.river_cross)
        near=4*np.sin(s/61.)+1.6*np.sin(s/22.)
        far=22*np.sin(s/240.)+11*np.sin(s/111.)
        mix=_smooth((np.abs(s)-350.)/650.)
        return mapped+near*(1-mix)+far*mix

    def river_active(self,s):
        return (np.asarray(s)>=self.river_extent[0])&(np.asarray(s)<=self.river_extent[1])

    def water_level(self,s):
        return np.interp(s,self.river_stations,self.river_heights)-self.origin_elevation

    def river_distance(self,x,y):
        s,n=self.coordinates_sn(x,y)
        return np.where(self.river_active(s),np.abs(n-self.river_center(s)),np.inf)

    def cave_axis(self,n):
        return 2.8*_smooth((np.asarray(n)-self.site.cave_mouth_m-4.)/13.)

    def cave_width(self,n):
        d=np.asarray(n)-self.site.cave_mouth_m
        return 2.8+2.6*_smooth((d-4.)/10.)-1.6*_smooth((d-25.)/7.)

    def cave_height(self,n):
        d=np.asarray(n)-self.site.cave_mouth_m
        return 3.9+1.7*_smooth((d-5.)/12.)-.9*_smooth((d-25.)/7.)

    def cave_outer_width(self,n):
        return self.cave_width(n)+3.8+0.65*np.sin((np.asarray(n)-10.)*.24)

    def cave_outer_height(self,n):
        return self.cave_height(n)+4.8+.55*np.sin((np.asarray(n)-10.)*.21)

    def cave_footprint(self,x,y):
        s,n=self.coordinates_sn(x,y)
        return (np.abs(s-self.cave_axis(n))<self.cave_outer_width(n)+1.)&(n>=self.site.cave_mouth_m)&(n<=self.site.cave_mouth_m+self.site.cave_depth_m+4.)

    def cave_walkable(self,x,y):
        s,n=self.coordinates_sn(x,y)
        width=self.cave_width(n)
        ratio=(np.abs(s-self.cave_axis(n))+BODY_RADIUS)/width
        roof=self.cave_height(n)*np.sqrt(np.maximum(0.,1-ratio*ratio))
        return (n>=self.site.cave_mouth_m)&(n<=self.site.cave_mouth_m+self.site.cave_depth_m-.8)&(ratio<1)&(roof>=BODY_HEIGHT+.25)

    def elevation(self,x,y):
        base=super().elevation(x,y)
        s,n=self.coordinates_sn(x,y)
        water=self.water_level(s)
        distance=self.river_distance(x,y)
        edge=distance-self.site.river_width_m/2
        channel=water+np.where(edge<=0.,-2.4*_smooth(-edge/5.),3.2*_smooth(edge/13.))
        terrace=water+3.2+.65*(_noise(s/32.,n/18.,self.seed+991)-.5)
        weight=1-_smooth((distance-120.)/130.)
        profile=np.where(edge<13.,channel,terrace)
        blended=base*(1-weight)+profile*weight
        center=self.site.cave_mouth_m+self.site.cave_depth_m*.45
        flat=1-_smooth((np.hypot((s-self.cave_axis(n))*1.2,n-center)-28.)/13.)
        flat*=self.river_distance(x,y)>self.site.river_width_m/2+8.
        floor=self.water_level(0.)+3.6+.018*np.clip(n-self.site.cave_mouth_m,0.,self.site.cave_depth_m)
        return blended*(1-flat)+floor*flat

    def _food_sites(self):
        rng=np.random.default_rng(self.seed+18263)
        r=self.radius-8.
        if r<12.:
            return ()
        axis=np.arange(-r,r+1,2.)
        x,y=np.meshgrid(axis,axis)
        s,n=self.coordinates_sn(x,y)
        edge=self.river_distance(x,y)-self.site.river_width_m/2
        valid=(edge>6.)&~self.cave_footprint(x,y)&(self.sample(x,y)[1]>1)
        valid&=~((abs(s)<10.)&(n<self.site.cave_mouth_m+4.)&(n>-10.))
        for obj in self.obstacles:
            lo=np.maximum(0,np.floor((np.array([obj.x,obj.y])-obj.radius-3+r)/2).astype(int))
            hi=np.minimum(len(axis),np.ceil((np.array([obj.x,obj.y])+obj.radius+3+r)/2).astype(int)+1)
            xs,ys=np.meshgrid(axis[lo[0]:hi[0]],axis[lo[1]:hi[1]])
            valid[lo[1]:hi[1],lo[0]:hi[0]]&=(xs-obj.x)**2+(ys-obj.y)**2>(obj.radius+3.)**2
        pts=np.column_stack((x[valid],y[valid]))
        if not len(pts):
            return ()
        dist=np.linalg.norm(pts,axis=1)
        river=self.river_distance(*pts.T)-self.site.river_width_m/2
        weights=.20+2.8*np.exp(-river/55.)+2.4*np.exp(-dist/80.)
        sites=[]
        if self.radius>256.:
            target=round(112*(self.radius/256.)**2)
            order=np.argsort(rng.exponential(size=len(pts))/weights)
            occupied=set()
            for idx in order:
                px,py=pts[idx]
                ix,iy=int(round(px/2)),int(round(py/2))
                if any((ix+dx,iy+dy) in occupied for dx in range(-2,3) for dy in range(-2,3) if dx*dx+dy*dy<=7):
                    continue
                occupied.add((ix,iy))
                food=(2,4,3,1,2,4,2,3)[len(sites)%8]
                radius=float(rng.uniform(.65,1.35) if food!=4 else rng.uniform(.45,.95))
                sites.append(FoodSite(float(px),float(py),food,radius,int(rng.integers(0,2**30))))
                if len(sites)>=target:
                    break
            return tuple(sites)
        available=np.ones(len(pts),bool)
        for k in range(min(112,len(pts))):
            w=weights*available
            preferred=(dist<60.) if k<16 else (dist<110.) if k<32 else np.ones(len(pts),bool)
            if np.any(available&preferred):
                w*=preferred
            if w.sum()<=0:
                break
            idx=int(rng.choice(len(pts),p=w/w.sum()))
            px,py=pts[idx]
            food=(2,4,3,1,2,4,2,3)[k%8]
            radius=float(rng.uniform(.65,1.35) if food!=4 else rng.uniform(.45,.95))
            sites.append(FoodSite(float(px),float(py),food,radius,int(rng.integers(0,2**30))))
            available&=(pts[:,0]-px)**2+(pts[:,1]-py)**2>5.5**2
        return tuple(sites)

    def surface_mask(self,x,y):
        return (self.river_distance(x,y)>self.site.river_width_m/2+.5)&~self.cave_footprint(x,y)

    def dry(self,x,y):
        return super().dry(x,y) and float(self.river_distance(x,y))>self.site.river_width_m/2+BODY_RADIUS

    def _obstacles(self):
        return tuple(obj for obj in super()._obstacles() if
                     bool(self.surface_mask(obj.x,obj.y)) and
                     not (abs(float(self.coordinates_sn(obj.x,obj.y)[0]))<12 and -6<float(self.coordinates_sn(obj.x,obj.y)[1])<self.site.cave_mouth_m+self.site.cave_depth_m+5))

    def can_stand(self,x,y):
        if not super().can_stand(x,y):
            return False
        return not bool(self.cave_footprint(x,y)) or bool(self.cave_walkable(x,y))

    def grid(self,radius,step):
        vertices,colors=super().grid(radius,step)
        x,y=vertices[:,:,0],vertices[:,:,1]
        distance=self.river_distance(x,y)
        edge=distance-self.site.river_width_m/2
        sediment=edge<5.
        colors[sediment]=colors[sediment]*.18+np.array((.43,.37,.27))*.82
        cave=self.cave_footprint(x,y)
        _,depth=self.coordinates_sn(x,y)
        shade=1.-.72*_smooth((depth-self.site.cave_mouth_m)/9.)
        colors[cave]=(np.array((.37,.30,.23))*shade[cave,None]).astype(np.float32)
        return vertices,colors


def starting_region(world):
    site=select_habitat(world)
    return HabitatRegion(world,site) if site else LocalRegion(world)
