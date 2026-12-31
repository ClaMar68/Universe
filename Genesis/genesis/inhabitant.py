from dataclasses import dataclass
from math import cos, sin, radians, degrees, atan2, hypot, ceil
import numpy as np

from .humans import HumanMesh, ASSET_DIR
from .terrain import Terrain, _noise, _smooth, BIOME_COLORS


BODY_HEIGHT = 1.78
BODY_RADIUS = .29
EVA_HEIGHT = 1.63
EVA_RADIUS = .25
WALK_SPEED = 1.45
RUN_SPEED = 3.2
LOCAL_STEP = 2.


def eye_start(mesh):
    pupils = np.isclose(mesh.colors[:,:3],(.025,.019,.016),atol=.00001).all(axis=1)
    indices = np.flatnonzero(pupils & (mesh.vertices[:,1]>1.4))
    if not len(indices):
        raise ValueError('Eye geometry not found in the human asset')
    return int(indices[0])


def world_human(name):
    if name not in ('adam','eva'):
        raise ValueError('Unknown world inhabitant')
    with np.load(ASSET_DIR/f'world_{name}.npz',allow_pickle=False) as data:
        mesh=HumanMesh(*(data[key].copy() for key in ('vertices','triangles','colors','weights','joints')))
    mesh.validate()
    return mesh


def archaic_adam():
    return world_human('adam')


def archaic_eva():
    return world_human('eva')


@dataclass(frozen=True)
class Obstacle:
    x: float
    y: float
    z: float
    radius: float
    height: float
    kind: str
    seed: int


