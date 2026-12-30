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
    cave_depth_m: float = 14.

    def as_dict(self):
        data=asdict(self)
        data["spawn_to_water_m"]=self.bank_distance_m-self.river_width_m/2
        data["cave_entrance_to_water_m"]=self.bank_distance_m+self.cave_mouth_m-self.river_width_m/2
        return data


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
    def __init__(self,world,site=None):
        self.site=site or select_habitat(world)
        if self.site is None:
            raise ValueError("No suitable mapped river bank for the starting habitat")
        self.axis_s=np.array(self.site.downstream)
        self.axis_n=np.array(self.site.shore)
        super().__init__(world,origin_km=self.site.origin_km,biome_index=self.site.cell)

    def coordinates_sn(self,x,y):
        return np.asarray(x)*self.axis_s[0]+np.asarray(y)*self.axis_s[1],np.asarray(x)*self.axis_n[0]+np.asarray(y)*self.axis_n[1]

    def xy(self,s,n):
        return np.asarray(s)*self.axis_s[0]+np.asarray(n)*self.axis_n[0],np.asarray(s)*self.axis_s[1]+np.asarray(n)*self.axis_n[1]

    def river_center(self,s):
        return -self.site.bank_distance_m+4*np.sin(np.asarray(s)/61.)+1.6*np.sin(np.asarray(s)/22.)

    def water_level(self,s):
        return self.site.river_elevation_m-self.origin_elevation+self.site.river_slope*np.asarray(s)

    def river_distance(self,x,y):
        s,n=self.coordinates_sn(x,y)
        return np.abs(n-self.river_center(s))

    def cave_width(self,n):
        return 3.4-.9*_smooth((np.asarray(n)-17.)/7.)

    def cave_height(self,n):
        return 3.45-.85*_smooth((np.asarray(n)-18.)/6.)

    def cave_footprint(self,x,y):
        s,n=self.coordinates_sn(x,y)
        return (np.abs(s)<6.8)&(n>=self.site.cave_mouth_m)&(n<=self.site.cave_mouth_m+self.site.cave_depth_m+3.)

    def cave_walkable(self,x,y):
        s,n=self.coordinates_sn(x,y)
        width=self.cave_width(n)
        ratio=(np.abs(s)+BODY_RADIUS)/width
        roof=self.cave_height(n)*np.sqrt(np.maximum(0.,1-ratio*ratio))
        return (n<=self.site.cave_mouth_m+self.site.cave_depth_m-.65)&(ratio<1)&(roof>=BODY_HEIGHT+.20)

    def elevation(self,x,y):
        base=super().elevation(x,y)
        s,n=self.coordinates_sn(x,y)
        water=self.water_level(s)
        distance=np.abs(n-self.river_center(s))
        edge=distance-self.site.river_width_m/2
        channel=water+np.where(edge<=0.,-2.4*_smooth(-edge/5.),3.2*_smooth(edge/13.))
        terrace=water+3.2+.22*_noise(s/14.,n/14.,self.seed+991)
        weight=(1-_smooth((np.abs(s)-240.)/110.))*(1-_smooth((distance-120.)/130.))
        profile=np.where(edge<13.,channel,terrace)
        blended=base*(1-weight)+profile*weight
        flat=1-_smooth((np.hypot(s,n-10.)-27.)/11.)
        return blended*(1-flat)+(self.water_level(0.)+3.3)*flat

    def surface_mask(self,x,y):
        return (self.river_distance(x,y)>self.site.river_width_m/2+.5)&~self.cave_footprint(x,y)

    def dry(self,x,y):
        return super().dry(x,y) and float(self.river_distance(x,y))>self.site.river_width_m/2+BODY_RADIUS

    def _obstacles(self):
        return tuple(obj for obj in super()._obstacles() if
                     bool(self.surface_mask(obj.x,obj.y)) and
                     not (abs(float(self.coordinates_sn(obj.x,obj.y)[0]))<10 and -6<float(self.coordinates_sn(obj.x,obj.y)[1])<31))

    def can_stand(self,x,y):
        if not super().can_stand(x,y):
            return False
        return not bool(self.cave_footprint(x,y)) or bool(self.cave_walkable(x,y))

    def grid(self,radius,step):
        vertices,colors=super().grid(radius,step)
        x,y=vertices[:,:,0],vertices[:,:,1]
        distance=self.river_distance(x,y)
        edge=distance-self.site.river_width_m/2
        sediment=(edge<5.)&(np.abs(x)<self.radius+5)&(np.abs(y)<self.radius+5)
        colors[sediment]=colors[sediment]*.18+np.array((.43,.37,.27))*.82
        cave=self.cave_footprint(x,y)
        _,depth=self.coordinates_sn(x,y)
        shade=1.-.72*_smooth((depth-self.site.cave_mouth_m)/9.)
        colors[cave]=(np.array((.37,.30,.23))*shade[cave,None]).astype(np.float32)
        return vertices,colors


def starting_region(world):
    site=select_habitat(world)
    return HabitatRegion(world,site) if site else LocalRegion(world)
