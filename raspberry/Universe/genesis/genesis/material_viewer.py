from math import cos, sin, pi, hypot
import numpy as np
from .observer_geometry import visual_ground, resting_heights
from .materials import SUBSTANCES, NATURAL_CAVITIES, FOLDABLE
from .inhabitant_viewer import SceneryBatch
from .habitat_fauna import animal_geometry, articulated_parts, ANIMAL_SCALE


def cavity_geometry(kind):
    b=SceneryBatch()
    color=SUBSTANCES[kind].color
    rng=np.random.default_rng(411+list(SUBSTANCES).index(kind))
    n=20
    height=.14 if kind in ("gourd_husk","clay") else .09
    rx,ry=(.23,.12) if kind in ("wood","hollow_wood","bark") else (.16,.13)
    for r,z in ((.22,.012),(.76,height*.45),(1.,height),(.87,height-.012),(.57,height*.33),(.18,.024)):
        for i in range(n):
            angle=2*pi*i/n
            b.vertex((rx*r*cos(angle),ry*r*sin(angle),z+.003*sin(5*angle)),tuple(c*rng.uniform(.85,1.08) for c in color))
    for j in range(5):
        for i in range(n):
            a=j*n+i
            d=j*n+(i+1)%n
            b.faces.extend(((a,d,a+n),(d,d+n,a+n)))
    center=b.vertex((0.,0.,.024),tuple(c*.82 for c in color))
    for i in range(n):
        b.faces.append((5*n+i,5*n+(i+1)%n,center))
    return b.node("natural cavity "+kind)


def material_geometry(kind):
    if kind in NATURAL_CAVITIES:
        return cavity_geometry(kind)
    b=SceneryBatch()
    rng=np.random.default_rng(515+list(SUBSTANCES).index(kind))
    color=SUBSTANCES[kind].color
    if kind in ("stone","flint","pyrite","clay"):
        b.ellipsoid((0,0,.08),(.13,.10,.08),color,rng,9,5,.30 if kind!="clay" else .12)
    elif kind=="wood":
        b.tube((-.30,-.10,.035),(.34,.08,.04),.038,.017,color,7)
        b.tube((.10,.01,.042),(.21,-.19,.065),.016,.005,color,6)
    elif kind=="bone":
        b.tube((-.15,0,.045),(.17,.015,.045),.024,.028,color,8)
        for x in (-.15,.17):
            b.ellipsoid((x,0,.045),(.038,.044,.036),color,rng,9,5,.08)
    elif kind in ("grass","fiber","sinew","leaf"):
        for i in range(10):
            a=rng.uniform(0,2*pi)
            r=rng.uniform(.09,.26)
            b.tube((-.08*cos(a),-.08*sin(a),.02),(r*cos(a),r*sin(a),rng.uniform(.025,.10)),.009,.002,color,5)
    elif kind in ("hide","bark"):
        nx,ny=7,5
        for j in range(ny):
            for i in range(nx):
                y=(j/(ny-1)-.5)*.62
                x=(i/(nx-1)-.5)*.75*(.83+.18*cos(j*pi/(ny-1)))
                b.vertex((x,y,.04+.025*cos(x*9+y*9)+rng.uniform(0,.01)),tuple(k*rng.uniform(.83,1.1) for k in color))
        for j in range(ny-1):
            for i in range(nx-1):
                q=j*nx+i
                b.faces.extend(((q,q+1,q+nx),(q+1,q+nx+1,q+nx)))
    else:
        b.ellipsoid((0,0,.045),(.11,.14,.045),color,rng,9,5,.14)
    return b.node("material "+kind)


def wrap_geometry(kind,coverage=1.):
    b=SceneryBatch()
    rng=np.random.default_rng(706)
    c=SUBSTANCES[kind].color
    sides=18
    coverage=max(.10,min(1.,coverage))
    height=.58*coverage**.5
    for ring,z in enumerate(tuple(.97-height/2+height*i/3 for i in range(4))):
        for j in range(sides+1):
            a=pi*.50-pi*coverage**.5+2*pi*coverage**.5*j/sides
            rx=(.23,.25,.23,.25)[ring]
            ry=(.18,.19,.175,.20)[ring]
            b.vertex((rx*cos(a),ry*sin(a),z+.025*sin(3*a)),tuple(v*rng.uniform(.86,1.11) for v in c))
    for k in range(3):
        for j in range(sides):
            q=k*(sides+1)+j
            b.faces.extend(((q,q+1,q+sides+1),(q+1,q+sides+2,q+sides+1)))
    return b.node("body covering "+kind)


