from math import cos, sin, pi, radians, hypot
import json
from copy import deepcopy
import traceback
import time

from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (
    AmbientLight, CardMaker, DirectionalLight, PointLight, Geom, GeomNode,
    GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter,
    LineSegs, NodePath, TextNode, TransparencyAttrib, loadPrcFileData,
)
from .learning import METABOLIC_MINUTES_PER_TICK, DIRECTIONS
from .experiment import KINDS, ROCK, STICK, NUT, TREE, FRUIT, BED, CHAIR, G, LOOSE_FOOD, TABLE
from .rest_trial import BED_CELL, CHAIR_CELL, TIRED_ENERGY
from .comfort_trial import MaterialObject, SECOND_CHAIR_CELL, pedestrian_offset
from .humans import HumanMesh
from .fauna import MEAT, SHELTER
from .water_trial import VESSEL, Vessel
from .innovation_trial import NaturalVessel, NaturalPart, MaterialAssembly
from .food_chain_trial import Sheep, Carcass, AnimalProxy
from .climate_trial import Flame
from .night_trial import DEADWOOD
from .wildfire_trial import FOREST_LITTER, BurningBranch
from .hud_layout import fit_panel
from .anticipation_trial import injury_band
from .background_jobs import ReportWorker
from .life_seeds import select_life_seeds, create_run_directory
from .life_benchmark import (
    BenchmarkPair, DECISIONS_PER_BOT, finish_graphical_report,
    frame_statistics, memory_bytes, live_observation,
)

CELL = 2.
TICK_INTERVAL = .35


def shell_mesh():
    data = GeomVertexData("coconut-shell", GeomVertexFormat.getV3n3(), Geom.UHStatic)
    v = GeomVertexWriter(data, "vertex")
    n = GeomVertexWriter(data, "normal")
    triangles = GeomTriangles(Geom.UHStatic)
    rings, sides = 8, 24
    for inner, radius in enumerate((.105, .096)):
        offset = inner*(rings+1)*(sides+1)
        for ring in range(rings+1):
            angle = pi/2*ring/rings
            for side in range(sides+1):
                phi = 2*pi*side/sides
                point = (sin(angle)*cos(phi), sin(angle)*sin(phi), -cos(angle))
                v.addData3f(radius*point[0], radius*point[1], .105+radius*point[2])
                n.addData3f(*(p*(-1 if inner else 1) for p in point))
        for ring in range(rings):
            for side in range(sides):
                a = offset+ring*(sides+1)+side
                b = a+sides+1
                faces = ((a, a+1, b), (a+1, b+1, b))
                for face in faces:
                    triangles.addVertices(*(face[::-1] if inner else face))
    for side in range(sides):
        a = rings*(sides+1)+side
        b = a+(rings+1)*(sides+1)
        triangles.addVertices(a, b, a+1)
        triangles.addVertices(a+1, b, b+1)
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode("shell")
    node.addGeom(geom)
    return node


def sphere_mesh():
    data = GeomVertexData("unit-sphere", GeomVertexFormat.getV3n3(), Geom.UHStatic)
    v = GeomVertexWriter(data, "vertex")
    n = GeomVertexWriter(data, "normal")
    rings, sides = 10, 16
    for ring in range(rings+1):
        angle = pi*ring/rings
        for side in range(sides+1):
            phi = 2*pi*side/sides
            point = (sin(angle)*cos(phi), sin(angle)*sin(phi), cos(angle))
            v.addData3f(*point)
            n.addData3f(*point)
    triangles = GeomTriangles(Geom.UHStatic)
    for ring in range(rings):
        for side in range(sides):
            a = ring*(sides+1)+side
            b = a+sides+1
            if ring > 0:
                triangles.addVertices(a, b, a+1)
            if ring < rings-1:
                triangles.addVertices(a+1, b, b+1)
    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode("sphere")
    node.addGeom(geom)
    return node


def box_mesh():
    data = GeomVertexData("unit-box", GeomVertexFormat.getV3n3(), Geom.UHStatic)
    v = GeomVertexWriter(data, "vertex")
    n = GeomVertexWriter(data, "normal")
    triangles = GeomTriangles(Geom.UHStatic)
    faces = (
        ((1, 0, 0), ((1,-1,-1), (1,1,-1), (1,1,1), (1,-1,1))),
        ((-1, 0, 0), ((-1,1,-1), (-1,-1,-1), (-1,-1,1), (-1,1,1))),
        ((0, 1, 0), ((1,1,-1), (-1,1,-1), (-1,1,1), (1,1,1))),
        ((0, -1, 0), ((-1,-1,-1), (1,-1,-1), (1,-1,1), (-1,-1,1))),
        ((0, 0, 1), ((-1,-1,1), (1,-1,1), (1,1,1), (-1,1,1))),
        ((0, 0, -1), ((-1,1,-1), (1,1,-1), (1,-1,-1), (-1,-1,-1))),
    )
    for i, (normal, points) in enumerate(faces):
        for point in points:
            v.addData3f(*point)
            n.addData3f(*normal)
        j = i*4
        triangles.addVertices(j, j+1, j+2)
        triangles.addVertices(j, j+2, j+3)
    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode("box")
    node.addGeom(geom)
    return node


