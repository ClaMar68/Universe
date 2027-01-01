from math import sin, cos, pi, atan2, degrees,hypot
import numpy as np
from .inhabitant_viewer import SceneryBatch


from .wildlife import VISUAL_GUILDS, LIMITS, HERBIVORES

ANIMAL_SCALE={"deer":1.,"wild_sheep":.70,"wild_goat":.68,"wild_horse":1.29,"wild_cattle":1.36,"rabbit":1.}


def local_counts(region,snapshot,model):
    r=region.radius
    axis=np.linspace(-r+r/32,r-r/32,32)
    x,y=np.meshgrid(axis,axis)
    wx,wy=region.global_xy(x,y)
    gx,gy=region.terrain.clamp_grid(*region.terrain.grid(wx,wy))
    cells=np.floor(gy+.5).astype(int)*region.terrain.w+np.floor(gx+.5).astype(int)
    dry=(region.river_distance(x,y)>region.site.river_width_m/2)&~region.cave_footprint(x,y)
    area=(2*r/1000/32)**2
    indices=model.inverse[cells[dry]]
    indices=indices[indices>=0]
    result=np.zeros(7)
    for i in (0,2,3,4,6):
        result[i]=float(np.sum(snapshot["animals"][i,indices]/np.maximum(.00001,model.land_area[indices]))*area)
    water_area=float(np.count_nonzero(region.river_distance(x,y)<=region.site.river_width_m/2)*area)
    river_idx=int(model.inverse[region.site.river_cell])
    if river_idx>=0 and model.water_area[river_idx]>0:
        result[5]=snapshot["animals"][5,river_idx]*min(1.,water_area/model.water_area[river_idx])
    return result


def visual_count(expected,threshold,limit):
    return min(limit,max(0,int(np.floor(max(0,expected)+threshold))))


