from math import cos, sin, pi, radians, hypot
import time
import numpy as np
from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (
    AmbientLight, ClockObject, DirectionalLight, Fog, Geom, GeomNode,
    GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter, Point3,
    TextNode, WindowProperties, Shader, loadPrcFileData,
)
from .inhabitant import LocalRegion, ManualPerson, archaic_adam, archaic_eva, place_eva, eye_start, LOCAL_STEP, BODY_HEIGHT, EVA_HEIGHT
from .viewer import ground_texture


def terrain_geometry(region,radius,step,inner=0.):
    vertices,colors = region.grid(radius,step)
    rows,cols=vertices.shape[:2]
    data=GeomVertexData('local terrain',GeomVertexFormat.getV3c4t2(),Geom.UHStatic)
    data.setNumRows(rows*cols)
    pos=GeomVertexWriter(data,'vertex')
    col=GeomVertexWriter(data,'color')
    tex=GeomVertexWriter(data,'texcoord')
    for p,c in zip(vertices.reshape(-1,3),colors.reshape(-1,3)):
        pos.addData3f(*map(float,p))
        col.addData4f(*map(float,c),1.)
        tex.addData2f(float(p[0])*.65,float(p[1])*.65)
    faces=GeomTriangles(Geom.UHStatic)
    if rows*cols>65535:
        faces.setIndexType(Geom.NTUint32)
    for y in range(rows-1):
        for x in range(cols-1):
            if inner and abs(float(vertices[y,x,0])+step/2)<inner and abs(float(vertices[y,x,1])+step/2)<inner:
                continue
            a=y*cols+x
            faces.addVertices(a,a+1,a+cols)
            faces.addVertices(a+1,a+cols+1,a+cols)
    geom=Geom(data)
    geom.addPrimitive(faces)
    node=GeomNode('terrain')
    node.addGeom(geom)
    return node


class SceneryBatch:
    def __init__(self):
        self.points=[]
        self.colors=[]
        self.faces=[]

    def vertex(self,p,c):
        i=len(self.points)
        self.points.append(p)
        self.colors.append(tuple(max(0.,min(1.,v)) for v in c))
        return i

    def tube(self,start,end,r0,r1,color,sides=7):
        start,end=np.asarray(start),np.asarray(end)
        axis=end-start
        axis=axis/max(1e-8,np.linalg.norm(axis))
        cross=np.cross(axis,(0.,1.,0.)) if abs(axis[1])<.9 else np.cross(axis,(1.,0.,0.))
        cross/=np.linalg.norm(cross)
        other=np.cross(axis,cross)
        offset=len(self.points)
        for p,r in ((start,r0),(end,r1)):
            for i in range(sides):
                direction=cos(2*pi*i/sides)*cross+sin(2*pi*i/sides)*other
                shade=.76+.31*max(0.,float(direction@np.asarray((-.7,.45,.5))))
                self.vertex(p+direction*r,tuple(k*shade for k in color))
        for i in range(sides):
            j=(i+1)%sides
            self.faces.extend(((offset+i,offset+j,offset+sides+j),(offset+i,offset+sides+j,offset+sides+i)))

    def ellipsoid(self,center,scale,color,rng,sides=7,rings=4,rough=.12):
        cx,cy,cz=center
        rx,ry,rz=scale
        start=len(self.points)
        for ring in range(rings+1):
            theta=pi*ring/rings
            for i in range(sides):
                phi=2*pi*i/sides
                a,b,c=sin(theta)*cos(phi),sin(theta)*sin(phi),cos(theta)
                jitter=1.+rough*rng.uniform(-1.,1.) if 0<ring<rings else 1.
                shade=(.74+.28*max(0.,-.48*a+.30*b+.82*c))*rng.uniform(.90,1.10)
                self.vertex((cx+rx*a*jitter,cy+ry*b*jitter,cz+rz*c*jitter),tuple(k*shade for k in color))
        for j in range(rings):
            for i in range(sides):
                a=start+j*sides+i
                b=start+j*sides+(i+1)%sides
                self.faces.extend(((a,a+sides,b),(b,a+sides,b+sides)))

    def node(self,name):
        data=GeomVertexData(name,GeomVertexFormat.getV3c4(),Geom.UHStatic)
        data.setNumRows(len(self.points))
        pos,col=GeomVertexWriter(data,'vertex'),GeomVertexWriter(data,'color')
        for p,c in zip(self.points,self.colors):
            pos.addData3f(*map(float,p))
            col.addData4f(*map(float,c),1.)
        faces=GeomTriangles(Geom.UHStatic)
        if len(self.points)>65535:
            faces.setIndexType(Geom.NTUint32)
        for face in self.faces:
            faces.addVertices(*face)
        geom=Geom(data)
        geom.addPrimitive(faces)
        node=GeomNode(name)
        node.addGeom(geom)
        return node


