from math import sin, cos, pi, atan2, degrees
import numpy as np
from .inhabitant_viewer import SceneryBatch


VISUAL_GUILDS=(0,2,3,4,5,6)
LIMITS={0:24,2:24,3:24,4:12,5:32,6:8}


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


def animal_geometry(guild):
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
            ell((side*.082,-.09,.076),(.056,.116,.061),fur)
            ell((side*.057,.126,.041),(.025,.079,.032),light)
            ell((side*.07,.203,.239),(.012,.012,.012),(.045,.037,.026))
        ell((0,-.213,.153),(.063,.058,.063),(.58,.52,.42))
    elif guild==3:
        feathers=(.38,.33,.23); wings=(.23,.25,.19)
        ell((0,0,.18),(.085,.14,.092),feathers)
        ell((0,.113,.255),(.051,.054,.06),(.47,.43,.33))
        limb((0,.151,.249),(0,.207,.235),.023,.001,(.55,.39,.18))
        for side in (-1,1):
            ell((side*.063,-.012,.179),(.031,.122,.066),wings)
            ell((side*.042,.145,.269),(.009,.009,.009),(.02,.02,.02))
            limb((side*.032,.017,.127),(side*.037,.023,.018),.009,.006,(.52,.40,.22))
        limb((0,-.09,.19),(0,-.237,.22),.045,.009,wings)
    elif guild==4:
        fur=(.48,.33,.20); leg=(.35,.24,.16)
        ell((0,0,.89),(.245,.62,.31),fur)
        limb((0,.32,.92),(0,.57,1.30),.22,.13,fur)
        ell((0,.67,1.31),(.133,.235,.127),fur)
        ell((0,.835,1.26),(.106,.13,.099),(.53,.43,.31))
        for side in (-1,1):
            for y in (-.37,.37):
                limb((side*.15,y,.81),(side*.16,y+.045,.33),.069,.043,leg)
                limb((side*.16,y+.045,.33),(side*.16,y+.015,.035),.044,.03,leg)
                ell((side*.16,y+.015,.028),(.046,.070,.032),(.18,.15,.13))
            ell((side*.15,.61,1.43),(.057,.12,.08),fur)
            ell((side*.117,.74,1.34),(.018,.021,.018),(.04,.04,.03))
        ell((0,-.65,.91),(.065,.13,.07),(.56,.46,.34))
    elif guild==6:
        fur=(.50,.24,.11); dark=(.22,.16,.13)
        ell((0,0,.36),(.125,.33,.135),fur)
        ell((0,.29,.43),(.098,.135,.10),fur)
        limb((0,.36,.414),(0,.50,.386),.08,.023,fur)
        for side in (-1,1):
            ell((side*.067,.28,.552),(.044,.045,.099),fur)
            ell((side*.082,.353,.449),(.013,.015,.013),(.03,.03,.02))
            for y in (-.19,.20):
                limb((side*.08,y,.32),(side*.09,y,.026),.043,.022,dark)
        limb((0,-.28,.36),(0,-.61,.28),.10,.049,fur)
        ell((0,-.67,.275),(.049,.10,.045),(.66,.62,.53))
    elif guild==5:
        ell((0,0,0),(.055,.175,.064),(.33,.42,.29))
        ell((0,.133,0),(.047,.06,.044),(.36,.44,.33))
        limb((0,-.14,0),(0,-.25,0),.026,.010,(.34,.40,.32))
        for j in (-1,1):
            k=b.vertex((0,-.20,0),(.34,.38,.28))
            b.vertex((0,-.31,j*.077),(.36,.42,.34))
            b.vertex((0,-.27,0),(.36,.42,.34))
            b.faces.append((k,k+1,k+2))
        for side in (-1,1):
            ell((side*.044,.16,.012),(.007,.009,.009),(.04,.04,.03))
    else:
        ell((0,0,.011),(.005,.012,.006),(.21,.17,.08))
        ell((0,.012,.012),(.004,.006,.004),(.32,.23,.09))
        for side in (-1,1):
            ell((side*.010,-.002,.016),(.011,.013,.0015),(.58,.49,.32))
    return b.node("local wildlife "+str(guild))


class HabitatFauna:
    def __init__(self,parent,region,model):
        self.region=region
        self.model=model
        self.root=parent.attachNewNode("population-linked wildlife samples")
        self.prototypes={g:animal_geometry(g) for g in VISUAL_GUILDS}
        self.animals={}
        rng=np.random.default_rng(region.seed+34129)
        self.thresholds={g:float(rng.random()) for g in VISUAL_GUILDS}
        for g in VISUAL_GUILDS:
            entries=[]
            for j in range(LIMITS[g]):
                if g==5:
                    s=float(rng.uniform(-170,170))
                    n=float(region.river_center(s)+rng.uniform(-.35,.35)*region.site.river_width_m)
                    x,y=map(float,region.xy(s,n))
                else:
                    for _ in range(100):
                        x,y=map(float,rng.uniform(-.91*region.radius,.91*region.radius,2))
                        if region.can_stand(x,y) and region.surface_mask(x,y):
                            break
                    else:
                        continue
                node=self.root.attachNewNode("animal")
                node.attachNewNode(self.prototypes[g].makeCopy()).setTwoSided(True)
                node.hide()
                entries.append((node,x,y,float(rng.uniform(0,2*pi))))
            self.animals[g]=entries
        self.visible={}
        self.expected=np.zeros(7)
        self.last_day=None
        self.motion=0.

    def update(self,snapshot,dt,daylight):
        day=snapshot["summary"]["day"]
        if day!=self.last_day:
            self.last_day=day
            self.expected=local_counts(self.region,snapshot,self.model)
            for g,entries in self.animals.items():
                target=visual_count(self.expected[g],self.thresholds[g],len(entries))
                self.visible[g]=target
                for j,(node,*_) in enumerate(entries):
                    node.show() if j<target else node.hide()
        self.motion+=max(0.,min(.1,dt))
        for g,entries in self.animals.items():
            for node,x,y,phase in entries[:self.visible.get(g,0)]:
                speed=(.70 if g in (2,3,6) else .26 if g==4 else .55)
                phase+=self.motion*speed*(.25+.75*daylight)
                ax=x+(1.4 if g!=5 else 3.)*cos(phase)
                ay=y+(1.4 if g!=5 else 3.)*sin(phase)
                if g==5:
                    s,n=self.region.coordinates_sn(ax,ay)
                    n=float(np.clip(n,self.region.river_center(s)-self.region.site.river_width_m*.42,self.region.river_center(s)+self.region.site.river_width_m*.42))
                    ax,ay=map(float,self.region.xy(s,n))
                    z=float(self.region.water_level(s))-.19
                else:
                    if not self.region.can_stand(ax,ay) or not self.region.surface_mask(ax,ay):
                        ax,ay=x,y
                    z=float(self.region.ground(ax,ay))
                    if g==0:
                        z+=.55+.25*sin(phase*3)
                node.setPos(ax,ay,z)
                node.setH(degrees(atan2(sin(phase),-cos(phase))))

    def visible_land(self):
        return [node for g in (2,3,4,6) for node,*_ in self.animals[g][:self.visible.get(g,0)]]