def animal_geometry(guild,species=""):
    b=SceneryBatch()
    rng=np.random.default_rng(744+guild)
    def ell(p,s,c):
        b.ellipsoid(p,s,c,rng,12,7,.035)
    def limb(a,z,r0,r1,c):
        b.tube(a,z,r0,r1,c,8)
    if guild==2:
        fur=(.43,.34,.23); light=(.60,.49,.35)
        ell((0,0,.15),(.105,.205,.135),fur)
        ell((0,.166,.22),(.080,.09,.08),light)
        for side in (-1,1):
            ell((side*.04,.167,.335),(.026,.038,.113),fur)
            ell((side*.043,.19,.337),(.013,.012,.075),(.51,.32,.28))
            ell((side*.07,.203,.239),(.012,.012,.012),(.045,.037,.026))
        ell((0,-.213,.153),(.063,.058,.063),(.58,.52,.42))
    elif guild==3:
        feathers=(.38,.33,.23); wings=(.23,.25,.19)
        ell((0,0,.18),(.085,.14,.092),feathers)
        ell((0,.113,.255),(.051,.054,.06),(.47,.43,.33))
        limb((0,.151,.249),(0,.207,.235),.023,.001,(.55,.39,.18))
        for side in (-1,1):
            ell((side*.042,.145,.269),(.009,.009,.009),(.02,.02,.02))
            limb((side*.032,.017,.127),(side*.037,.023,.018),.009,.006,(.52,.40,.22))
        limb((0,-.09,.19),(0,-.237,.22),.045,.009,wings)
    elif guild==4:
        fur={"wild_sheep":(.68,.62,.49),"wild_goat":(.42,.39,.33),"wild_horse":(.31,.22,.16),"wild_cattle":(.29,.22,.18)}.get(species,(.48,.33,.20))
        leg=(.35,.24,.16)
        broad=1.38 if species=="wild_cattle" else 1.15 if species=="wild_sheep" else .85 if species=="wild_goat" else 1.
        length=1.12 if species in ("wild_horse","wild_cattle") else 1.
        ell((0,0,.89),(.245*broad,.62*length,.31*broad),fur)
        height=1.25 if species in ("wild_sheep","wild_goat","wild_cattle") else 1.38 if species=="wild_horse" else 1.31
        limb((0,.32,.92),(0,.57,height),.22,.13,fur)
        ell((0,.67,height),(.133*broad,.235 if species!="wild_horse" else .29,.127*broad),fur)
        ell((0,.835,height-.05),(.106*broad,.13,.099),(.53,.43,.31) if species!="wild_horse" else (.27,.20,.16))
        if species=="wild_sheep":
            for j in range(13):
                angle=2*pi*j/13
                ell((.22*cos(angle),.37*sin(angle),.93),(.18,.22,.20),fur)
        for side in (-1,1):
            ell((side*.15,.61,height+.12),(.057,.12,.08),fur)
            ell((side*.117*broad,.74,height+.03),(.018,.021,.018),(.04,.04,.03))
            if species in ("wild_cattle","wild_goat","wild_sheep"):
                a=(side*.12,.58,height+.09)
                mid=(side*(.33 if species=="wild_cattle" else .24),.51,height+.23)
                limb(a,mid,.05,.024,(.63,.57,.45))
                limb(mid,(side*.38,.48,height+.36 if species!="wild_sheep" else height+.10),.024,.003,(.56,.49,.39))
            elif species=="deer":
                limb((side*.09,.53,height+.12),(side*.19,.39,height+.49),.028,.012,(.49,.38,.26))
                limb((side*.15,.43,height+.34),(side*.29,.54,height+.52),.013,.002,(.55,.43,.30))
        ell((0,-.65,.91),(.065,.13,.07),(.56,.46,.34))
        if species=="wild_horse":
            limb((0,-.55,.96),(0,-.78,.44),.068,.025,(.14,.11,.08))
            limb((0,.34,1.10),(0,.53,height+.13),.14,.07,(.14,.11,.08))
        elif species=="wild_goat":
            limb((0,.79,height-.08),(0,.78,height-.30),.04,.007,fur)
    elif guild==6:
        fur=(.50,.24,.11); dark=(.22,.16,.13)
        ell((0,0,.36),(.125,.33,.135),fur)
        ell((0,.29,.43),(.098,.135,.10),fur)
        limb((0,.36,.414),(0,.50,.386),.08,.023,fur)
        for side in (-1,1):
            ell((side*.067,.28,.552),(.044,.045,.099),fur)
            ell((side*.082,.353,.449),(.013,.015,.013),(.03,.03,.02))
        limb((0,-.28,.36),(0,-.61,.28),.10,.049,fur)
        ell((0,-.67,.275),(.049,.10,.045),(.66,.62,.53))
    elif guild==5:
        ell((0,0,0),(.055,.175,.064),(.33,.42,.29))
        ell((0,.133,0),(.047,.06,.044),(.36,.44,.33))
        for side in (-1,1):
            ell((side*.044,.16,.012),(.007,.009,.009),(.04,.04,.03))
    else:
        ell((0,0,.011),(.005,.012,.006),(.21,.17,.08))
        ell((0,.012,.012),(.004,.006,.004),(.32,.23,.09))
    return b.node("local wildlife "+str(guild))


def articulated_parts(guild):
    rng=np.random.default_rng(433+guild)
    parts=[]
    if guild in (2,4,6):
        for side in (-1,1):
            for fore in (-1,1):
                b=SceneryBatch()
                if guild==2:
                    pivot=(side*.075,-.09 if fore<0 else .115,.12)
                    b.ellipsoid((0,0,-.045),(.052 if fore<0 else .023,.10 if fore<0 else .067,.060 if fore<0 else .035),(.46,.37,.25),rng,10,6,.03)
                elif guild==4:
                    pivot=(side*.15,fore*.37,.81)
                    b.tube((0,0,0),(side*.01,.045,-.48),.069,.043,(.35,.24,.16),8)
                    b.tube((side*.01,.045,-.48),(side*.01,.015,-.775),.044,.03,(.35,.24,.16),8)
                    b.ellipsoid((side*.01,.015,-.782),(.046,.070,.032),(.18,.15,.13),rng,10,6,.03)
                else:
                    pivot=(side*.08,-.19 if fore<0 else .20,.32)
                    b.tube((0,0,0),(side*.01,0,-.294),.043,.022,(.22,.16,.13),8)
                parts.append((pivot,b.node("leg"),"P",side*fore,18. if guild==4 else 23.))
    elif guild==3:
        for side in (-1,1):
            b=SceneryBatch()
            b.ellipsoid((side*.080,-.025,0),(.092,.123,.020),(.29,.30,.24),rng,12,7,.035)
            parts.append(((side*.052,.006,.192),b.node("wing"),"R",side,58.))
    elif guild==5:
        b=SceneryBatch()
        b.tube((0,0,0),(0,-.11,0),.026,.010,(.34,.40,.32),8)
        for side in (-1,1):
            k=b.vertex((0,-.04,0),(.34,.38,.28))
            b.vertex((0,-.17,side*.077),(.36,.42,.34))
            b.vertex((0,-.13,0),(.36,.42,.34))
            b.faces.append((k,k+1,k+2))
        parts.append(((0,-.14,0),b.node("tail"),"H",1,22.))
    else:
        for side in (-1,1):
            b=SceneryBatch()
            b.ellipsoid((side*.007,-.002,0),(.011,.013,.0015),(.58,.49,.32),rng,10,5,.02)
            parts.append(((side*.004,0,.016),b.node("wing"),"R",side,64.))
    return parts


