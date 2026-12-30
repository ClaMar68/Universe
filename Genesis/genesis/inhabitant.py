from dataclasses import dataclass
from math import cos, sin, radians, hypot, ceil
import numpy as np

from .humans import HumanMesh
from .terrain import Terrain, _noise, _smooth, BIOME_COLORS


BODY_HEIGHT = 1.78
BODY_RADIUS = .29
WALK_SPEED = 1.45
RUN_SPEED = 3.2
LOCAL_STEP = 2.


def eye_start(mesh):
    pupils = np.isclose(mesh.colors[:,:3],(.025,.019,.016),atol=.00001).all(axis=1)
    indices = np.flatnonzero(pupils & (mesh.vertices[:,1]>1.4))
    if not len(indices):
        raise ValueError('Eye geometry not found in the human asset')
    return int(indices[0])


def archaic_adam():
    source = HumanMesh.load('adam')
    v = source.vertices.copy()
    c = source.colors.copy()
    j = source.joints.copy()
    x, y, z = v.T.copy()
    eye_index = eye_start(source)
    eyes = v[eye_index:].copy()
    eye_y = float(eyes[:, 1].mean())
    eye_x = float(np.abs(eyes[:, 0]).mean())
    eye_z = float(eyes[:, 2].mean())
    head = _smooth((y-eye_y+.16)/.06)
    brow = np.exp(-((np.abs(x)-eye_x)/.034)**4-((y-eye_y-.022)/.014)**2-((z-eye_z-.008)/.045)**2)
    crown = _smooth((y-eye_y-.035)/.075)
    jaw = np.exp(-((y-eye_y+.085)/.052)**2-((z-eye_z+.025)/.07)**2)
    nose = np.exp(-((y-eye_y+.023)/.035)**2-((z-eye_z-.020)/.037)**2-((x)/.032)**4)
    v[:, 0] += x*(.055*head+.12*jaw+.17*nose)
    v[:, 1] -= .015*crown
    v[:, 2] += .010*brow-.010*crown+.006*jaw
    v[eye_index:] = eyes
    eye_pupil = c[eye_index:, :3].max(axis=1)<.5
    eye_iris = eye_pupil & (c[eye_index:, :3].max(axis=1)>.05)
    c[eye_index:, :3][eye_iris] = (.23,.13,.075)
    skin_end = int(np.flatnonzero(c[:eye_index,0]<c[:eye_index,1])[0])
    skin_rgb = np.asarray((.46,.295,.19))
    shade = .94+.06*np.sin(x*45.+y*49.+z*28.)**2
    c[:skin_end,:3] *= np.asarray((.68,.64,.57))
    tights = (np.arange(len(v))>=skin_end)&(np.arange(len(v))<eye_index)
    shorts = tights & (y>.70)&(y<1.035)
    c[tights & ~shorts,:3] = skin_rgb*shade[tights & ~shorts,None]
    c[shorts,:3] = np.asarray((.31,.25,.19))*shade[shorts,None]
    faces = source.triangles
    helper_faces = tights[faces].all(axis=1)
    center = source.vertices[faces].mean(axis=1)
    overlaps = helper_faces & ((np.abs(center[:,0])>.465)|(center[:,1]>eye_y-.147))
    mesh = HumanMesh(v,faces[~overlaps].copy(),c,source.weights.copy(),j)
    scale = BODY_HEIGHT / float(np.ptp(mesh.pose()[:,2]))
    mesh.vertices *= scale
    mesh.joints *= scale
    mesh.validate()
    return mesh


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
    def __init__(self,world):
        self.terrain = Terrain(world)
        t = self.terrain
        self.world = world
        self.seed = t.seed
        index = world['meta']['start']
        self.origin_km = tuple(map(float,t.coordinates(index%t.w,index//t.w)))
        self.origin_elevation = float(t.height_at(*self.origin_km))
        self.gravity = float(world['meta']['gravity'])
        ex,ey = t.extent_km
        margin = min(ex/2-abs(self.origin_km[0]),ey/2-abs(self.origin_km[1]))*1000.
        if margin<32.:
            raise ValueError('Start region is too close to the mapped continent boundary for a walking area')
        self.radius = 2.**int(np.floor(np.log2(min(256.,margin*.5))))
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


@dataclass
class ManualPerson:
    region: LocalRegion
    x: float = 0.
    y: float = 0.
    heading: float = 0.
    pitch: float = -5.
    distance: float = 0.
    speed: float = 0.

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
                if abs(float(self.region.ground(x,y))-float(self.region.ground(a,b)))>.75*hypot(u,v)+.006:
                    continue
                self.x,self.y=x,y
                travelled+=hypot(u,v)
                break
        self.distance+=travelled
        self.speed=travelled/dt