def scenery_geometry(region):
    trees=SceneryBatch()
    rocks=SceneryBatch()
    grass=SceneryBatch()
    for obj in region.obstacles:
        rng=np.random.default_rng(obj.seed)
        x,y,z,r,h=obj.x,obj.y,obj.z,obj.radius,obj.height
        if obj.kind=='rock':
            rock_color=tuple(np.asarray((.37,.35,.30))*rng.uniform(.82,1.14))
            rocks.ellipsoid((x,y,z+h*.28),(r,r*rng.uniform(.72,1.0),h*.70),rock_color,rng,rough=.32)
            continue
        detail=hypot(x,y)<95.
        bark=tuple(np.asarray((.34,.25,.16))*rng.uniform(.78,1.15))
        leaf=tuple(np.asarray((.29,.40,.16))*rng.uniform(.73,1.18))
        lean=rng.uniform(-.24,.24,2)
        end=(x+lean[0],y+lean[1],z+h*.77)
        trees.tube((x,y,z-.08),end,r,r*.25,bark,8 if detail else 6)
        width=h*rng.uniform(.20,.29)
        for i in range(5 if detail else 3):
            angle=i*2*pi/(5 if detail else 3)+rng.uniform(-.4,.4)
            a,b=cos(angle),sin(angle)
            center=(x+a*width*.66,y+b*width*.66,z+h*rng.uniform(.65,.84))
            if detail:
                trees.tube((x,y,z+h*.40),center,r*.44,r*.08,bark,5)
            trees.ellipsoid(center,(width*.83,width*.72,h*.19),leaf,rng,8 if detail else 5,4 if detail else 3,rough=.27)
        trees.ellipsoid((end[0],end[1],z+h*.91),(width*.73,width*.66,h*.16),leaf,rng,8 if detail else 5,4 if detail else 3,rough=.24)
    rng=np.random.default_rng(region.seed+317)
    for span,spacing,density in ((region.radius,4.,.70),(min(42.,region.radius),.9,.76)):
        axis=np.arange(-span+.5,span-.5,spacing)
        x,y=np.meshgrid(axis,axis)
        x=x.ravel()+rng.uniform(-spacing*.40,spacing*.40,x.size)
        y=y.ravel()+rng.uniform(-spacing*.40,spacing*.40,y.size)
        _,biome=region.sample(x,y)
        mask=(biome>1)&(rng.random(len(x))<density)
        x,y=x[mask],y[mask]
        z=region.ground(x,y)
        for a,b,c in zip(x,y,z):
            h=rng.uniform(.12,.42)
            tint=rng.uniform(.78,1.24)
            shade=(.30*tint,.38*tint,.13*tint)
            for i in range(3):
                angle=rng.uniform(0.,2*pi)
                w=rng.uniform(.035,.075)
                dx,dy=cos(angle)*w,sin(angle)*w
                k=grass.vertex((a-dx,b-dy,c),tuple(v*.68 for v in shade))
                grass.vertex((a+dx,b+dy,c),tuple(v*.68 for v in shade))
                grass.vertex((a+dx*2.7,b+dy*2.7,c+h*rng.uniform(.7,1.)),shade)
                grass.faces.append((k,k+1,k+2))
    return trees.node('trees'),rocks.node('stones'),grass.node('grass')