class HabitatFauna:
    def __init__(self,parent,region,model):
        self.region=region
        self.root=parent.attachNewNode("individual wildlife")
        self.prototypes={(g,""):animal_geometry(g) for g in VISUAL_GUILDS}
        if getattr(model.wildlife,"population_species",False):
            self.prototypes.update({(4,s):animal_geometry(4,s) for s in set(HERBIVORES)})
        self.animals={}
        self.parts={}
        self.part_templates={g:articulated_parts(g) for g in VISUAL_GUILDS}
        self.visible={}
        self.frames={}
        self.motion=0.

    def update(self,frames,dt,daylight,observer=None):
        if observer is not None and self.region.radius>256.:
            ranges={0:45.,2:160.,3:220.,4:400.,5:100.,6:400.}
            frames=tuple(v for v in frames if hypot(v.x-observer[0],v.y-observer[1])<ranges.get(v.guild,400.))
        self.motion+=max(0.,min(.1,dt))
        current={v.identity for v in frames}
        for identity in set(self.animals)-current:
            self.animals.pop(identity).removeNode()
            self.parts.pop(identity,None)
        self.visible={g:0 for g in VISUAL_GUILDS}
        self.frames={v.identity:v for v in frames}
        for v in frames:
            g=v.guild
            if v.identity not in self.animals:
                node=self.root.attachNewNode("animal %d"%v.identity)
                node.attachNewNode(self.prototypes.get((g,v.species),self.prototypes[g,""]).makeCopy()).setTwoSided(True)
                node.setScale(ANIMAL_SCALE.get(v.species,1.))
                self.animals[v.identity]=node
                pieces=[]
                for pivot,mesh,axis,phase,amplitude in self.part_templates[g]:
                    part=node.attachNewNode("joint")
                    part.setPos(*pivot)
                    part.attachNewNode(mesh.makeCopy()).setTwoSided(True)
                    pieces.append((part,axis,phase,amplitude))
                self.parts[v.identity]=pieces
            node=self.animals[v.identity]
            if g==5:
                s,_=self.region.coordinates_sn(v.x,v.y)
                z=float(self.region.water_level(s))-.19
            else:
                z=float(self.region.ground(v.x,v.y))
                if g==0:
                    z+=.45+.12*sin(self.motion*8+v.identity)
                elif g==3 and v.moving:
                    z+=.6+.12*sin(self.motion*5+v.identity)
            if v.moving and g in (2,4,6):
                z+=.022*abs(sin(self.motion*8+v.identity))
            node.setPos(v.x,v.y,z)
            node.setH(v.heading)
            node.setR(3*sin(self.motion*7+v.identity) if g==5 and v.moving else 0)
            for part,axis,phase,amplitude in self.parts[v.identity]:
                frequency=30. if g==0 else 15. if g==3 else 10. if g==5 else 7.
                angle=amplitude*phase*sin(self.motion*frequency+v.identity) if v.moving else (65.*phase if g==3 else 0.)
                if axis=="P":
                    part.setP(angle)
                elif axis=="R":
                    part.setR(angle)
                else:
                    part.setH(angle)

            self.visible[g]+=1

    def visible_land(self):
        return [self.animals[i] for i,v in self.frames.items() if v.guild in (2,3,4,6)]
