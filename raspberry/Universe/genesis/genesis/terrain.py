from dataclasses import dataclass
import math
import numpy as np

CHUNK_CELLS = 8
BIOME_COLORS = np.asarray([
    (.14,.27,.31),(.26,.43,.48),(.34,.45,.22),(.17,.30,.15),
    (.29,.35,.19),(.52,.46,.30),(.25,.39,.25),(.44,.45,.39),
    (.87,.90,.91),(.48,.43,.36),
],dtype=np.float64)


def _smooth(value):
    t = np.clip(value,0.,1.)
    return t*t*(3.-2.*t)


def _hash(x,y,seed):
    x,y = np.asarray(x,dtype=np.int64),np.asarray(y,dtype=np.int64)
    n = (x*374761393+y*668265263+int(seed)*2246822519)&0xffffffff
    n = ((n^(n>>13))*1274126177)&0xffffffff
    return ((n^(n>>16))&0xffffffff)/4294967295.


def _noise(x,y,seed):
    ix,iy = np.floor(x),np.floor(y)
    fx,fy = _smooth(x-ix),_smooth(y-iy)
    a = _hash(ix,iy,seed)*(1-fx)+_hash(ix+1,iy,seed)*fx
    b = _hash(ix,iy+1,seed)*(1-fx)+_hash(ix+1,iy+1,seed)*fx
    return a*(1-fy)+b*fy


@dataclass(frozen=True)
class TerrainChunk:
    x0: int
    y0: int
    x1: int
    y1: int