def skin_shader():
    vertex="""#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat4 p3d_ViewMatrix;
uniform mat3 p3d_NormalMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec4 p3d_Color;
out vec3 normalView;
out vec3 positionView;
out vec3 localPosition;
out vec3 sunlight;
out vec4 bodyColor;
void main() {
    normalView=normalize(p3d_NormalMatrix*p3d_Normal);
    positionView=(p3d_ModelViewMatrix*p3d_Vertex).xyz;
    localPosition=p3d_Vertex.xyz;
    sunlight=normalize(mat3(p3d_ViewMatrix)*vec3(-0.43,-0.48,0.76));
    bodyColor=p3d_Color;
    gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;
}
"""
    fragment="""#version 130
in vec3 normalView;
in vec3 positionView;
in vec3 localPosition;
in vec3 sunlight;
in vec4 bodyColor;
out vec4 fragmentColor;
float grain(vec3 p) {
    return fract(sin(dot(mod(p,289.0),vec3(12.9898,78.233,37.719)))*43758.5453);
}
void main() {
    vec3 n=normalize(normalView);
    vec3 light=normalize(sunlight);
    vec3 eye=normalize(-positionView);
    vec3 halfVector=normalize(light+eye);
    float r=max(max(bodyColor.r,bodyColor.g),bodyColor.b);
    float skin=smoothstep(.10,.19,r)*(1.0-smoothstep(.54,.72,r));
    float pore=grain(floor(localPosition*1600.0));
    float mottling=1.0+skin*(pore-.5)*.045;
    vec3 base=pow(clamp(bodyColor.rgb,0.0,1.0),vec3(2.2))*mottling;
    float diffuse=max(0.0,dot(n,light));
    float specular=pow(max(0.0,dot(n,halfVector)),42.0)*diffuse;
    float shine=mix(.004,.012,skin)+.015*smoothstep(.55,.75,r);
    vec3 lit=base*(vec3(.55,.58,.63)+diffuse*vec3(.80,.73,.60))+specular*shine;
    fragmentColor=vec4(pow(clamp(lit,0.0,1.0),vec3(1.0/2.2)),1.0);
}
"""
    return Shader.make(Shader.SL_GLSL,vertex,fragment)


def person_geometry(mesh,points,head_threshold):
    points=points.copy()
    points[:,2]-=points[:,2].min()
    normals=mesh.normals(points)
    data=GeomVertexData('adult body',GeomVertexFormat.getV3n3c4(),Geom.UHStatic)
    data.setNumRows(len(points))
    v,n,c=(GeomVertexWriter(data,key) for key in ('vertex','normal','color'))
    for point,normal,color in zip(points,normals,mesh.colors):
        v.addData3f(*map(float,point))
        n.addData3f(*map(float,normal))
        c.addData4f(*map(float,color))
    head_mask=(mesh.vertices[:,1]>head_threshold)[mesh.triangles].any(axis=1)
    nodes=[]
    for name,mask in (('body',~head_mask),('head',head_mask)):
        primitive=GeomTriangles(Geom.UHStatic)
        for face in mesh.triangles[mask]:
            primitive.addVertices(*map(int,face))
        geom=Geom(data)
        geom.addPrimitive(primitive)
        node=GeomNode(name)
        node.addGeom(geom)
        nodes.append(node)
    eye=points[eye_start(mesh):].mean(axis=0)
    return nodes,tuple(map(float,eye))


def prepare_region(world):
    region=LocalRegion(world)
    grounds=[terrain_geometry(region,region.radius,LOCAL_STEP)]
    radius=region.radius
    while radius*2<=region.far_radius:
        next_radius=radius*2
        grounds.append(terrain_geometry(region,next_radius,max(8.,radius/32),radius))
        radius=next_radius
    scenery=scenery_geometry(region)
    mesh=archaic_adam()
    threshold=float(mesh.vertices[eye_start(mesh):,1].mean())-.125
    poses=[person_geometry(mesh,mesh.pose(),threshold)]
    poses.extend(person_geometry(mesh,mesh.pose(2*pi*i/8,walking=True),threshold) for i in range(8))
    eva=archaic_eva()
    eva_threshold=float(eva.vertices[eye_start(eva):,1].mean())-.125
    eva_pose=person_geometry(eva,eva.pose(),eva_threshold)
    return region,grounds,scenery,poses,eva_pose


