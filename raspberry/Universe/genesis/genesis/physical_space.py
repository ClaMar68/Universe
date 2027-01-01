from dataclasses import dataclass, replace
from math import hypot


CELL_HALF=1.
MATERIAL_SIZE={"stone":(.18,.18),"flint":(.18,.18),"pyrite":(.18,.18),"clay":(.18,.18),
               "wood":(.39,.10),"bone":(.23,.10),"grass":(.28,.11),"fiber":(.28,.11),
               "sinew":(.28,.11),"leaf":(.28,.11),"hide":(.56,.09),"bark":(.56,.09)}
ANIMAL_SIZE={"wild_horse":1.29,"wild_cattle":1.36,"wild_sheep":.70,"wild_goat":.68}


def material_size(kind,mass,capacity=0.,guild=0,species=""):
    if kind=="carcass":
        scale=max(.27,min(1.,(mass/(8. if guild==4 else .25))**(1/3)))*ANIMAL_SIZE.get(species,1.)
        radius,height=(2.0,.95) if guild==4 else (.82,.32) if guild==6 else (.36,.24)
    else:
        scale=max(.30,min(2.4,(mass/.24)**(1/3)))
        if capacity>0.:
            radius,height=(.25,.16) if kind in ("wood","hollow_wood","bark") else (.18,.16)
        else:
            radius,height=MATERIAL_SIZE.get(kind,(.17,.10))
    return radius*scale+.015,height*scale+.015


@dataclass(frozen=True)
class GroundPlace:
    x: float
    y: float
    z: float
    radius: float
    height: float


def overlaps(a,b):
    return hypot(a.x-b.x,a.y-b.y)<a.radius+b.radius-1e-8


def ground_candidates(radius,identity):
    reach=max(0.,CELL_HALF-radius-.02)
    grid=[(x*reach,y*reach) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1),(0,-1),(1,0),(0,1),(-1,0),
                                         (-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5),(0,0))]
    shift=identity%4
    return tuple(dict.fromkeys(grid[shift:4]+grid[:shift]+grid[4:]))


def place_ground(identity,radius,height,existing,allowed=None):
    choices=[]
    for x,y in ground_candidates(radius,identity):
        if allowed is not None and not allowed(x,y):
            continue
        candidate=GroundPlace(x,y,0.,radius,height)
        z=max((other.z+other.height for other in existing if overlaps(candidate,other)),default=0.)
        if z==0.:
            return candidate
        choices.append(replace(candidate,z=z))
    if choices:
        return min(choices,key=lambda p:p.z)
    candidate=GroundPlace(0.,0.,0.,radius,height)
    return replace(candidate,z=max((p.z+p.height for p in existing if overlaps(candidate,p)),default=0.))


def settle_ground(places):
    settled={}
    for identity,place in sorted(places.items(),key=lambda i:(i[1].z,i[0])):
        z=max((p.z+p.height for p in settled.values() if overlaps(p,place)),default=0.)
        settled[identity]=replace(place,z=z)
    return settled


def lying_extent(heading,child=False,carrying=False):
    length,width=(.73,.42 if carrying else .26) if child else (.97,.73 if carrying else .36)
    return (width,length) if heading%2==0 else (length,width)


def box_circle_clear(x,y,hx,hy,cx,cy,radius):
    return hypot(max(0.,abs(cx-x)-hx),max(0.,abs(cy-y)-hy))>=radius-1e-8


def boxes_clear(a,b):
    return abs(a[0]-b[0])>=a[2]+b[2] or abs(a[1]-b[1])>=a[3]+b[3]


def separate_bodies(frames,valid,obstacles=None):
    occupied=[]
    positions={}
    for i,f in sorted(enumerate(frames),key=lambda v:(not(v[1].sleeping or not v[1].alive),v[0])):
        lay=f.sleeping or not f.alive
        hx,hy=lying_extent(int(round(-f.heading/90.)),f.child,bool(getattr(f,"material_hands",()))) if lay else ((.24,.24) if f.child else (.40,.40))
        offsets=[(0.,0.)]
        for d in (.4,.8,1.2,1.6,2.,2.4,2.8,3.2):
            offsets.extend((dx*d,dy*d) for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)))
        chosen=None
        for dx,dy in offsets:
            candidate=(f.x+dx,f.y+dy,hx,hy)
            if not all(boxes_clear(candidate,other) for other in occupied):
                continue
            if lay and obstacles is not None and not obstacles(*candidate):
                continue
            if (dx,dy)!=(0.,0.) and not all(valid(candidate[0]+ox,candidate[1]+oy) for ox,oy in ((0.,0.),(hx,0.),(-hx,0.),(0.,hy),(0.,-hy)) if lay or (ox,oy)==(0.,0.)):
                continue
            chosen=candidate
            break
        if chosen is None:
            chosen=(f.x,f.y,hx,hy)
        occupied.append(chosen)
        positions[i]=(chosen[0]-f.x,chosen[1]-f.y)
    return positions