class MaterialVisual:
    def __init__(self,parent,region):
        self.parent=parent
        self.region=region
        self.root=parent.attachNewNode("physical objects")
        self.prototypes={k:material_geometry(k) for k in SUBSTANCES if k!="carcass"}
        self.cavity_prototypes={k:cavity_geometry(k) for k in (*NATURAL_CAVITIES,*FOLDABLE,"wood")}
        self.carcass_prototypes={}
        self.shapes={}
        self.bounds={}
        self.nodes={}
        self.previous=None
        self.camera=None
        batch=SceneryBatch()
        batch.tube((0,0,.04),(0,0,.32),.077,.002,(1.,.51,.10),8)
        batch.tube((.04,.02,.02),(.06,.04,.20),.034,.001,(1.,.88,.32),6)
        self.flame=batch.node("small flame")

    def _carcass(self,frame,node):
        key=frame.guild,frame.species
        if key not in self.carcass_prototypes:
            self.carcass_prototypes[key]=(animal_geometry(*key),articulated_parts(frame.guild))
        mesh,parts=self.carcass_prototypes[key]
        body=node.attachNewNode("resting remains")
        body.attachNewNode(mesh.makeCopy()).setTwoSided(True)
        for pivot,geom,axis,phase,amplitude in parts:
            joint=body.attachNewNode("limb")
            joint.setPos(*pivot)
            joint.attachNewNode(geom.makeCopy()).setTwoSided(True)
        body.setR(90.)
        body.setScale(ANIMAL_SCALE.get(frame.species,1.))
        body.setZ(.20 if frame.guild==4 else .07)
        body.setColorScale(.70,.68,.60,1.)

    def update(self,frames,camera,second):
        cx,cy,_=map(float,camera.getPos(self.parent))
        changed=frames is not self.previous or self.camera is None or hypot(cx-self.camera[0],cy-self.camera[1])>5.
        if changed:
            self.previous=frames
            self.camera=cx,cy
            visible={v.identity:v for v in frames if hypot(v.x-cx,v.y-cy)<(175. if v.kind=="carcass" else 120. if v.burning else 65.)}
            for i in set(self.nodes)-visible.keys():
                self.nodes.pop(i)[0].removeNode()
                self.shapes.pop(i,None)
                self.bounds.pop(i,None)
            layout=[]
            for i,v in visible.items():
                shape=(v.kind,v.capacity_l>0.)
                if i in self.nodes and self.shapes.get(i)!=shape:
                    self.nodes.pop(i)[0].removeNode()
                if i not in self.nodes:
                    self.shapes[i]=shape
                    node=self.root.attachNewNode("object "+str(i))
                    if v.kind=="carcass":
                        self._carcass(v,node)
                    else:
                        node.attachNewNode((self.cavity_prototypes.get(v.kind,self.prototypes[v.kind]) if v.capacity_l>0. else self.prototypes[v.kind]).makeCopy()).setTwoSided(True)
                    lower,upper=node.getTightBounds(node)
                    self.bounds[i]=(max(hypot(a,b) for a in (lower.x,upper.x) for b in (lower.y,upper.y)),lower.z,upper.z)
                    flame=node.attachNewNode(self.flame.makeCopy())
                    flame.setColorScaleOff(10)
                    flame.hide()
                    self.nodes[i]=(node,flame)
                node,flame=self.nodes[i]
                angle=(i*71)%360
                node.setPos(v.x,v.y,0.)
                node.setH(angle)
                if v.kind=="carcass":
                    node.setScale(max(.27,min(1.,(v.mass/(8. if v.guild==4 else .25))**.333)))
                else:
                    node.setScale(max(.30,min(2.4,(v.mass/.24)**.333)))
                radius,bottom,top=self.bounds[i]
                scale=node.getSx()
                layout.append((i,v.x,v.y,v.stack_z,radius*scale,bottom*scale,top*scale))
                food_state=getattr(v,"food_state",0)
                if food_state:
                    node.setColorScale(*({1:(1.,1.,1.,1.),2:(.85,.88,.90,1.),3:(.70,.57,.40,1.),4:(.16,.14,.12,1.)}[food_state]))
                else:
                    node.clearColorScale()
                flame.show() if v.burning else flame.hide()
            heights=resting_heights(layout,lambda x,y:visual_ground(self.region,x,y))
            for i,z in heights.items():
                self.nodes[i][0].setZ(z+.002)
        for node,flame in self.nodes.values():
            if not flame.isHidden():
                flame.setSz(1.+.23*sin(second*11+node.getX()))