class InhabitantViewer(ShowBase):
    def __init__(self,world):
        start=time.perf_counter()
        print('Genesis | Preparing local terrain and two adult body meshes...',flush=True)
        self.region,grounds,scenery,poses,eva_pose=prepare_region(world)
        self.companion=place_eva(self.region)
        self.person=ManualPerson(self.region,heading=(self.companion.heading+180.)%360.,companion=self.companion)
        print(f'Genesis | Geometry prepared in {time.perf_counter()-start:.2f} s | opening window',flush=True)
        loadPrcFileData('', 'window-title Genesis | World v1.1 - Adam and Eva\nwin-size 1440 900\nshow-frame-rate-meter false\n')
        super().__init__()
        self.disableMouse()
        self.camLens.setFov(87.)
        self.camLens.setNearFar(.025,18000.)
        self.setBackgroundColor(.58,.71,.83,1.)
        self.scenery=self.render.attachNewNode('Genesis local geography')
        self.scenery.setLightOff()
        self.fog=Fog('Distance haze')
        self.fog.setColor(.61,.72,.81)
        self.fog.setExpDensity(.0010)
        self.scenery.setFog(self.fog)
        texture=ground_texture()
        for geom in grounds:
            node=self.scenery.attachNewNode(geom)
            node.setTexture(texture)
        for geom in scenery:
            self.scenery.attachNewNode(geom).setTwoSided(True)
        ambient=AmbientLight('sky light')
        ambient.setColor((.75,.77,.79,1.))
        sun=DirectionalLight('daylight')
        sun.setColor((.93,.88,.79,1.))
        light=self.render.attachNewNode(sun)
        light.setHpr(140,-42,0)
        self.actor=self.render.attachNewNode('Adam | manual body')
        ambient_node=self.render.attachNewNode(ambient)
        self.actor.setLight(ambient_node)
        self.actor.setLight(light)
        self.actor.setTwoSided(True)
        material=skin_shader()
        self.actor.setShader(material)
        self.eva_actor=self.render.attachNewNode('Eva | stationary body')
        self.eva_actor.setLight(ambient_node)
        self.eva_actor.setLight(light)
        self.eva_actor.setShader(material)
        self.eva_actor.setTwoSided(True)
        for node in eva_pose[0]:
            self.eva_actor.attachNewNode(node)
        self.eva_actor.setPos(*self.companion.feet)
        self.eva_actor.setH(self.companion.heading)
        self.poses=[]
        self.eyes=[]
        for (body,head),eye in poses:
            frame=self.actor.attachNewNode('pose')
            frame.attachNewNode(body)
            head=frame.attachNewNode(head)
            frame.hide()
            self.poses.append((frame,head))
            self.eyes.append(eye)
        self.frame=0
        self.mode=0
        self.keys=set()
        self.mouse_look=False
        self.hud=True
        self.last_hud=-1.
        self.header=OnscreenText(text='',parent=self.a2dTopLeft,pos=(.045,-.06),scale=.044,fg=(.97,.98,.96,1),shadow=(0,0,0,.9),align=TextNode.ALeft,mayChange=True)
        self.info=OnscreenText(text='',parent=self.a2dTopLeft,pos=(.045,-.125),scale=.033,fg=(.97,.98,.96,1),shadow=(0,0,0,.9),align=TextNode.ALeft,mayChange=True)
        self.help=OnscreenText(text='WASD walk | Shift run | Arrows look | M mouse look | V view body / eyes | H HUD | Esc exit',parent=self.a2dBottomLeft,pos=(.045,.055),scale=.032,fg=(.97,.98,.96,1),shadow=(0,0,0,.9),align=TextNode.ALeft)
        for key in ('w','a','s','d','shift','arrow_left','arrow_right','arrow_up','arrow_down'):
            self.accept(key,self._key,[key,True])
            self.accept(key+'-up',self._key,[key,False])
            if key in ('w','a','s','d','arrow_left','arrow_right','arrow_up','arrow_down'):
                self.accept('shift-'+key,self._key,[key,True])
                self.accept('shift-'+key+'-up',self._key,[key,False])
        self.accept('v',self.cycle_view)
        self.accept('m',self.toggle_mouse)
        self.accept('h',self.toggle_hud)
        self.accept('escape',self.userExit)
        self.accept('window-event',self._window_event)
        self._update_camera()
        self.taskMgr.add(self.update,'manual-inhabitant')
        print(f'Genesis World v1.1 | Adam (manual, {BODY_HEIGHT:.2f} m) | Eva (stationary, {EVA_HEIGHT:.2f} m) | no AI | {self.region.radius*2:.0f} m local walking area',flush=True)

    def _key(self,key,down):
        if down:
            self.keys.add(key)
        else:
            self.keys.discard(key)

    def _window_event(self,window):
        if window==self.win and hasattr(window,'getProperties') and not window.getProperties().getForeground():
            self.keys.clear()
            if self.mouse_look:
                self.toggle_mouse()

    def toggle_mouse(self):
        if not hasattr(self.win,'requestProperties') or not hasattr(self.win,'movePointer'):
            return
        self.mouse_look=not self.mouse_look
        props=WindowProperties()
        props.setCursorHidden(self.mouse_look)
        self.win.requestProperties(props)
        if self.mouse_look:
            self.win.movePointer(0,self.win.getXSize()//2,self.win.getYSize()//2)

    def toggle_hud(self):
        self.hud=not self.hud
        for label in (self.header,self.info,self.help):
            label.show() if self.hud else label.hide()

    def cycle_view(self):
        self.mode=(self.mode+1)%3
        self._update_camera()
        self.last_hud=-1.

    def _update_camera(self):
        p=self.person
        phase=int(p.distance/1.35*8.)%8
        frame=1+phase if p.speed>.08 else 0
        if frame!=self.frame:
            self.poses[self.frame][0].hide()
        self.frame=frame
        self.poses[frame][0].show()
        if self.mode==0:
            self.poses[frame][1].hide()
        else:
            self.poses[frame][1].show()
        self.actor.setPos(*p.feet)
        self.actor.setH(p.heading)
        eye=self.eyes[frame]
        if self.mode==0:
            neck_y,neck_z=.025,eye[2]-.16
            tilt=radians(max(-54.,min(38.,p.pitch)))
            dy,dz=eye[1]+.016-neck_y,eye[2]-neck_z
            pos=self.render.getRelativePoint(self.actor,Point3(0.,neck_y+dy*cos(tilt)-dz*sin(tilt),neck_z+dy*sin(tilt)+dz*cos(tilt)))
            self.camera.setPos(pos)
            self.camera.setHpr(p.heading,p.pitch,0.)
        else:
            side=-1. if self.mode==1 else 1.
            offset=Point3(0.,side*2.35,1.65)
            pos=self.render.getRelativePoint(self.actor,offset)
            ground=float(self.region.ground(pos.x,pos.y))
            pos.z=max(pos.z,ground+.4)
            self.camera.setPos(pos)
            self.camera.lookAt(self.render.getRelativePoint(self.actor,Point3(0.,0.,1.04)))

    def update(self,task):
        dt=min(.10,max(0.,ClockObject.getGlobalClock().getDt()))
        yaw=65*dt*(('arrow_left' in self.keys)-('arrow_right' in self.keys))
        pitch=65*dt*(('arrow_up' in self.keys)-('arrow_down' in self.keys))
        if self.mouse_look and self.win.hasPointer(0):
            x,y=self.win.getXSize()//2,self.win.getYSize()//2
            pointer=self.win.getPointer(0)
            yaw-=.11*(pointer.getX()-x)
            pitch-=.11*(pointer.getY()-y)
            self.win.movePointer(0,x,y)
        p=self.person
        p.look(yaw,pitch)
        p.move(int('w' in self.keys)-int('s' in self.keys),int('d' in self.keys)-int('a' in self.keys),dt,'shift' in self.keys)
        self._update_camera()
        if self.last_hud<0 or task.time-self.last_hud>.18:
            self.last_hud=task.time
            mode=('Eyes','Body - behind','Body - front')[self.mode]
            x,y=self.region.global_xy(p.x,p.y)
            self.header.setText('GENESIS / ADAM')
            self.info.setText(f'{mode} | Manual | No AI\nX {float(x):+.5f} km   Y {float(y):+.5f} km\nElevation {self.region.origin_elevation+p.feet[2]:.1f} m | speed {p.speed:.2f} m/s')
        return task.cont