def human_geom(mesh, points):
    points = points.copy()
    points[:, 2] -= points[:, 2].min()
    normals = mesh.normals(points)
    data = GeomVertexData("human", GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
    data.setNumRows(len(points))
    v = GeomVertexWriter(data, "vertex")
    n = GeomVertexWriter(data, "normal")
    c = GeomVertexWriter(data, "color")
    for pos, norm, color in zip(points, normals, mesh.colors):
        v.addData3f(*map(float, pos))
        n.addData3f(*map(float, norm))
        c.addData4f(*map(float, color))
    triangles = GeomTriangles(Geom.UHStatic)
    for face in mesh.triangles:
        triangles.addVertices(*map(int, face))
    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode("human")
    node.addGeom(geom)
    return node


class PersonVisual:
    def __init__(self, parent, name):
        self.mesh = HumanMesh.load(name.lower())
        self.actor = parent.attachNewNode(name)
        neutral = self.mesh.pose()
        self.lying_half_length = .5*float(neutral[:, 2].max()-neutral[:, 2].min())
        self.lying_clearance = max(0., -float(neutral[:, 1].min()))+.025
        self.poses = [self.actor.attachNewNode(human_geom(self.mesh, neutral))]
        self.poses.extend(self.actor.attachNewNode(human_geom(
            self.mesh, self.mesh.pose(2*pi*i/8, walking=True))) for i in range(8))
        self.poses.append(self.actor.attachNewNode(human_geom(self.mesh, self.mesh.pose(signaling=True))))
        self.poses.append(self.actor.attachNewNode(human_geom(self.mesh, self.mesh.pose(sitting=True))))
        for node in self.poses[1:]:
            node.hide()
        self.frame = 0
        self.origin = self.destination = None
        self.since = 0.
        self.walking = False
        self.rest_pose = False
        self.motion_points = ()
        self.motion_tick = None

    def place(self, body, now, changed_world=False, animate=False, elevation=0., interval=TICK_INTERVAL, micro_path=(), tick=None, bed_cells=(BED_CELL,),chair_cells=(CHAIR_CELL,),lane=None,chair_offsets=None,table_cell=None):
        chair_offsets = chair_offsets or {}
        x, y = body.position
        seated = body.alive and body.resting_on == "chair"
        lying = body.alive and (body.resting_on == "bed" or body.sleeping and not seated)
        rest_pose = seated or lying
        furnished = body.alive and body.resting_on in ("bed","chair")
        def position(cell, on_furniture=False):
            a,b = cell
            if on_furniture:
                dx,dy = chair_offsets.get(cell,(0.,0.)) if seated else (0.,0.)
            elif lane is not None and cell == table_cell:
                sign = -1. if lane == 0 else 1.
                dx,dy = .85*sign,.20*sign
            elif lane is not None:
                dx,dy = pedestrian_offset(lane,cell,bed_cells,chair_cells)
            else:
                dx,dy = (.67 if cell in bed_cells else .48 if cell in chair_cells else 0.),0.
            return (a*CELL+dx,b*CELL+dy,elevation)
        pos = position(body.position,furnished)
        new_burst = bool(micro_path) and tick != self.motion_tick and body.alive and not rest_pose
        self.motion_tick = tick
        if changed_world or self.destination is None or self.rest_pose or rest_pose:
            self.motion_points = ()
            self.origin = self.destination = pos
            self.walking = False
            self.actor.setPos(*pos)
        elif new_burst:
            points = (self.destination,) + tuple(position(cell) for cell in micro_path) + (pos,)
            self.motion_points = tuple(p for i,p in enumerate(points) if i==0 or p!=points[i-1])
            self.origin,self.destination = self.motion_points[0],pos
            self.walking = len(self.motion_points)>1 and animate
            self.since = now
            if not self.walking:
                self.actor.setPos(*pos)
        elif pos != self.destination:
            self.motion_points = ()
            current = self.actor.getPos()
            self.origin, self.destination = tuple(current), pos
            self.walking = True
            self.since = now
            if not animate or interval <= 0.001:
                self.actor.setPos(*pos)
                self.walking = False
        elif not animate:
            self.walking = False
        if animate and self.walking:
            t = min(1., (now-self.since)/max(.001, interval))
            if len(self.motion_points)>1:
                part = min(len(self.motion_points)-2,int(t*(len(self.motion_points)-1)))
                local = t*(len(self.motion_points)-1)-part
                start,end = self.motion_points[part:part+2]
                self.actor.setPos(*(a+(b-a)*local for a,b in zip(start,end)))
            else:
                self.actor.setPos(*(a+(b-a)*t for a, b in zip(self.origin, self.destination)))
            if t >= 1.:
                self.walking = False
        self.rest_pose = rest_pose
        self.actor.setH(180+body.heading*90)
        if not body.alive:
            self.walking = False
            self.actor.setP(90)
            self.actor.setZ(.20)
        elif lying:
            self.walking = False
            self.actor.setH(0)
            self.actor.setP(90)
            self.actor.setPos(pos[0], pos[1]+self.lying_half_length,
                              elevation+self.lying_clearance+(.40 if body.resting_on == "bed" else 0.))
        elif seated:
            self.walking = False
            self.actor.setH(180 if len(chair_cells)>1 and body.position == chair_cells[-1] else 0)
            self.actor.setP(0)
            self.actor.setPos(*pos)
        else:
            self.actor.setP(0)
        frame = (10 if seated else 9 if body.alive and body.signaling else
                 1+int(now*14)%8 if self.walking else 0)
        if frame != self.frame:
            self.poses[self.frame].hide()
            self.poses[frame].show()
            self.frame = frame


class Arena:
    def __init__(self, pair, sphere, cube):
        self.pair = pair
        self.sphere, self.cube = sphere, cube
        self.root = NodePath("shared-habitat")
        size = pair.env.size
        origin = pair.env.min_cell
        low, high = (origin-.5)*CELL, (origin+size-.5)*CELL
        card = CardMaker("ground")
        card.setFrame(low, high, low, high)
        ground = self.root.attachNewNode(card.generate())
        ground.setP(-90)
        ground.setColor(.30, .40, .25, 1)
        ground.setTwoSided(True)
        grid = LineSegs("cell-grid")
        grid.setColor(.37, .48, .32, 1)
        for i in range(size+1):
            p = (origin+i-.5)*CELL
            grid.moveTo(p, low, .015)
            grid.drawTo(p, high, .015)
            grid.moveTo(low, p, .015)
            grid.drawTo(high, p, .015)
        self.root.attachNewNode(grid.create())
        self.food = {}
        self.water = {}
        pond = getattr(pair.env,"pond_cells",None)
        self.pond_node = None
        if pond:
            card = CardMaker("pond-surface")
            card.setFrame((min(x for x,y in pond)-.5)*CELL,(max(x for x,y in pond)+.5)*CELL,
                          (min(y for x,y in pond)-.5)*CELL,(max(y for x,y in pond)+.5)*CELL)
            self.pond_node = self.root.attachNewNode(card.generate())
            self.pond_node.setP(-90)
            self.pond_node.setZ(.035)
            self.pond_node.setColor(.13,.34,.40,1)
            self.pond_node.setTwoSided(True)
            for x,y in sorted(pair.env.shore):
                self.ball(self.root,(x*CELL,y*CELL,.025),(.8,.8,.025),(.40,.39,.29,1))
        else:
            for cell in pair.env.water:
                x,y = cell
                self.water[cell] = self.ball(self.root, (x*CELL, y*CELL, .055),
                                             (1.55, 1.55, .055), (.16, .55, .81, 1))
        self.people = [PersonVisual(self.root, s.bot.name) for s in pair.subjects]
        self.object_nodes = {oid: self.make_object(obj) for oid, obj in pair.env.objects.items()}
        self.shelter_node = self.build_shelter()
        self.animal_nodes = {getattr(animal,"identity",animal.species): self.make_animal(animal.species)
                             for animal in pair.env.animals}
        self.scorch_nodes = {}
        self.smoke_nodes = {}
        self.previous_env = None
        self.previous_tick = None
        self.update(time.perf_counter())

    def ball(self, parent, pos, scale, color):
        node = parent.attachNewNode("resource")
        node.attachNewNode(self.sphere)
        node.setPos(*pos)
        node.setScale(*scale)
        node.setColor(*color)
        node.setTwoSided(True)
        return node

    def box(self, parent, pos, scale, color):
        node = parent.attachNewNode("furniture-part")
        node.attachNewNode(self.cube)
        node.setPos(*pos)
        node.setScale(*scale)
        node.setColor(*color)
        return node

    def build_shelter(self):
        root = self.root.attachNewNode("protected-shelter")
        card = CardMaker("shelter-floor")
        env = self.pair.env
        left,right,bottom,top = (v*CELL for v in env.shelter_bounds)
        card.setFrame(left,right,bottom,top)
        floor = root.attachNewNode(card.generate())
        floor.setP(-90)
        floor.setZ(.025)
        floor.setTwoSided(True)
        floor.setColor(.40, .37, .30, 1)
        def panel(name, x, y, length, heading):
            card = CardMaker(name)
            card.setFrame(0., length, 0., 1.65)
            wall = root.attachNewNode(card.generate())
            wall.setPos(x, y, .025)
            wall.setH(heading)
            wall.setColor(.59, .54, .44, 1)
            wall.setTwoSided(True)
        north = next((inside[0]*CELL for inside,outside in env.extra_entrances if outside[1] < inside[1]),None)
        half = env.door_half_width_cells*CELL
        if north is None:
            panel("north-wall",left,bottom,right-left,0)
        else:
            panel("north-wall-a",left,bottom,north-half-left,0)
            panel("north-wall-b",north+half,bottom,right-north-half,0)
        panel("south-wall",left,top,right-left,0)
        panel("west-wall",left,bottom,top-bottom,90)
        half = env.door_half_width_cells*CELL
        opening = env.door_in[1]*CELL
        panel("east-wall-a",right,bottom,opening-half-bottom,90)
        panel("east-wall-b",right,opening+half,top-opening-half,90)
        return root

    def make_animal(self, species):
        root = self.root.attachNewNode(species)
        if species == "sheep":
            wool = (.82,.79,.69,1)
            dark = (.22,.20,.18,1)
            face = (.37,.32,.26,1)
            self.ball(root,(0,-.10,.65),(.39,.61,.41),wool)
            for x,y,z in ((-.23,-.33,.79),(.23,-.33,.79),(-.24,.04,.81),(.24,.04,.81),(0,-.28,.97),(0,.14,.97)):
                self.ball(root,(x,y,z),(.23,.27,.20),wool)
            self.ball(root,(0,.32,.80),(.23,.25,.30),wool)
            self.ball(root,(0,.57,.74),(.19,.28,.22),face)
            self.ball(root,(0,.78,.70),(.14,.12,.11),dark)
            for side in (-1,1):
                self.ball(root,(side*.20,.52,.86),(.14,.055,.066),face)
                self.ball(root,(side*.125,.67,.80),(.035,.024,.035),dark)
                for y in (-.37,.25):
                    self.ball(root,(side*.22,y,.27),(.066,.075,.27),face)
                    self.ball(root,(side*.22,y,.045),(.078,.10,.045),dark)
            self.ball(root,(0,-.71,.68),(.095,.12,.105),wool)
            return root
        lion = species == "lion"
        coat = (.74, .53, .28, 1) if lion else (.47, .48, .50, 1)
        lighter = (.86, .70, .47, 1) if lion else (.68, .69, .70, 1)
        dark = (.36, .20, .09, 1) if lion else (.24, .24, .26, 1)
        nose = (.14, .10, .09, 1)
        def shape(pos, scale, color):
            return self.ball(root, pos, scale, color)
        shape((0, -.10, .76), (.34, .72, .36), coat)
        shape((0, .45, .91), (.32, .32, .40), coat)
        if lion:
            shape((0, .46, .97), (.43, .38, .52), dark)
        shape((0, .69, 1.03), (.28, .31, .29), coat)
        shape((0, .93, .93), (.23, .15, .16), lighter)
        shape((0, 1.07, .97), (.085, .06, .06), nose)
        for side in (-1, 1):
            shape((side*.17, .61, 1.27), (.105, .075, .105 if lion else .20), coat)
            shape((side*.16, .91, 1.10), (.045, .025, .04), (.18, .16, .10, 1))
            for y in (-.48, .40):
                shape((side*.23, y, .39), (.11, .13, .39), coat)
                shape((side*.23, y+.05, .09), (.13, .18, .085), lighter)
        shape((0, -.87, .78), (.065, .30, .065), coat).setP(-20)
        shape((0, -1.13, .97), (.065, .27, .066), coat).setP(-47)
        shape((0, -1.28, 1.15), (.092, .15, .092), dark)
        root.setScale(1.0 if lion else .28)
        return root

    def update_animals(self, env):
        groups = {}
        for animal in env.animals:
            if isinstance(animal,Sheep) and animal.alive:
                groups.setdefault(animal.position,[]).append(animal.uid)
        for animal in env.animals:
            identity = getattr(animal,"identity",animal.species)
            if identity not in self.animal_nodes:
                self.animal_nodes[identity] = self.make_animal(animal.species)
            node = self.animal_nodes[identity]
            x,y = animal.position
            dx,dy = 0.,0.
            if isinstance(animal,Sheep):
                scale = max(.38,min(1.05,(animal.mass_kg/50.)**(1/3)))
                node.setScale(scale)
                group = groups.get(animal.position,[])
                if animal.alive and len(group)>1:
                    angle = 2*pi*group.index(animal.uid)/len(group)
                    dx,dy = .48*cos(angle),.48*sin(angle)
                node.setColorScale(1,1,1,1) if animal.alive else node.setColorScale(.64,.62,.56,1)
            node.setPos(x*CELL+dx,y*CELL+dy,0.)
            node.setH(180+animal.heading*90)
            node.setR(0 if animal.alive else 90)
            if not animal.alive:
                node.setZ(.37 if animal.species in ("lion","sheep") else .11)
            elif animal.behavior == "resting":
                node.setZ(-.07 if animal.species in ("lion","sheep") else -.019)

    def make_object(self, obj):
        root = self.root.attachNewNode(f"{KINDS[obj.kind]}-{obj.id}")
        if isinstance(obj,Flame):
            if isinstance(obj,BurningBranch) or obj.ignition=="transported":
                self.ball(root,(0.,0.,.065),(.39,.047,.046),(.22,.15,.09,1))
                for x,y,z,r in ((.23,0.,.13,.09),(.31,.01,.20,.07),(.17,.02,.10,.055)):
                    self.ball(root,(x,y,z),(r,r*.75,r*1.9),(1.,.46,.08,1.)).setLightOff()
                self.ball(root,(.28,0.,.09),(.085,.045,.045),(1.,.78,.22,1.)).setLightOff()
                return root
            for x,y,z,r in ((0.,0.,.20,.17),(.11,0.,.28,.13),(-.10,.04,.32,.115),(0.,.02,.47,.085)):
                flame=self.ball(root,(x,y,z),(r,r*.75,r*2.),(1.,.42,.07,1))
                flame.setLightOff()
            core=self.ball(root,(0.,0.,.16),(.105,.10,.19),(1.,.85,.29,1))
            core.setLightOff()
            return root
        if obj.kind == FOREST_LITTER:
            for i in range(3):
                self.ball(root,(.28*cos(i*2.1),.28*sin(i*2.1),.025),(.30,.12,.028),(.29,.22,.12,1)).setH(i*55)
            return root
        if obj.kind == DEADWOOD:
            self.ball(root,(0.,0.,.09),(.65,.10,.10),(.32,.23,.15,1)).setH((obj.id*53)%180)
            return root
        if isinstance(obj,AnimalProxy):
            return root
        if isinstance(obj,Carcass):
            if obj.human_accessible:
                self.ball(root,(0.,0.,.045),(.17,.13,.045),(.40,.27,.20,1)).setName("remains")
            return root
        if obj.kind == BED:
            wood = (.34, .23, .14, 1)
            for x in (-.35, .35):
                for y in (-.78, .78):
                    self.box(root, (x, y, .12), (.045, .045, .12), wood)
            self.box(root, (0, 0, .24), (.43, .90, .07), wood)
            self.box(root, (0, 0, .33), (.41, .87, .07), (.67, .57, .41, 1))
            self.box(root, (0, -.68, .43), (.32, .16, .035), (.78, .73, .60, 1))
        elif obj.kind == CHAIR:
            if obj.cell == self.pair.env.second_chair_cell:
                root.setH(180)
            wood = (.37, .25, .14, 1)
            for x in (-.20, .20):
                for y in (-.19, .19):
                    self.box(root, (x, y, .22), (.033, .033, .22), wood)
            self.box(root, (0, 0, .43), (.25, .25, .035), wood)
            for x in (-.20, .20):
                self.box(root, (x, -.22, .71), (.033, .033, .28), wood)
            self.box(root, (0, -.22, .84), (.24, .045, .12), wood)
        elif obj.kind == TABLE:
            wood = (.37,.25,.14,1)
            depth = self.pair.env.table_half_depth_m
            for x in (-.48,.48):
                for y in (-(depth-.09),depth-.09):
                    self.box(root,(x,y,.35),(.045,.045,.35),wood)
            self.box(root,(0,0,.70),(.62,depth,.04),(.49,.34,.21,1))
        elif obj.kind == TREE:
            self.ball(root, (0, 0, 1.28), (.16, .16, 1.28), (.38, .23, .13, 1))
            self.ball(root, (0, 0, 2.65), (.82, .76, .66), (.16, .36, .12, 1)).setName("tree-crown")
            self.ball(root, (.47, .12, 2.48), (.56, .57, .51), (.21, .43, .14, 1)).setName("tree-crown")
            self.ball(root, (-.44, -.15, 2.58), (.58, .54, .55), (.20, .40, .12, 1)).setName("tree-crown")
        elif obj.kind == ROCK and not obj.portable:
            self.ball(root, (0, 0, 1.10), (1.0, .98, 1.22), (.37, .39, .38, 1)).setH(13)
            self.ball(root, (-.27, .12, .72), (.68, .80, .72), (.34, .36, .34, 1)).setH(47)
            self.ball(root, (.20, -.16, 1.57), (.65, .71, .76), (.42, .43, .40, 1)).setH(71)
        elif obj.kind == ROCK:
            stone = self.ball(root, (0, 0, .09), (.13, .11, .09), (.44, .47, .49, 1))
            stone.setH((obj.id*47)%180)
        elif obj.kind == STICK:
            if isinstance(obj,MaterialObject):
                outline = obj.outline
                root.setH((obj.id*53)%180)
                if outline == "curved":
                    self.ball(root,(-.13,-.025,.05),(.20,.035,.035),(.44,.27,.14,1)).setH(16)
                    self.ball(root,(.14,.015,.05),(.20,.035,.035),(.44,.27,.14,1)).setH(-18)
                else:
                    self.ball(root,(0,0,.05),(.34,.035,.035),(.44,.27,.14,1))
                    if outline == "irregular":
                        self.ball(root,(.13,.03,.07),(.10,.025,.025),(.41,.25,.12,1)).setH(28)
            else:
                branch = self.ball(root,(0,0,.05),(.34,.035,.035),(.44,.27,.14,1))
                branch.setH((obj.id*53)%180)
                self.ball(root,(.13,.03,.07),(.10,.025,.025),(.41,.25,.12,1)).setH(28)
        elif obj.kind == NUT:
            self.ball(root, (0, 0, .07), (.073, .06, .066), (.42, .24, .12, 1)).setName("shell")
            opened = self.ball(root, (0, 0, .06), (.057, .055, .05), (.86, .73, .45, 1))
            opened.setName("kernel")
            opened.hide()
        elif obj.kind == MEAT:
            for n in range(4):
                angle = n*2*pi/4
                self.ball(root, (.14*cos(angle), .14*sin(angle), .07),
                          (.115, .085, .07), (.45, .20, .16, 1)).setName(f"meat-{n}")
        elif isinstance(obj,NaturalVessel):
            colour = (.40,.25,.13,1) if obj.material=="shell" else (.55,.44,.28,1) if obj.material=="gourd" else (.56,.39,.30,1)
            raw = self.ball(root,(0,0,.085),(.10,.091,.085),colour)
            raw.setName("raw-container")
            shell = root.attachNewNode(shell_mesh())
            shell.setName("open-container")
            shell.setColor(*colour)
            shell.setTwoSided(True)
            surface = self.ball(root,(0,0,.05),(.08,.08,.003),(.26,.51,.65,1))
            surface.setName("water-surface")
            surface.hide()
            cover = self.ball(root,(0,0,.105),(.105,.10,.009),(.25,.42,.13,1))
            cover.setName("natural-cover")
            cover.hide()
        elif isinstance(obj,NaturalPart):
            self.ball(root,(0,0,.025),(.12,.06,.012) if obj.kind==12 else (.09,.027,.02),
                      (.26,.47,.14,1) if obj.kind==12 else (.68,.51,.27,1))
        elif obj.kind == VESSEL:
            shell = root.attachNewNode(shell_mesh())
            shell.setColor(.39, .23, .12, 1)
            shell.setTwoSided(True)
            surface = self.ball(root, (0, 0, .05), (.08, .08, .003), (.26, .51, .65, 1))
            surface.setName("water-surface")
            surface.hide()
        elif obj.kind == LOOSE_FOOD:
            if obj is getattr(self.pair.env,"table_supply",None):
                for n in range(self.pair.env.table_supply_capacity):
                    angle = n*2*pi/self.pair.env.table_supply_capacity
                    self.ball(root,(.16*cos(angle),.16*sin(angle),.07),(.10,.09,.07),(.37,.72,.24,1)).setName(f"portion-{n}")
            else:
                self.ball(root, (0, 0, .07), (.12, .10, .07), (.37, .72, .24, 1))
        elif obj.kind == FRUIT:
            for n in range(3):
                angle = n*2*pi/3
                node = self.ball(root, (.10*cos(angle), .10*sin(angle), .095),
                                 (.084, .081, .085), (.86, .27, .13, 1))
                node.setName(f"fruit-{n}")
        return root

    def update_objects(self, env):
        for oid in self.object_nodes.keys()-env.objects.keys():
            self.object_nodes.pop(oid).removeNode()
        for oid, obj in env.objects.items():
            if oid not in self.object_nodes:
                self.object_nodes[oid] = self.make_object(obj)
            root = self.object_nodes[oid]
            if env.depleted(obj):
                root.hide()
                continue
            root.show()
            if isinstance(obj,Flame):
                scale = 1. if isinstance(obj,BurningBranch) or obj.ignition=="transported" else max(.22,min(2.,(obj.fuel_kg/.15)**.33))
                if obj.holder is None and obj.cell in getattr(env,"wildfire_patch",()):
                    scale *= 1.5
                root.setScale(scale,scale,scale*(.18 if getattr(obj,"ember",False) else 1.))
            if obj.holder is not None:
                actor = self.people[obj.holder].actor
                x, y, z = actor.getPos()
                dx, dy = DIRECTIONS[env.bodies[obj.holder].heading]
                root.setPos(x+.33*dy+.17*dx, y-.33*dx+.17*dy, z+1.)
            elif isinstance(obj,Flame):
                root.setPos(obj.cell[0]*CELL,obj.cell[1]*CELL,0.)
            elif obj.kind == TABLE:
                dx,dy = env.table_render_offset
                root.setPos(obj.cell[0]*CELL+dx,obj.cell[1]*CELL+dy,0.)
            elif obj.supported_by is not None:
                dx,dy = env.table_render_offset
                angle = obj.id*2.39996323
                if obj is getattr(env,"table_supply",None):
                    root.setPos(obj.cell[0]*CELL+dx,obj.cell[1]*CELL+dy,obj.height)
                else:
                    root.setPos(obj.cell[0]*CELL+dx+.38*cos(angle),obj.cell[1]*CELL+dy+(env.table_half_depth_m-.15)*sin(angle),obj.height)
            elif obj.kind in (BED, CHAIR) or obj.kind == ROCK and not obj.portable:
                dx,dy = env.chair_render_offsets.get(obj.cell,(0.,0.)) if obj.kind == CHAIR else (0.,0.)
                root.setPos(obj.cell[0]*CELL+dx,obj.cell[1]*CELL+dy,0.)
            elif obj.kind == TREE:
                offset = 0. if hasattr(env,"tree_cells") else .32
                root.setPos(obj.cell[0]*CELL+offset, obj.cell[1]*CELL+offset, 0.)
                scorched = obj.id in getattr(env,"scorched_tree_ids",())
                root.setColorScale(.24,.23,.22,1.) if scorched else root.clearColorScale()
                for crown in root.findAllMatches("**/tree-crown"):
                    crown.hide() if scorched else crown.show()
            elif obj.parent is not None:
                offset = 0. if hasattr(env,"tree_cells") else .32
                root.setPos(obj.cell[0]*CELL+.45+offset, obj.cell[1]*CELL+offset, obj.height)
            else:
                angle = obj.id*2.39996323
                root.setPos(obj.cell[0]*CELL+.55*cos(angle), obj.cell[1]*CELL+.55*sin(angle), obj.height)
            if obj is getattr(env,"table_supply",None):
                for n in range(env.table_supply_capacity):
                    node = root.find(f"portion-{n}")
                    node.show() if n < obj.portions else node.hide()
            elif obj.kind == NUT:
                root.find("shell").hide() if obj.fractured else root.find("shell").show()
                root.find("kernel").show() if obj.fractured else root.find("kernel").hide()
            elif isinstance(obj,Carcass):
                if obj.human_accessible:
                    node = root.find("remains")
                    node.setColor(.31,.28,.19,1) if obj.aged else node.setColor(.40,.27,.20,1)
                    factor = max(.18,(obj.portions/max(1,obj.initial_portions))**(1/3))
                    node.setScale(.17*factor,.13*factor,.045*factor)
            elif obj.kind == MEAT:
                for n in range(4):
                    node = root.find(f"meat-{n}")
                    node.show() if n < obj.portions else node.hide()
            elif obj.kind == FRUIT:
                for n in range(3):
                    node = root.find(f"fruit-{n}")
                    node.show() if n < obj.portions else node.hide()
            elif isinstance(obj,NaturalVessel):
                opened = obj.capacity_ml>0
                root.find("raw-container").hide() if opened else root.find("raw-container").show()
                root.find("open-container").show() if opened else root.find("open-container").hide()
                fraction = obj.water_ml/max(1,obj.capacity_ml)
                surface = root.find("water-surface")
                radius = .096*max(.15,fraction**.35)
                surface.setScale(radius,radius,.003)
                surface.setZ(.009+.093*fraction**.65)
                surface.show() if obj.water_ml else surface.hide()
                root.find("natural-cover").show() if obj.components and opened else root.find("natural-cover").hide()
                size = max(.65,(obj.potential_ml/500)**(1/3))
                root.setScale(size)
                root.setR(55 if obj.fractured else 0)
            elif isinstance(obj,NaturalPart):
                root.setScale(.71 if obj.folded else 1.)
            elif obj.kind == VESSEL:
                surface = root.find("water-surface")
                fraction = obj.water_ml/obj.capacity_ml
                radius = .096*max(.15, fraction**.35)
                surface.setScale(radius, radius, .003)
                surface.setZ(.009+.093*fraction**.65)
                surface.show() if obj.water_ml else surface.hide()
                root.setR(55 if obj.fractured else 0)
            elif isinstance(obj,MaterialObject):
                if isinstance(obj,MaterialAssembly):
                    signature = ",".join(str(p.id) for p in obj.components)
                    if root.getTag("assembly_signature")!=signature:
                        old=root.find("assembly-parts")
                        if not old.isEmpty():
                            old.removeNode()
                        group=root.attachNewNode("assembly-parts")
                        for n,part in enumerate(obj.components):
                            if isinstance(part,NaturalPart):
                                self.ball(group,(.03+n*.055,0,.065),(.042,.065,.045),(.66,.49,.25,1))
                            else:
                                self.ball(group,(.07+n*.065,.075,.09),(.12,.06,.065),(.44,.45,.43,1))
                        root.setTag("assembly_signature",signature)
                if obj.kind == STICK:
                    root.setScale(obj.length_m/.68,obj.width_m/.07,obj.width_m/.07)
                elif obj.kind == ROCK:
                    root.setScale(obj.length_m/.26,obj.width_m/.22,obj.width_m/.18)
            elif obj.kind == STICK:
                root.setScale(.65 if obj.fractured else 1., 1., 1.)

    def update_wildfire(self,env):
        burned = getattr(env,"scorched_cells",set())
        for cell in self.scorch_nodes.keys()-burned:
            self.scorch_nodes.pop(cell).removeNode()
        for cell in burned-self.scorch_nodes.keys():
            card = CardMaker("scorched-ground")
            card.setFrame(-CELL/2,CELL/2,-CELL/2,CELL/2)
            node = self.root.attachNewNode(card.generate())
            node.setP(-90)
            node.setPos(cell[0]*CELL,cell[1]*CELL,.029)
            node.setColor(.10,.085,.07,1.)
            node.setTwoSided(True)
            self.scorch_nodes[cell] = node
        active = {c:f for c,f in getattr(env,"flames",{}).items() if c in getattr(env,"wildfire_patch",())}
        for cell in self.smoke_nodes.keys()-active.keys():
            self.smoke_nodes.pop(cell).removeNode()
        for cell,fire in active.items():
            if cell not in self.smoke_nodes:
                node = self.root.attachNewNode("smoke-plume")
                node.setPos(cell[0]*CELL,cell[1]*CELL,0.)
                node.setTransparency(TransparencyAttrib.MAlpha)
                node.setDepthWrite(False)
                node.setLightOff()
                for n in range(4):
                    self.ball(node,(.20*n,0.,.8+.65*n),(.26+.19*n,.25+.18*n,.40+.16*n),
                              (.29+.025*n,.28+.025*n,.27+.025*n,.25-.035*n))
                self.smoke_nodes[cell] = node
            node = self.smoke_nodes[cell]
            node.setH((env.ticks*2+cell[0]*19+cell[1]*11)%360)
            node.setScale(.45 if fire.ember else 1.)
            node.setColorScale(1.,1.,1.,.35 if fire.ember else 1.)

    def update(self, now, animate=False, tick_interval=TICK_INTERVAL):
        env = self.pair.env
        changed = env is not self.previous_env
        world_changed = changed or env.ticks != self.previous_tick
        if world_changed:
            if self.pond_node is not None:
                self.pond_node.show() if env.source_ml else self.pond_node.hide()
            for cell, node in self.water.items():
                node.show() if cell in env.water else node.hide()
            self.previous_env = env
            self.previous_tick = env.ticks
            for cell, stock in env.food.items():
                if stock and cell not in self.food:
                    x,y = cell
                    self.food[cell] = self.ball(self.root, (x*CELL-.42, y*CELL, .24),
                                                (.42, .42, .24), (.37, .72, .24, 1))
            for cell, node in self.food.items():
                stock = env.food.get(cell, 0)
                if stock:
                    scale = .42*(stock/7)**.35
                    node.setScale(scale, scale, .24*(stock/7)**.35)
                    node.show()
                else:
                    node.hide()
            self.update_objects(env)
            self.update_wildfire(env)
            self.update_animals(env)
        for i, (person, body) in enumerate(zip(self.people, env.bodies)):
            person.place(body, now, changed, animate, env.elevation[i], tick_interval, env.micro_paths[i], env.ticks,
                         tuple(obj.cell for obj in env.beds),tuple(obj.cell for obj in env.chairs),
                         lane=i if env.shared_human_cells else None,chair_offsets=env.chair_render_offsets,
                         table_cell=env.table.cell if hasattr(env,"table_supply") else None)


class LifeViewer(ShowBase):
    def __init__(self, output, memory_before, decisions=DECISIONS_PER_BOT, tick_interval=TICK_INTERVAL, gravity=G, seeds=None, prophet=False):
        if type(decisions) is not int or decisions <= 0:
            raise ValueError("Positive decision count required")
        seeds = seeds if seeds is not None else select_life_seeds()
        run_output = create_run_directory(output, "3d", seeds, gravity, prophet=prophet)
        revision = "38.1" if prophet else "37"
        loadPrcFileData("", f"window-title Genesis v{revision} | Adam and Eva | forest clearing\n"
                           "win-size 1440 900\nsync-video false\n"
                           "show-frame-rate-meter false\naudio-library-name null")
        preparation_started = time.perf_counter()
        print(f"Genesis V{revision} | preparing world and 3D geometry before opening the window...",flush=True)
        pair = BenchmarkPair(gravity=gravity,seeds=seeds,prophet=prophet)
        arena = Arena(pair,sphere_mesh(),box_mesh())
        preparation_seconds = time.perf_counter()-preparation_started
        print(f"Genesis V{revision} | 3D geometry prepared in {preparation_seconds:.2f} s | opening window",flush=True)
        window_started = time.perf_counter()
        super().__init__()
        self.window_creation_seconds = time.perf_counter()-window_started
        print(f"Genesis V{revision} | window creation {self.window_creation_seconds:.2f} s",flush=True)
        self.output = run_output
        self.viewer_revision = revision
        self.prophet_panel = None
        self.preparation_seconds = preparation_seconds
        self.disableMouse()
        self.setBackgroundColor(.12, .16, .20, 1)
        self.fire_lights = {}
        self.camLens.setFov(62)
        self.camLens.setNearFar(.1, 400)
        light = AmbientLight("ambient")
        light.setColor((.55, .55, .55, 1))
        self.ambient_light = light
        self.render.setLight(self.render.attachNewNode(light))
        sun = DirectionalLight("sun")
        sun.setColor((.76, .74, .67, 1))
        self.sun_light = sun
        node = self.render.attachNewNode(sun)
        self.sun_node = node
        node.setHpr(-35, -55, 0)
        self.render.setLight(node)
        self.pair = pair
        self.overview_camera()
        self.tick_interval = max(0., float(tick_interval))
        self.subjects = self.pair.subjects
        self.report_future = None
        self.report_error = None
        self.report_started = None
        self.max_simulation_tick_ms = 0.
        self.arena = arena
        self.arena.root.reparentTo(self.render)
        self.title = OnscreenText(text=f"GENESIS / ADAM & EVA / V{revision} / {seeds.mode.upper()}", parent=self.a2dTopLeft,
                                  pos=(.05, -.09), scale=.057, align=TextNode.ALeft,
                                  fg=(.94, .96, .98, 1))
        self.status = OnscreenText(text="", parent=self.a2dTopLeft, pos=(.05, -.16),
                                   scale=.039, align=TextNode.ALeft, mayChange=True,
                                   fg=(.90, .94, .98, 1))
        self.events = OnscreenText(text="", parent=self.a2dTopLeft, pos=(.05, -.39),
                                   scale=.031, align=TextNode.ALeft, mayChange=True,
                                   fg=(.88, .91, .94, 1))
        self.animal_text = OnscreenText(text="", parent=self.a2dTopRight, pos=(-.05, -.26),
                                       scale=.034, align=TextNode.ARight, mayChange=True,
                                       fg=(.96, .88, .70, 1))
        self.person_text = [
            OnscreenText(text="", parent=self.a2dTopLeft, pos=(.08, -.62), scale=.030,
                         align=TextNode.ALeft, mayChange=True, fg=(.86, .93, 1, 1)),
            OnscreenText(text="", parent=self.a2dTopRight, pos=(-.08, -.62), scale=.030,
                         align=TextNode.ARight, mayChange=True, fg=(1, .87, .78, 1)),
        ]
        self.help = OnscreenText(text="1 Adam | 2 Eva | Home overview | Wheel zoom | Arrows orbit | Space pause | Esc",
                                  parent=self.a2dBottomCenter, pos=(0, .055), scale=.033,
                                  fg=(.91, .94, .96, 1), align=TextNode.ACenter,
                                  mayChange=True)
        self.memory_before = memory_before
        self.decisions = decisions
        self.frames = []
        self.done = False
        self.live = True
        self.warmup = 30
        self.steps = 0
        self.start = None
        self.last = None
        self.cpu_start = None
        self.rss_start = None
        self.last_ui = 0.
        self.next_tick = None
        self.report = None
        self.accept("escape", self.escape_pressed)
        self.accept("space", self.toggle_live)
        self.accept("f", self.change_speed)
        self.follow = None
        self.view_distance = 2.8
        self.orbit = 0.
        self.accept("1", self.select_person, [0])
        self.accept("2", self.select_person, [1])
        self.accept("home", self.select_person, [None])
        self.accept("wheel_up", self.zoom, [.8])
        self.accept("wheel_down", self.zoom, [1.25])
        self.accept("arrow_left", self.rotate, [-.25])
        self.accept("arrow_right", self.rotate, [.25])
        if prophet:
            from .prophet_panel import ProphetPanel
            self.prophet_panel=ProphetPanel(self)
            self.accept("p",self.prophet_panel.toggle)
            self.help.setText(self.help.getText()+" | P Eva")
        self.taskMgr.add(self.update, "life-benchmark", sort=0)
        self.jobs = None
        self.refresh("Warm-up / shared habitat and human meshes")

    def refresh(self, status):
        env = self.pair.env
        minutes = env.ticks*METABOLIC_MINUTES_PER_TICK
        days, minute = divmod(minutes, 1440)
        hour, minute = divmod(minute, 60)
        sealed = sum(obj.portions for obj in env.objects.values() if obj.sealed)
        high = sum(obj.portions for obj in env.objects.values() if obj.parent is not None)
        report_status = " | report pending" if self.report_future is not None else " | report failed (see console)" if self.report_error else ""
        climate = env.conditions()
        status_text = (status+report_status+f" | tick {env.ticks:,} | day {days+1} {hour:02}:{minute:02}\n"
                            f"Year {climate['year']} | {climate['season'].capitalize()} {climate['season_day']}/{env.climate.season_days} | "
                            f"outside {climate['temperature_c']:.1f} C | light {climate['daylight']:.0%} | rain {climate['rain']:.0%} | fires {len(env.flames)} | carried {len(env.carried_fires)}\n"
                            f"Food {env.food_remaining()} | regrown {env.regrown_food} | shelter {env.shelter_stock()} | "
                            f"water {env.source_ml/1000:.1f} L | stored {env.shelter_water()} ml\n"
                            f"Forest burn: {len(env.scorched_cells)*4} / {len(env.wildfire_patch)*4} m2 | " 
                            f"active {sum(c in env.wildfire_patch for c in env.flames)} | "
                            f"burning branches {sum(isinstance(f,BurningBranch) and not f.ember for f in env.all_fires())}")
        display,scale=fit_panel(status_text,self.getAspectRatio(),top=.16,bottom=1.61,maximum=.030,columns=74)
        self.status.setText(display)
        self.status.setScale(scale)
        self.update_lighting(climate)
        animal_lines = [
            f"{animal.species.capitalize()} | {'clearing' if animal.position in env.clearing else 'forest'} | {animal.behavior.replace('_', ' ')} | "
            f"health {animal.health:.0%} | hunger {animal.hunger:.0%} | thirst {animal.thirst:.0%}"
            for animal in env.animals if not isinstance(animal,Sheep)]
        if hasattr(env,"sheep"):
            living = [sheep for sheep in env.sheep if sheep.alive]
            animal_lines.append(f"Sheep {len(living)} alive | lambs {sum(not s.mature for s in living)} | pregnant {sum(s.due_tick is not None for s in living)}")
            animal_lines.append(f"Births {env.herd_counts['births']} | deaths {env.herd_counts['deaths']} | tissue {env.tissue_stats()['remaining']} portions")
        display,scale=fit_panel("\n".join(animal_lines),self.getAspectRatio(),top=.26,bottom=1.43,maximum=.030,columns=72)
        self.animal_text.setText(display)
        self.animal_text.setScale(scale)
        names = [s.bot.name for s in self.subjects]
        for i, (subject, e, text) in enumerate(zip(self.subjects, env.bodies, self.person_text)):
            b = subject.bot
            visible, band, audible = env.contact(i)
            dirs = ("N", "E", "S", "W", "-")
            action = self.pair.last_actions[i]
            last = env.action_names[action] if action is not None else "-"
            sight = f"{names[1-i]} {dirs[visible]} ({('near', 'mid', 'far', '-')[band]})" if visible != 4 else "none"
            hearing = f"signal {dirs[audible]}" if audible != 4 else "none"
            sources = ("none", "seen/touched", "smelled", "remembered")
            bands = ("here", "near", "mid", "far", "-")
            def cue_text(cue):
                direction, band, source = cue
                if source == 2:
                    return f"smelled {dirs[direction]}"
                return f"{sources[source]} {dirs[direction]} ({bands[band]})" if source else "none"

            contacts = env.contacts[i]
            target, held = env.selected(i), env.held(i)
            def label(obj):
                if obj is None:
                    return "-"
                if isinstance(obj,NaturalVessel):
                    return f"{obj.material} {obj.water_ml}/{obj.capacity_ml} ml" if obj.capacity_ml else f"{obj.material} raw"
                if isinstance(obj,MaterialAssembly):
                    return f"{KINDS[obj.kind]} +{len(obj.components)} parts ({obj.mass:.2f} kg)"
                return KINDS[obj.kind]+(f" {obj.length_m:.2f}m" if isinstance(obj,MaterialObject) else "")+(f" {obj.water_ml}ml" if isinstance(obj, Vessel) else "")+(" / broken" if obj.fractured else " / sealed" if obj.sealed else " / high" if obj.height > 1.5 and obj.holder is None else "")
            response = env.response_counters[i]
            effects = env.experiments[i]
            fear = env.fear_stats(i)
            community = env.community[i]
            causal = env.causal[i]
            plan = b.session
            goal = plan.goal
            band = injury_band(env.survival[i].injury)
            attempts = plan.mobility_attempts[band]
            walk = f"{(plan.mobility_successes[band]+2)/(attempts+2):.0%}" if attempts else "?"
            recurring = sum(len(days) >= 2 for days in plan.phase_days.values())
            goal_text = (f"{goal.cue} {goal.cell} | {'probe' if goal.action < 0 else env.action_names[goal.action]} | "
                         f"route {len(plan.route)} steps" if goal else "none")
            prediction = b.forecast((e.hunger, e.thirst, e.fatigue))
            forecast_text = " / ".join(f"{n:.0%}" if k >= 6 else "?" for n,k in zip(prediction,b.rate_samples))
            person_status = (f"{b.name} | {b.decisions:,} decisions | {last}\n"
                         f"Hunger {e.hunger:.0%} | thirst {e.thirst:.0%} | energy {e.energy:.0%}\n"
                         f"{'DEAD' if not e.alive else 'ASLEEP' if e.sleeping else 'TIRED' if e.energy <= TIRED_ENERGY else 'AWAKE'}"
                         f" | {e.resting_on or 'active'} | sleep {env.rest_counters[i]['sleep_ticks']*METABOLIC_MINUTES_PER_TICK} min\n"
                         f"Body {env.core_temperatures[i]:.1f} C | thermal discomfort {env.discomfort(i):.0%} | local {env.local_temperature(e.position):.1f} C\n"
                         f"Health {e.health:.0%} | curiosity {b.drives.curiosity:.0%} | acute fear {fear['level']:.0%}\n"
                         f"Expected fear {plan.anticipated:.0%} | felt safety {plan.safety:.0%} | relief {plan.relief:.0%}\n"
                         f"Joy {plan.emotions['joy']:.0%} | satisfaction {plan.emotions['satisfaction']:.0%} | frustration {plan.emotions['frustration']:.0%} | sadness {plan.emotions['sadness']:.0%}\n"
                         f"Confidence {plan.emotions['confidence']:.0%} | hope {plan.emotions['hope']:.0%} | surprise {plan.emotions['surprise']:.0%}\n"
                         f"Invites {plan.stats['social_invitations']} | shown {plan.stats['social_successful_demonstrations']} | imitation {plan.stats['learning_possible_first_imitation']} | later use {plan.stats['learning_later_independent_application']}\n"
                         f"Material cavities {plan.stats['technology_self_created_cavity']} | tested {plan.stats['technology_self_worked_container_validated']} | joins {plan.stats['technology_self_joined_material']}\n"
                         f"Threat: {fear['threat_species'] or '-'} ({fear['source']}) | " 
                         f"learned {', '.join(fear['learned_associations']) or 'none'} | flight decisions {plan.stats['flight_decisions']}\n"
                         f"Intimacy {e.intimacy_need:.0%} | offspring {e.offspring_need:.0%} | attachment {e.attachment_need:.0%}\n"
                         f"Vision {env.vision_range(e.position)*CELL:.1f} m | smoke {env.smoke_at(e.position):.0%} | sight: {sight} | hearing: {hearing}\n"
                         f"Food: {cue_text(e.resource_cues[0])} | water: {cue_text(e.resource_cues[1])}\n"
                         f"Eaten {contacts['food_eaten']} | drunk {contacts['water_drunk']} | memory {len(e.memory.cells)} cells\n"
                         f"Target {label(target)} | hand {label(held)} | height {env.elevation[i]:.1f} m\n"
                         f"Inspected {effects['inspected']} | nuts opened {effects['nuts_opened']} | "
                         f"fruit/nut eaten {effects['fruit_eaten']+effects['nut_eaten']} | witnessed {sum(env.witnessed[i].values())}\n"
                         f"Shelter: {'inside' if e.position in env.shelter else 'known' if env.shelter_known[i] else 'unknown'} | "
                         f"cat touches {env.fauna_contacts[i]['cat_touched']} | lion attacks {env.fauna_contacts[i]['lion_attacks']}\n"
                         f"Watch {env.social_contacts[i]['watch_successes']} | witnessed food/water "
                         f"{env.social_contacts[i]['witnessed_food']}/{env.social_contacts[i]['witnessed_water']} | "
                         f"danger sites {sum(p.attacks > 0 for p in community.places.values())} | safe estimates {sum(p.safety >= .35 for p in community.places.values())}\n"
                         f"Food deposited {community.counters['food_portions_deposited']} | water filled / stored {env.water_individuals[i]['filled_ml']}/{env.water_individuals[i]['water_deposited_in_shelter_ml']} ml\n"
                         f"Refuge estimates {sum(s >= .4 for _,s,_,_,_ in env.adaptation[i].assessments)} | blocked passages seen/heard {causal.counters['visible_barrier_attempts']}/{causal.counters['audible_barrier_attempts']} | access failures {env.adaptation[i].counters['observed_access_failures']}\n"
                         f"Forecast H/T/F +150 min: {forecast_text} | sound wakes {env.foresight_counters[i]['sound_wakings']}\n"
                         f"Defense {env.postures[i]} | caution {env.survival[i].alert:.0%} | injury {env.survival[i].injury:.0%} | sprint {env.survival[i].counters['sprint_steps']*CELL:.0f} m\n"
                         f"Reserve food/water {plan.stats['reserve_food_deposits']+plan.stats['affect_food_portions_confirmed']}/{plan.stats['reserve_water_deposits_ml']} ml | Plan ({plan.last_decision_mode}): {goal_text}\n"
                         f"Learned risk regions {len(plan.encounters)} | time patterns {recurring} | walk estimate {walk} ({attempts} samples)\n"
                         f"Counter {response['counter_successes']}/{response['counter_attempts']} | recovery HP {response['health_recovered']:.0%} / injury {response['injury_recovered']:.0%}\n"
                         f"Chain plans {plan.stats['sequence_multistep_plans']} | outcomes {plan.stats['sequence_successful_outcomes']} | cycles {plan.stats['sequence_reversible_cycles']} | need trials {plan.stats['need_probe_attempts']} / {plan.stats['need_probe_relief']} relief")
            fitted,scale = fit_panel(person_status,self.getAspectRatio())
            text.setText(fitted)
            text.setScale(scale)
        labels = []
        for event in list(env.events)[-3:]:
            actor = names[event["actor"]] if event["actor"] is not None else event.get("animal", "Both").capitalize()
            target = f" > {names[event['target']]}" if event["target"] is not None else ""
            object_label = f" ({event['object_kind']} #{event['object_id']})" if "object_kind" in event else ""
            if event.get("animal") and event["actor"] is not None:
                object_label += f" ({event['animal']})"
            volume = f" {event['water_ml']} ml" if "water_ml" in event else ""
            labels.append(f"{event['tick']:>4}  {actor}: {event['kind'].replace('_', ' ')}{target}{object_label}{volume}")
        display,scale=fit_panel("\n".join(labels),self.getAspectRatio(),top=.39,bottom=1.40,maximum=.027,columns=72)
        self.events.setText(display)
        self.events.setScale(scale)

    def update_lighting(self,climate):
        light = climate["daylight"]
        ambient = climate.get("outdoor_light",light)
        self.ambient_light.setColor((.006+.48*ambient,.008+.48*ambient,.012+.46*ambient,1.))
        self.sun_light.setColor((.78*light,.74*light,.65*light,1.))
        hour=climate["hour"]
        self.sun_node.setHpr((hour-12.)*15.,-max(0.,light*70.),0.)
        self.setBackgroundColor(.015+.27*light,.025+.39*light,.045+.52*light,1.)
        env = self.pair.env
        flames=sorted(env.all_fires(),key=lambda f:-env.fire_strength(f))[:8]
        active={f.id for f in flames}
        for oid in self.fire_lights.keys()-active:
            node=self.fire_lights.pop(oid)
            self.render.clearLight(node)
            node.removeNode()
        for f in flames:
            if f.id not in self.fire_lights:
                lamp=PointLight(f"fire-light-{f.id}")
                lamp.setColor((1.,.42,.10,1.))
                lamp.setAttenuation((1.,.13,.14))
                node=self.render.attachNewNode(lamp)
                self.fire_lights[f.id]=node
                self.render.setLight(node)
            strength = env.fire_strength(f)
            self.fire_lights[f.id].node().setColor((strength,.42*strength,.10*strength,1.))
            self.fire_lights[f.id].setPos(f.cell[0]*CELL,f.cell[1]*CELL,1. if f.holder is not None else .45)

    def typing_prophet(self):
        return self.prophet_panel is not None and self.prophet_panel.editing

    def escape_pressed(self):
        if self.prophet_panel is not None and self.prophet_panel.visible:
            self.prophet_panel.close()
        else:
            self.userExit()

    def toggle_live(self):
        if self.typing_prophet() or self.pair.env.finished:
            return
        if not self.done and self.start is not None and self.live:
            now = time.perf_counter()
            self.frames.append(max(1e-9, now-self.last))
            self.finish(now, reason="paused_by_observer")
            self.live = False
        else:
            self.live = not self.live
        self.next_tick = None
        self.refresh("Observation paused" if not self.live else "Live observation | no reset")

    def change_speed(self):
        if self.typing_prophet() or not self.done:
            return
        intervals = (TICK_INTERVAL, .10, .03, 0.)
        index = min(range(len(intervals)), key=lambda i: abs(intervals[i]-self.tick_interval))
        self.tick_interval = intervals[(index+1)%len(intervals)]
        self.next_tick = None
        mode = f"{self.tick_interval:.2f} s/tick" if self.tick_interval else "one tick per frame"
        self.help.setText(f"F speed: {mode} | 1 Adam | 2 Eva | Home overview | Space pause | Esc"+(" | P Eva" if self.prophet_panel else ""))

    def overview_camera(self):
        center = (self.pair.env.min_cell+(self.pair.env.size-1)/2)*CELL
        scale = self.pair.env.size/9.
        self.camera.setPos(center, center-23*scale, 17*scale)
        self.camera.lookAt(center, center, 0)

    def select_person(self, index):
        if self.typing_prophet():
            return
        self.follow = index
        self.view_distance = 2.8
        self.orbit = 0.
        if index is None:
            self.overview_camera()
        else:
            self.update_camera()

    def zoom(self, factor):
        if self.typing_prophet():
            return
        if self.follow is not None:
            self.view_distance = min(12., max(.65, self.view_distance*factor))

    def rotate(self, delta):
        if self.typing_prophet():
            return
        if self.follow is not None:
            self.orbit += delta

    def update_camera(self):
        if self.follow is None:
            return
        actor = self.arena.people[self.follow].actor
        x, y, z = actor.getPos()
        angle = radians(-actor.getH())+self.orbit
        distance = self.view_distance
        height = 1.52 if distance < 1.3 else 1.03
        self.camera.setPos(x+sin(angle)*distance, y+cos(angle)*distance, z+height+.18)
        self.camera.lookAt(x, y, z+height)

    def finish(self, now, reason="measurement_complete"):
        if self.report_future is not None or self.done:
            return
        cpu = time.process_time()-self.cpu_start
        rss_after, peak_after = memory_bytes()
        graphics = frame_statistics(self.frames)
        gsg = self.win.getGsg()
        for field, method in (("renderer", "getDriverRenderer"), ("vendor", "getDriverVendor")):
            getter = getattr(gsg, method, None)
            graphics[field] = str(getter()) if getter is not None else None
        graphics.update(width=self.win.getXSize(), height=self.win.getYSize(),
                        world_tick_interval_seconds=self.tick_interval, world_ticks_per_update=1,
                        measurement_end_reason=reason, sync_video_requested=False,
                        human_triangles=[p.mesh.triangle_count for p in self.arena.people],
                        human_vertices=[len(p.mesh.vertices) for p in self.arena.people],
                        cached_pose_meshes_per_person=11,
                        geometry_preparation_seconds=self.preparation_seconds,
                        window_creation_seconds=self.window_creation_seconds, viewer_revision=self.viewer_revision,
                        max_simulation_tick_ms=self.max_simulation_tick_ms,
                        report_execution="separate_process_snapshot",
                        interactive_prophet=self.prophet_panel is not None)
        self.done = True
        self.next_tick = None
        self.help.setText("F speed | 1 Adam | 2 Eva | Home overview | Wheel zoom | Arrows orbit | Space pause | Esc"+(" | P Eva" if self.prophet_panel else ""))
        try:
            captured = deepcopy(self.pair)
            self.jobs = ReportWorker()
            self.report_started = time.perf_counter()
            self.report_future = self.jobs.submit(finish_graphical_report,
                self.output, captured, self.decisions,
                now-self.start, cpu, *self.memory_before, self.rss_start, rss_after,
                peak_after, graphics)
            print(f"Genesis V{self.viewer_revision} | measurement captured | F available | report evaluating in separate process",flush=True)
        except Exception as error:
            self.report_error = str(error)
            traceback.print_exc()
        self.refresh("Measurement complete | live observation")

    def poll_report(self):
        if self.report_future is None or not self.report_future.done():
            return False
        future, self.report_future = self.report_future, None
        try:
            self.report = future.result()
            print(f"Genesis V{self.viewer_revision} | report completed in {time.perf_counter()-self.report_started:.2f} s",flush=True)
        except Exception as error:
            self.report_error = str(error)
            traceback.print_exc()
        return True

    def update(self, task):
        now = time.perf_counter()
        if self.poll_report():
            self.refresh("Live observation | no reset" if self.live else "Observation paused")
        if self.prophet_panel is not None:
            self.prophet_panel.refresh()
            if self.prophet_panel.editing:
                return task.cont
        if self.warmup > 0:
            self.warmup -= 1
            return task.cont
        if not self.live:
            self.update_camera()
            return task.cont
        if not self.done:
            if self.start is None:
                self.rss_start, _ = memory_bytes()
                self.start = self.last = time.perf_counter()
                self.cpu_start = time.process_time()
            else:
                self.frames.append(max(1e-9, now-self.last))
                self.last = now
                if self.steps >= self.decisions or self.pair.env.finished:
                    reason = "both_died" if self.pair.env.finished else "measurement_complete"
                    self.finish(now, reason)
                    return task.cont
        if self.pair.env.finished:
            self.live = False
            self.arena.update(now, animate=True, tick_interval=self.tick_interval)
            self.refresh("Both individuals died - world preserved; no automatic restart")
        else:
            if self.next_tick is None or now >= self.next_tick:
                tick_started = time.perf_counter()
                if self.pair.tick():
                    self.steps += 1
                self.max_simulation_tick_ms = max(self.max_simulation_tick_ms, (time.perf_counter()-tick_started)*1000.)
                self.next_tick = now+self.tick_interval
                if self.done:
                    self.refresh("Live observation | no reset")
                else:
                    elapsed = max(.001, now-self.start)
                    self.refresh(f"3D measurement | {self.steps:,}/{self.decisions:,} ticks | "
                                 f"{len(self.frames)/elapsed:.0f} FPS")
            self.arena.update(now, animate=True, tick_interval=self.tick_interval)
        self.update_camera()
        return task.cont


    def close_background(self):
        if getattr(self, "jobs", None) is not None:
            if self.report_future is not None and not self.report_future.done():
                print(f"Genesis V{self.viewer_revision} | window closed | finishing report in console...",flush=True)
            self.jobs.close()
            self.jobs = None
            self.poll_report()

    def destroy(self):
        try:
            super().destroy()
        finally:
            self.close_background()


def run_graphical_benchmark(output, memory_before, gravity=G, seeds=None, prophet=False):
    viewer = LifeViewer(output, memory_before, gravity=gravity, seeds=seeds, prophet=prophet)
    try:
        viewer.run()
    finally:
        try:
            viewer.output.mkdir(parents=True, exist_ok=True)
            observation = live_observation(viewer.pair, viewer.output.name)
            observation["viewer"] = {"revision":viewer.viewer_revision,
                                     "geometry_preparation_seconds":viewer.preparation_seconds,
                                     "window_creation_seconds":viewer.window_creation_seconds,
                                     "max_simulation_tick_ms":viewer.max_simulation_tick_ms,
                                     "report_at_close":"pending" if viewer.report_future is not None else
                                     "complete" if viewer.report is not None else "failed" if viewer.report_error else "not-started"}
            (viewer.output/"observation.json").write_text(json.dumps(observation, indent=2), encoding="utf-8")
            for subject in viewer.subjects:
                name = subject.bot.name.lower()
                (viewer.output/(name+"-live-model.json")).write_text(
                    json.dumps(subject.bot.snapshot(), separators=(",", ":"), allow_nan=False), encoding="utf-8")
            print(f"Final observation: {viewer.output.joinpath('observation.json').resolve()}", flush=True)
        finally:
            viewer.destroy()
    if viewer.report is None:
        print("3D benchmark interrupted or report failed; no new complete 3D report was written.", flush=True)
