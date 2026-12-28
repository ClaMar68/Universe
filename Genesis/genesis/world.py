from collections import deque, Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import heapq
import json
import math

from .physics import PhysicsProfile, validate_keys, scalar, positive

MODEL_VERSION = "continent-v1"
YEAR_SECONDS = 365.25*86400
BIOMES = ("Ocean", "Lake", "Grassland", "Temperate forest", "Dry woodland", "Steppe",
          "Wetland", "Alpine", "Snow and ice", "Rocky terrain")
RESOURCES = ("Freshwater", "Wood", "Edible vegetation", "Stone", "Clay",
             "Iron ore potential", "Copper ore potential", "Coal potential")
HABITATS = ("Cattle / sheep / horse", "Wild pig / deer / rabbit", "Wild fowl",
            "Wild canids / cats", "Fish", "Pollinators")


def clamp(value, lower=0., upper=1.):
    return min(upper, max(lower, value))


def smooth(x):
    t = clamp(x)
    return t*t*(3-2*t)


def hash_value(x, y, seed):
    n = (x*374761393 + y*668265263 + seed*2246822519) & 0xffffffff
    n = ((n ^ (n >> 13))*1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffffffff)/4294967295.0


def noise(x, y, seed):
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = smooth(x-ix), smooth(y-iy)
    a = hash_value(ix, iy, seed)*(1-fx)+hash_value(ix+1, iy, seed)*fx
    b = hash_value(ix, iy+1, seed)*(1-fx)+hash_value(ix+1, iy+1, seed)*fx
    return a*(1-fy)+b*fy


def fbm(x, y, seed, octaves=5):
    value, weight, total = 0., 1., 0.
    for octave in range(octaves):
        value += weight*noise(x, y, seed+7919*octave)
        total += weight
        x, y, weight = x*2.03, y*2.03, weight*.5
    return value/total