class LocalRegion:
    def __init__(self,world,origin_km=None,biome_index=None,habitat_radius=256.):
        self.terrain = Terrain(world)
        t = self.terrain
        self.world = world
        self.seed = t.seed
        index = world['meta']['start'] if biome_index is None else biome_index
        self.origin_km = tuple(map(float,t.coordinates(index%t.w,index//t.w))) if origin_km is None else tuple(origin_km)
        self.origin_elevation = float(t.height_at(*self.origin_km))
        self.gravity = float(world['meta']['gravity'])
        ex,ey = t.extent_km
        margin = min(ex/2-abs(self.origin_km[0]),ey/2-abs(self.origin_km[1]))*1000.
        if margin<32.:
            raise ValueError('Start region is too close to the mapped continent boundary for a walking area')
        self.radius = min(float(habitat_radius),2.**int(np.floor(np.log2(margin*.5))))
        self.far_radius = min(8192.,margin)
        axis = np.arange(-self.radius,self.radius+LOCAL_STEP/2,LOCAL_STEP)
        self.axis = axis
        x,y = np.meshgrid(axis,axis)
        self.heights = self.elevation(x,y)
        self.biome = int(world['biome'][index])
        self.obstacles = self._obstacles()
        self._spatial = {}
        for obj in self.obstacles:
            key = (int(np.floor(obj.x/8.)),int(np.floor(obj.y/8.)))
            self._spatial.setdefault(key,[]).append(obj)

    def global_xy(self,x,y):
        return self.origin_km[0]+np.asarray(x)/1000.,self.origin_km[1]+np.asarray(y)/1000.

    def sample(self,x,y):
        t = self.terrain
        gx,gy = t.clamp_grid(*t.grid(*self.global_xy(x,y)))
        ix = np.clip(np.floor(gx+.5).astype(int),0,t.w-1)
        iy = np.clip(np.floor(gy+.5).astype(int),0,t.h-1)
        biome = t.biome[iy,ix]
        height = t.height_m(gx,gy)
        lake = np.where(np.isfinite(t.water[iy,ix]),t.water[iy,ix],height)
        return np.where(biome==0,0.,np.where(biome==1,np.maximum(height,lake),height)),biome

    def elevation(self,x,y):
        x,y = np.asarray(x,dtype=float),np.asarray(y,dtype=float)
        base,biome = self.sample(x,y)
        fade = _smooth((self.radius-np.maximum(np.abs(x),np.abs(y)))/32.)
        fine = 1.05*(_noise(x/16.,y/16.,self.seed+920)-.5)+.19*(_noise(x/2.5,y/2.5,self.seed+921)-.5)
        return base-self.origin_elevation+np.where(biome>1,fade*fine,0.)

    def ground(self,x,y):
        fx,fy = np.clip((np.asarray(x)+self.radius)/LOCAL_STEP,0,len(self.axis)-1),np.clip((np.asarray(y)+self.radius)/LOCAL_STEP,0,len(self.axis)-1)
        i,j = np.minimum(np.floor(fx).astype(int),len(self.axis)-2),np.minimum(np.floor(fy).astype(int),len(self.axis)-2)
        u,v = fx-i,fy-j
        a,b,c,d = self.heights[j,i],self.heights[j,i+1],self.heights[j+1,i],self.heights[j+1,i+1]
        return np.where(u+v<=1.,a+u*(b-a)+v*(c-a),d+(1.-u)*(c-d)+(1.-v)*(b-d))

    def dry(self,x,y):
        _,biome = self.sample(x,y)
        return bool(biome>1)

    def _obstacles(self):
        rng = np.random.default_rng(self.seed+119)
        out=[]
        density = {2:.18,3:.57,4:.32,6:.24}.get(self.biome,.025)
        for y in np.arange(-self.radius+5,self.radius-5,12.):
            for x in np.arange(-self.radius+5,self.radius-5,12.):
                px,py = x+rng.uniform(-4,4),y+rng.uniform(-4,4)
                roll = rng.random()
                if hypot(px,py)<5.5 or not self.dry(px,py):
                    continue
                patch = float(_noise(px/42.,py/42.,self.seed+281))
                density_here = min(.91,density*(.38+1.35*patch))
                if roll<density_here:
                    radius,height,kind = rng.uniform(.15,.43),rng.uniform(5.5,12.5),'tree'
                elif roll<density_here+.04:
                    radius,height,kind = rng.uniform(.26,.9),rng.uniform(.24,.85),'rock'
                else:
                    continue
                out.append(Obstacle(float(px),float(py),float(self.ground(px,py)),float(radius),float(height),kind,int(rng.integers(0,2**30))))
        return tuple(out)

    def can_stand(self,x,y):
        boundary=self.radius-BODY_RADIUS-.05
        if max(abs(x),abs(y))>boundary or not self.dry(x,y):
            return False
        ix,iy = int(np.floor(x/8.)),int(np.floor(y/8.))
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                for obj in self._spatial.get((ix+dx,iy+dy),()):
                    if hypot(x-obj.x,y-obj.y)<obj.radius+BODY_RADIUS:
                        return False
        return True

    def grid(self,radius,step):
        axis = np.linspace(-radius,radius,int(round(2*radius/step))+1)
        x,y = np.meshgrid(axis,axis)
        h = self.heights if radius==self.radius and step==LOCAL_STEP else self.elevation(x,y)
        _,biome = self.sample(x,y)
        grass = BIOME_COLORS[biome].copy()
        grass[biome==3] = (.32,.39,.19)
        grass[biome==2] = (.39,.45,.24)
        variation = .70+.44*_noise(x/4.,y/4.,self.seed+77)
        slope_y,slope_x = np.gradient(h,axis,axis)
        shade = np.clip(.92+.36*(-slope_x*.65+slope_y*.45),.60,1.20)
        colors = np.clip(grass*variation[...,None]*shade[...,None],0.,1.)
        return np.stack((x,y,h),-1).astype(np.float32),colors.astype(np.float32)


@dataclass(frozen=True)
class StationaryPerson:
    x: float
    y: float
    z: float
    heading: float
    radius: float = EVA_RADIUS
    height: float = EVA_HEIGHT

    @property
    def feet(self):
        return self.x,self.y,self.z


def place_eva(region):
    for distance in (3.3,2.7,2.1):
        for angle in (0.,45.,-45.,90.,-90.,135.,-135.,180.):
            x,y=-distance*sin(radians(angle)),distance*cos(radians(angle))
            if region.can_stand(x,y):
                heading=degrees(atan2(x,-y))%360.
                return StationaryPerson(x,y,float(region.ground(x,y)),heading)
    raise ValueError('No suitable standing place for Eva near the start')


@dataclass
class ManualPerson:
    region: LocalRegion
    x: float = 0.
    y: float = 0.
    heading: float = 0.
    pitch: float = -5.
    distance: float = 0.
    speed: float = 0.
    companion: StationaryPerson | None = None

    @property
    def feet(self):
        return self.x,self.y,float(self.region.ground(self.x,self.y))

    def look(self,yaw,pitch):
        self.heading = (self.heading+yaw)%360.
        self.pitch = max(-88.,min(85.,self.pitch+pitch))

    def move(self,forward,lateral,dt,running=False):
        if not np.isfinite(dt) or dt<0.:
            raise ValueError('Invalid movement time')
        dt = min(dt,.25)
        if not dt or not (forward or lateral):
            self.speed=0.
            return
        length = max(1.,hypot(forward,lateral))
        heading = radians(self.heading)
        speed = RUN_SPEED if running else WALK_SPEED
        vx = speed*(lateral*cos(heading)-forward*sin(heading))/length
        vy = speed*(forward*cos(heading)+lateral*sin(heading))/length
        n = max(1,ceil(dt/.04))
        dx,dy = vx*dt/n,vy*dt/n
        travelled = 0.
        for _ in range(n):
            a,b = self.x,self.y
            for u,v in ((dx,dy),(dx,0.),(0.,dy)):
                x,y = a+u,b+v
                if not (u or v):
                    continue
                if not self.region.can_stand(x,y):
                    continue
                if self.companion is not None and hypot(x-self.companion.x,y-self.companion.y)<BODY_RADIUS+self.companion.radius:
                    continue
                if abs(float(self.region.ground(x,y))-float(self.region.ground(a,b)))>.75*hypot(u,v)+.006:
                    continue
                self.x,self.y=x,y
                travelled+=hypot(u,v)
                break
        self.distance+=travelled
        self.speed=travelled/dt