class Terrain:
    def __init__(self,world):
        self.world = world
        meta = world["meta"]
        self.w,self.h = int(meta["width"]),int(meta["height"])
        self.cell = float(meta["cell_km"])
        self.seed = int(meta["seed"])
        self.elevation = np.asarray(world["elevation"],dtype=np.float64).reshape(self.h,self.w)
        self.biome = np.asarray(world["biome"],dtype=np.int16).reshape(self.h,self.w)
        self.water = np.asarray([float("nan") if z is None else z for z in world["water_surface"]],dtype=np.float64).reshape(self.h,self.w)
        self.chunks = [TerrainChunk(x,y,min(x+CHUNK_CELLS,self.w-1),min(y+CHUNK_CELLS,self.h-1))
                       for y in range(0,self.h-1,CHUNK_CELLS) for x in range(0,self.w-1,CHUNK_CELLS)]

    @property
    def extent_km(self):
        return (self.w-1)*self.cell,(self.h-1)*self.cell

    def coordinates(self,gx,gy):
        return (np.asarray(gx)-(self.w-1)/2)*self.cell, ((self.h-1)/2-np.asarray(gy))*self.cell

    def grid(self,x,y):
        return np.asarray(x)/self.cell+(self.w-1)/2,(self.h-1)/2-np.asarray(y)/self.cell

    def clamp_grid(self,x,y):
        return np.clip(x,0,self.w-1),np.clip(y,0,self.h-1)

    def _corners(self,gx,gy):
        gx,gy = self.clamp_grid(gx,gy)
        ix = np.minimum(np.floor(gx).astype(np.int32),self.w-2)
        iy = np.minimum(np.floor(gy).astype(np.int32),self.h-2)
        return ix,iy,gx-ix,gy-iy

    def _interpolate(self,values,gx,gy):
        ix,iy,fx,fy = self._corners(gx,gy)
        a,b,c,d = values[iy,ix],values[iy,ix+1],values[iy+1,ix],values[iy+1,ix+1]
        return np.where(fx+fy<=1.,a+fx*(b-a)+fy*(c-a),d+(1.-fx)*(c-d)+(1.-fy)*(b-d))

    def height_m(self,gx,gy,detail=True):
        gx,gy = self.clamp_grid(np.asarray(gx,dtype=float),np.asarray(gy,dtype=float))
        base = self._interpolate(self.elevation,gx,gy)
        if not detail:
            return base
        ix,iy,fx,fy = self._corners(gx,gy)
        dry = ((self.biome[iy,ix]>1)&(self.biome[iy,ix+1]>1)&
               (self.biome[iy+1,ix]>1)&(self.biome[iy+1,ix+1]>1))
        dist_x = np.minimum(gx%CHUNK_CELLS,CHUNK_CELLS-gx%CHUNK_CELLS)
        dist_y = np.minimum(gy%CHUNK_CELLS,CHUNK_CELLS-gy%CHUNK_CELLS)
        edge = _smooth(np.minimum(dist_x,dist_y)/.35)*_smooth(np.minimum(self.w-1-gx,self.h-1-gy)/.35)
        anchor = _smooth(np.hypot(np.minimum(fx,1-fx),np.minimum(fy,1-fy))/.35)
        variation = 52*(_noise(gx*5,gy*5,self.seed+31)-.5)+14*(_noise(gx*19,gy*19,self.seed+71)-.5)
        return base+dry*edge*anchor*_smooth(np.maximum(base,0)/100)*variation

    def height_at(self,x,y):
        gx,gy = self.grid(x,y)
        return float(self.height_m(gx,gy))

    def rendered_height_m(self,x,y,subdivision):
        gx,gy = self.clamp_grid(*self.grid(x,y))
        step = 1./subdivision
        vx = np.minimum(np.floor(gx*subdivision)/subdivision,self.w-1-step)
        vy = np.minimum(np.floor(gy*subdivision)/subdivision,self.h-1-step)
        fx,fy = (gx-vx)*subdivision,(gy-vy)*subdivision
        a=self.height_m(vx,vy)
        b=self.height_m(vx+step,vy)
        c=self.height_m(vx,vy+step)
        d=self.height_m(vx+step,vy+step)
        return np.where(fx+fy<=1,a+fx*(b-a)+fy*(c-a),d+(1-fx)*(c-d)+(1-fy)*(b-d))

    def cell_index(self,x,y):
        gx,gy = self.clamp_grid(*self.grid(x,y))
        return int(math.floor(float(gx)+.5))+self.w*int(math.floor(float(gy)+.5))

    def visible_surface_at(self,x,y):
        ground = self.height_at(x,y)
        i = self.cell_index(x,y)
        if self.world["biome"][i]==1:
            ground = max(ground,self.world["water_surface"][i])
        return max(ground,0.) if self.world["biome"][i] in (0,1) or ground<0 else ground

    def chunk_at(self,x,y):
        gx,gy = self.clamp_grid(*self.grid(x,y))
        x0=min(int(float(gx)//CHUNK_CELLS)*CHUNK_CELLS,((self.w-2)//CHUNK_CELLS)*CHUNK_CELLS)
        y0=min(int(float(gy)//CHUNK_CELLS)*CHUNK_CELLS,((self.h-2)//CHUNK_CELLS)*CHUNK_CELLS)
        return TerrainChunk(x0,y0,min(x0+CHUNK_CELLS,self.w-1),min(y0+CHUNK_CELLS,self.h-1))

    def mesh(self,chunk,subdivision=1):
        if subdivision not in (1,4,16,32):
            raise ValueError("Invalid terrain subdivision")
        x = np.linspace(chunk.x0,chunk.x1,(chunk.x1-chunk.x0)*subdivision+1)
        y = np.linspace(chunk.y0,chunk.y1,(chunk.y1-chunk.y0)*subdivision+1)
        gx,gy = np.meshgrid(x,y)
        xx,yy = self.coordinates(gx,gy)
        z = self.height_m(gx,gy)/1000.
        sx = (self.height_m(gx+.025,gy)-self.height_m(gx-.025,gy))/(.05*self.cell*1000)
        sy = (self.height_m(gx,gy-.025)-self.height_m(gx,gy+.025))/(.05*self.cell*1000)
        normal = np.stack((-sx,-sy,np.ones_like(sx)),axis=-1)
        normal /= np.linalg.norm(normal,axis=-1,keepdims=True)
        light = np.asarray((-.50,.36,.78))
        light /= np.linalg.norm(light)
        shade = .47+.75*np.maximum(0.,normal@light)
        ix = np.clip(np.floor(gx+.5).astype(int),0,self.w-1)
        iy = np.clip(np.floor(gy+.5).astype(int),0,self.h-1)
        color = BIOME_COLORS[self.biome[iy,ix]].copy()
        variation = .86+.26*_noise(gx*7.,gy*7.,self.seed+941)
        color = np.clip(color*shade[...,None]*variation[...,None],0,1)
        return np.stack((xx,yy,z),axis=-1).astype(np.float32),color.astype(np.float32)

    def lod(self,chunk,x,y,altitude_km):
        if altitude_km>145:
            return 1
        gx,gy = self.grid(x,y)
        distance = math.hypot(max(chunk.x0-float(gx),0,float(gx)-chunk.x1),
                              max(chunk.y0-float(gy),0,float(gy)-chunk.y1))*self.cell
        if chunk == self.chunk_at(x,y) and altitude_km < .65:
            return 32
        if altitude_km<8 and distance<.9*self.cell:
            return 16
        if distance<55 and altitude_km<95:
            return 4
        return 1