def fingerprint(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class WorldSettings:
    name: str
    seed: int
    width: int
    height: int
    cell_km: float
    center_latitude_deg: float
    river_threshold: float

    @classmethod
    def from_dict(cls, data):
        validate_keys(data, ("schema_version","name","seed","width_cells","height_cells",
                             "cell_km","center_latitude_deg","river_threshold_m3_s"))
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("Unsupported world schema")
        if not isinstance(data["name"], str) or not data["name"].strip():
            raise ValueError("World must have a name")
        if type(data["seed"]) is not int or not 0 <= data["seed"] < 2**32:
            raise ValueError("Seed must be an unsigned 32-bit integer")
        w, h = data["width_cells"], data["height_cells"]
        if type(w) is not int or type(h) is not int or not (32 <= w <= 768 and 32 <= h <= 768):
            raise ValueError("Map dimensions must be integer values between 32 and 768")
        latitude = scalar(data["center_latitude_deg"], "latitude")
        if not -80 <= latitude <= 80:
            raise ValueError("Center latitude must be between -80 and 80 degrees")
        return cls(data["name"], data["seed"], w, h, positive(data["cell_km"], "cell size"),
                   latitude, positive(data["river_threshold_m3_s"], "river threshold"))

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def neighbors(index, width, height):
    x, y = index % width, index // width
    for nx, ny in ((x-1,y),(x+1,y),(x,y-1),(x,y+1),(x-1,y-1),(x+1,y-1),(x-1,y+1),(x+1,y+1)):
        if 0 <= nx < width and 0 <= ny < height:
            yield ny*width+nx


def elevations(settings):
    w, h, seed = settings.width, settings.height, settings.seed
    result = []
    for y in range(h):
        for x in range(w):
            u, v = 2*x/(w-1)-1, 2*y/(h-1)-1
            shape_noise = fbm(u*2.4+3.1,v*2.4+5.7,seed)
            edge = 1-math.hypot((u+.04)/.87,(v-.02)/.84)
            inland = edge+(shape_noise-.5)*.8
            inland -= .58*smooth((max(abs(u),abs(v))-.79)/.21)
            if abs(u) == 1. or abs(v) == 1.:
                inland = min(inland,-.08)
            if inland <= 0:
                elevation = inland*3100
            else:
                mountain_axis = -.25+.18*math.sin(v*4.5)+.07*math.sin(v*9)
                ridge = math.exp(-((u-mountain_axis)/.18)**2)
                rough = fbm(u*5+19,v*5+12,seed+7)
                interior = smooth(inland/.30)
                mountains = ridge*interior*(850+3400*rough**2)
                plateau = interior*max(0.,rough-.37)*1250
                elevation = inland*480+mountains+plateau
                elevation += interior*(fbm(u*13+2,v*13+4,seed+29)-.5)*230
                elevation = max(1., elevation)
            result.append(round(elevation,1))
    return result


def connected_ocean(elevation, w, h):
    n = w*h
    ocean = [False]*n
    queue = deque(i for i in range(n) if (i%w in (0,w-1) or i//w in (0,h-1)) and elevation[i]<=0)
    for i in queue:
        ocean[i] = True
    while queue:
        i = queue.popleft()
        for j in neighbors(i,w,h):
            if elevation[j]<=0 and not ocean[j]:
                ocean[j] = True
                queue.append(j)
    return ocean


def drainage(elevation, ocean, w, h):
    filled = list(elevation)
    downstream = [-1]*len(elevation)
    seen = list(ocean)
    heap = [(0.,i) for i,water in enumerate(ocean) if water]
    heapq.heapify(heap)
    order = []
    if not heap:
        raise ValueError("Map has no boundary-connected ocean")
    while heap:
        level,i = heapq.heappop(heap)
        order.append(i)
        for j in neighbors(i,w,h):
            if seen[j]:
                continue
            seen[j] = True
            filled[j] = max(elevation[j],level+.001)
            downstream[j] = i
            heapq.heappush(heap,(filled[j],j))
    return filled, downstream, order


def climate(settings, elevation, ocean, profile):
    w,h,seed = settings.width, settings.height, settings.seed
    temperature,precipitation = [0.]*(w*h),[0.]*(w*h)
    degrees_per_km = math.degrees(1000/profile.planet.radius_m)
    if abs(settings.center_latitude_deg)+degrees_per_km*settings.cell_km*(h-1)/2 >= 90:
        raise ValueError("Regional map must not cross a pole")
    for y in range(h):
        latitude = settings.center_latitude_deg+(h/2-y-.5)*settings.cell_km*degrees_per_km
        moisture = 1.
        previous = 0.
        for x in range(w):
            i = y*w+x
            altitude = max(0.,elevation[i])
            local = fbm(x/40+8,y/40+4,seed+100,3)
            temperature[i] = round(29-.46*abs(latitude)-.0065*altitude+3*(local-.5),1)
            if ocean[i]:
                moisture = min(1.,moisture+.15)
                previous = 0.
                precipitation[i] = round(700+500*local,1)
                continue
            rise = max(0.,altitude-previous)
            rain = (310+850*moisture+min(900.,rise*1.6)*moisture)*(.72+.56*local)
            precipitation[i] = round(clamp(rain,120,2400),1)
            moisture = max(.08,moisture*math.exp(-settings.cell_km/560-rise/3500))
            previous = altitude
    return temperature,precipitation


def biome_for(ocean,lake,temperature,rain,relief,river):
    if ocean:
        return 0
    if lake:
        return 1
    if temperature < -2:
        return 8
    if temperature < 3:
        return 7
    if relief > 230:
        return 9
    if river and relief < 36 and rain > 620:
        return 6
    if rain > 890:
        return 3
    if rain > 600:
        return 2
    if rain > 420:
        return 4
    return 5


def generate_world(settings, profile):
    w,h,seed = settings.width,settings.height,settings.seed
    elevation = elevations(settings)
    ocean = connected_ocean(elevation,w,h)
    filled,downstream,order = drainage(elevation,ocean,w,h)
    temperature,rain = climate(settings,elevation,ocean,profile)
    area = (settings.cell_km*1000)**2
    lake = [not ocean[i] and filled[i]-elevation[i]>7. for i in range(w*h)]
    runoff = [0. if ocean[i] else rain[i]*.001*area*(.22+.24*clamp((rain[i]-250)/1000))/YEAR_SECONDS for i in range(w*h)]
    flow = list(runoff)
    for i in reversed(order):
        if downstream[i]>=0:
            flow[downstream[i]] += flow[i]
    river = [not ocean[i] and not lake[i] and flow[i]>=settings.river_threshold for i in range(w*h)]
    biomes, resources, habitats, fertility, reliefs = [], [], [], [], []
    for i in range(w*h):
        x,y = i%w,i//w
        relief = max((abs(elevation[j]-elevation[i]) for j in neighbors(i,w,h) if not ocean[j]),default=0.)
        reliefs.append(relief)
        b = biome_for(ocean[i],lake[i],temperature[i],rain[i],relief,river[i])
        biomes.append(b)
        if b in (0,1):
            fertility.append(0)
            resources.append(1 if b==1 else 0)
            habitats.append(1<<4)
            continue
        wet = lake[i] or river[i] or any(lake[j] or river[j] for j in neighbors(i,w,h))
        fertile = clamp((rain[i]-230)/690)*clamp((temperature[i]+1)/15)*clamp(1-relief/300)
        fertility.append(round(fertile*100))
        geo = fbm(x/15+19,y/15+8,seed+53,4)
        minerals = fbm(x/7+31,y/7+5,seed+353,3)
        mask = int(wet)
        mask |= (1<<1) if b in (3,4) else 0
        mask |= (1<<2) if fertile>=.25 else 0
        mask |= (1<<3) if relief>55 or b in (7,9) else 0
        mask |= (1<<4) if wet and relief<70 else 0
        mask |= (1<<5) if geo>.63 and b not in (6,8) else 0
        mask |= (1<<6) if minerals>.66 and relief>35 else 0
        mask |= (1<<7) if geo<.38 and relief<85 and elevation[i]<500 else 0
        resources.append(mask)
        habitat = 0
        habitat |= (1<<0) if b in (2,4,5) and fertile>.14 else 0
        habitat |= (1<<1) if b in (2,3,4,6) else 0
        habitat |= (1<<2) if b in (2,3,4,6) and fertile>.18 else 0
        habitat |= (1<<3) if b in (2,3,4,5,6) else 0
        habitat |= (1<<4) if river[i] else 0
        habitat |= (1<<5) if fertile>.25 else 0
        habitats.append(habitat)
    candidates = [i for i in range(w*h) if not ocean[i] and not lake[i] and resources[i]&1
                  and biomes[i] in (2,3,4,6) and reliefs[i]<150]
    if not candidates:
        candidates = [i for i in range(w*h) if not ocean[i] and not lake[i]]
    if not candidates:
        raise ValueError("No land for a start region")
    start = max(candidates,key=lambda i: (fertility[i]-.07*reliefs[i]+(.5 if biomes[i]==2 else 0),-i))
    counts = Counter(biomes)
    land = sum(counts[b] for b in range(2,len(BIOMES)))
    metadata = {
        "model": MODEL_VERSION, "name": settings.name, "seed": seed,
        "width": w, "height": h, "cell_km": settings.cell_km,
        "center_latitude_deg": settings.center_latitude_deg, "gravity": profile.surface_gravity,
        "physics_profile": profile.fingerprint, "start": start,
        "land_km2": round(land*settings.cell_km**2),
        "highest_m": max(elevation), "river_cells": sum(river), "lake_cells": sum(lake),
        "biome_counts": [counts[b] for b in range(len(BIOMES))],
        "runoff_total_m3_s": round(math.fsum(runoff),4),
        "ocean_outflow_m3_s": round(math.fsum(flow[i] for i in range(w*h) if ocean[i]),4),
    }
    world = {
        "meta": metadata, "biome_names": BIOMES, "resource_names": RESOURCES, "habitat_names": HABITATS,
        "elevation": elevation, "water_surface": [round(filled[i],2) if lake[i] else None for i in range(w*h)],
        "temperature": temperature, "rain": rain, "biome": biomes,
        "river": [int(r) for r in river], "flow": [round(f,3) for f in flow], "downstream": downstream,
        "fertility": fertility, "resources": resources, "habitats": habitats,
    }
    metadata["fingerprint"] = fingerprint(world)
    return world


def save_world(world, output):
    output = Path(output)
    output.mkdir(parents=True,exist_ok=True)
    data = json.dumps(world,separators=(",",":"),ensure_ascii=True,allow_nan=False)
    (output/"continent.json").write_text(data,encoding="utf-8")
    template = Path(__file__).with_name("continent.html").read_text(encoding="utf-8")
    viewer = output/"continent.html"
    viewer.write_text(template.replace("__WORLD_DATA__",data.replace("<","\\u003c")),encoding="utf-8")
    return viewer.resolve()


def load_saved_world(path):
    world = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(world,dict) or not isinstance(world.get("meta"),dict):
        raise ValueError("Invalid saved world data")
    meta = world["meta"]
    expected = meta.pop("fingerprint",None)
    try:
        actual = fingerprint(world)
    finally:
        meta["fingerprint"] = expected
    if expected != actual:
        raise ValueError("Saved world fingerprint does not match; the world was not modified")
    if meta.get("model") != MODEL_VERSION:
        raise ValueError("Unsupported saved world model")
    return world
