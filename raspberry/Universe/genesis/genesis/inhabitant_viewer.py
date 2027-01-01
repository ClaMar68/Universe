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
from .habitat import starting_region, HabitatRegion
from .solar import calendar_time, sun_state, season_name, light_colors, DAY_SECONDS


def terrain_geometry(region,radius,step,inner=0.):
    vertices,colors=region.grid(radius,step)
    rows,cols=vertices.shape[:2]
    dx=float(vertices[0,1,0]-vertices[0,0,0])
    x=vertices[:-1,:-1,0]+dx/2
    y=vertices[:-1,:-1,1]+dx/2
    omit=(abs(x)<inner)&(abs(y)<inner) if inner else np.zeros(x.shape,bool)
    refine=np.zeros(x.shape,bool)
    subdivisions=1
    if isinstance(region,HabitatRegion) and dx>4.:
        s,n=region.coordinates_sn(x,y)
        d=region.river_distance(x,y)
        refine=(d<region.site.river_width_m/2+dx*2.2+16.)&~omit
        subdivisions=int(np.ceil(dx/min(4.,max(2.,region.site.river_width_m/6.))))
    ry,rx=np.nonzero(refine)
    n=len(ry)
    count=(subdivisions+1)**2
    fine_points=np.empty((0,3))
    fine_colors=np.empty((0,3))
    if n:
        uv=np.linspace(0.,1.,subdivisions+1)
        u,v=np.meshgrid(uv,uv)
        xx=vertices[ry,rx,0,None,None]+u*dx
        yy=vertices[ry,rx,1,None,None]+v*dx
        zz=region.elevation(xx,yy)
        h00=vertices[ry,rx,2,None,None]
        h10=vertices[ry,rx+1,2,None,None]
        h01=vertices[ry+1,rx,2,None,None]
        h11=vertices[ry+1,rx+1,2,None,None]
        for j,(iy,ix) in enumerate(zip(ry,rx)):
            if ix>0 and not refine[iy,ix-1] and not omit[iy,ix-1]:
                zz[j,:,0]=(1-uv)*h00[j,0,0]+uv*h01[j,0,0]
            if ix+1<cols-1 and not refine[iy,ix+1] and not omit[iy,ix+1]:
                zz[j,:,-1]=(1-uv)*h10[j,0,0]+uv*h11[j,0,0]
            if iy>0 and not refine[iy-1,ix] and not omit[iy-1,ix]:
                zz[j,0,:]=(1-uv)*h00[j,0,0]+uv*h10[j,0,0]
            if iy+1<rows-1 and not refine[iy+1,ix] and not omit[iy+1,ix]:
                zz[j,-1,:]=(1-uv)*h01[j,0,0]+uv*h11[j,0,0]
        fine_points=np.stack((xx,yy,zz),axis=-1).reshape(-1,3)
        uc,vc=u[None,:,:,None],v[None,:,:,None]
        fine_colors=(colors[ry,rx,None,None,:]*(1-uc)*(1-vc)+colors[ry,rx+1,None,None,:]*uc*(1-vc)+colors[ry+1,rx,None,None,:]*(1-uc)*vc+colors[ry+1,rx+1,None,None,:]*uc*vc)
        sediment=region.river_distance(xx,yy)<region.site.river_width_m/2+5.
        fine_colors[sediment]=np.array((.43,.37,.27))
        fine_colors=fine_colors.reshape(-1,3)
    all_points=np.concatenate((vertices.reshape(-1,3),fine_points))
    all_colors=np.concatenate((colors.reshape(-1,3),fine_colors))
    data=GeomVertexData('local terrain',GeomVertexFormat.getV3c4t2(),Geom.UHStatic)
    data.setNumRows(len(all_points))
    pos=GeomVertexWriter(data,'vertex')
    col=GeomVertexWriter(data,'color')
    tex=GeomVertexWriter(data,'texcoord')
    for p,c in zip(all_points,all_colors):
        pos.addData3f(*map(float,p))
        col.addData4f(*map(float,c),1.)
        tex.addData2f(float(p[0])*.65,float(p[1])*.65)
    faces=GeomTriangles(Geom.UHStatic)
    if len(all_points)>65535:
        faces.setIndexType(Geom.NTUint32)
    for iy,ix in zip(*np.nonzero(~omit&~refine)):
        a=int(iy*cols+ix)
        faces.addVertices(a,a+1,a+cols)
        faces.addVertices(a+1,a+cols+1,a+cols)
    side=subdivisions+1
    for j in range(n):
        base=rows*cols+j*count
        for iy in range(subdivisions):
            for ix in range(subdivisions):
                a=base+iy*side+ix
                faces.addVertices(a,a+1,a+side)
                faces.addVertices(a+1,a+side+1,a+side)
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
    deciduous=SceneryBatch()
    evergreen=SceneryBatch()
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
        leaves=(deciduous if obj.seed%5!=0 else evergreen) if isinstance(region,HabitatRegion) else trees
        lean=rng.uniform(-.24,.24,2)
        end=(x+lean[0],y+lean[1],z+h*.77)
        trees.tube((x,y,z-.08),end,r,r*.25,bark,8 if detail else 6)
        width=h*rng.uniform(.20,.29)
        if region.radius>256. and hypot(x,y)>256.:
            for j in range(3):
                f=.55+j*.17
                w=width*(1-.18*j)
                leaves.ellipsoid((x,y,z+h*f),(w,w*.82,h*.20),leaf,rng,6,3,.18)
            continue
        if isinstance(region,HabitatRegion):
            if leaves is evergreen:
                for layer in range(5 if detail else 4):
                    f=(layer+1)/6.
                    rad=width*(1.12-.85*f)
                    cz=z+h*(.37+.65*f)
                    for j in range(5 if detail else 3):
                        angle=j*2*pi/(5 if detail else 3)+layer*.71
                        a,b=cos(angle),sin(angle)
                        center=(x+a*rad*.70,y+b*rad*.70,cz-rad*.10)
                        trees.tube((x,y,cz+.24),center,r*.22*(1.-f),r*.025,bark,5)
                        leaves.ellipsoid(center,(rad*.69,rad*.58,h*.085),leaf,rng,8 if detail else 6,4,rough=.22)
                leaves.ellipsoid((end[0],end[1],z+h*.90),(width*.36,width*.36,h*.16),leaf,rng,8,5,rough=.19)
                continue
            branch_count=7 if detail else 4
            for i in range(branch_count):
                angle=i*2*pi/branch_count+rng.uniform(-.31,.31)
                a,b=cos(angle),sin(angle)
                start=(x+lean[0]*.45,y+lean[1]*.45,z+h*rng.uniform(.40,.63))
                tip=(x+a*width*rng.uniform(.57,.84),y+b*width*rng.uniform(.57,.84),z+h*rng.uniform(.67,.86))
                trees.tube(start,tip,r*.42,r*.075,bark,6 if detail else 5)
                for j in range(3 if detail else 2):
                    f=(j+1)/(4 if detail else 3)
                    junction=tuple((1.-f)*a0+f*b0 for a0,b0 in zip(start,tip))
                    twig_angle=angle+(-1 if j%2 else 1)*rng.uniform(.32,.91)
                    reach=width*(.72-.33*f)*rng.uniform(.65,1.05)
                    twig=(junction[0]+cos(twig_angle)*reach,junction[1]+sin(twig_angle)*reach,junction[2]+h*rng.uniform(.09,.19))
                    trees.tube(junction,twig,r*.15*(1.-.4*f),r*.023,bark,5)
                    if detail:
                        for k in (-1,1):
                            start2=tuple(.35*a0+.65*b0 for a0,b0 in zip(junction,twig))
                            end2=(twig[0]+cos(twig_angle+k*.70)*reach*.42,twig[1]+sin(twig_angle+k*.70)*reach*.42,twig[2]+h*.07)
                            trees.tube(start2,end2,r*.05,r*.008,bark,4)
                            leaves.ellipsoid(end2,(width*.33,width*.29,h*.087),leaf,rng,8,4,rough=.19)
                    leaves.ellipsoid(twig,(width*.48,width*.42,h*.105),leaf,rng,8 if detail else 6,4,rough=.23)
                leaves.ellipsoid(tip,(width*.43,width*.38,h*.12),leaf,rng,8 if detail else 6,5,rough=.20)
            leaves.ellipsoid((end[0],end[1],z+h*.91),(width*.54,width*.44,h*.14),leaf,rng,10 if detail else 7,5,rough=.19)
            continue
        for i in range(5 if detail else 3):
            angle=i*2*pi/(5 if detail else 3)+rng.uniform(-.4,.4)
            a,b=cos(angle),sin(angle)
            center=(x+a*width*.66,y+b*width*.66,z+h*rng.uniform(.65,.84))
            if detail or leaves is deciduous:
                trees.tube((x,y,z+h*.40),center,r*.44,r*.08,bark,5)
            leaves.ellipsoid(center,(width*.83,width*.72,h*.19),leaf,rng,8 if detail else 5,4 if detail else 3,rough=.27)
        leaves.ellipsoid((end[0],end[1],z+h*.91),(width*.73,width*.66,h*.16),leaf,rng,8 if detail else 5,4 if detail else 3,rough=.24)
    if isinstance(region,HabitatRegion):
        rng=np.random.default_rng(region.seed+442)
        reach=min(2600.,region.far_radius*.48)
        half=region.site.river_width_m/2
        for s in np.arange(-reach,reach,27.):
            if not region.river_active(s):
                continue
            for side in (-1,1):
                for _ in range(2):
                    n=float(region.river_center(s)+side*(half+rng.uniform(14.,100.)))
                    x,y=map(float,region.xy(s+rng.uniform(-6.,6.),n))
                    if max(abs(x),abs(y))<region.radius+12. or not region.dry(x,y):
                        continue
                    z=float(region.elevation(x,y))
                    h=float(rng.uniform(5.5,12.))
                    r=float(rng.uniform(.19,.36))
                    trees.tube((x,y,z-.15),(x,y,z+h*.82),r,r*.13,(.31,.24,.15),5)
                    leaf=tuple(np.array((.23,.33,.13))*rng.uniform(.8,1.15))
                    for layer in (0,1,2):
                        f=.54+layer*.15
                        a=rng.uniform(0,2*pi)
                        width=h*(.25-.045*layer)
                        q=(x+cos(a)*width*.36,y+sin(a)*width*.36,z+h*f)
                        trees.tube((x,y,z+h*(f-.15)),q,r*.3,r*.04,(.31,.24,.15),4)
                        (evergreen if (int(s)+side)%5==0 else deciduous).ellipsoid(q,(width,width*.82,h*.14),leaf,rng,6,3,.22)
    rng=np.random.default_rng(region.seed+317)
    for span,spacing,density in ((region.radius,max(3.,region.radius/85.),.78),(min(85.,region.radius),1.25,.78),(min(32.,region.radius),.60,.73)) if isinstance(region,HabitatRegion) else ((region.radius,4.,.70),(min(42.,region.radius),.9,.76)):
        axis=np.arange(-span+.5,span-.5,spacing)
        x,y=np.meshgrid(axis,axis)
        x=x.ravel()+rng.uniform(-spacing*.40,spacing*.40,x.size)
        y=y.ravel()+rng.uniform(-spacing*.40,spacing*.40,y.size)
        _,biome=region.sample(x,y)
        mask=(biome>1)&(rng.random(len(x))<density)
        if isinstance(region,HabitatRegion):
            mask &= region.surface_mask(x,y)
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
    result=(trees.node('trees'),rocks.node('stones'),grass.node('grass'))
    if isinstance(region,HabitatRegion):
        result+=(deciduous.node('deciduous foliage'),evergreen.node('evergreen foliage'))
    return result


def terrain_season_shader():
    vertex="""#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
in vec2 p3d_MultiTexCoord0;
out vec4 color;
out vec2 uv;
out vec3 localPos;
void main(){
    color=p3d_Color; uv=p3d_MultiTexCoord0; localPos=p3d_Vertex.xyz;
    gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;
}
"""
    fragment="""#version 130
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
uniform float snowCover;
in vec4 color;
in vec2 uv;
in vec3 localPos;
out vec4 fragmentColor;
void main(){
    float grain=texture(p3d_Texture0,uv).r;
    vec3 base=color.rgb*grain;
    float cover=smoothstep(.15,.55,snowCover+(grain-.86)*.7)*smoothstep(.0,.04,color.g-color.r);
    vec3 snow=vec3(.85,.89,.92)*(.92+.08*grain);
    fragmentColor=vec4(mix(base,snow,cover)*p3d_ColorScale.rgb,1.);
}
"""
    return Shader.make(Shader.SL_GLSL,vertex,fragment)


def cave_rock_shader():
    vertex="""#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
out vec4 color;
out vec3 localPos;
void main(){
    color=p3d_Color; localPos=p3d_Vertex.xyz;
    gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;
}
"""
    fragment="""#version 130
uniform vec4 p3d_ColorScale;
in vec4 color;
in vec3 localPos;
out vec4 fragmentColor;
float hash(vec3 p){return fract(sin(dot(mod(p,289.),vec3(127.1,311.7,74.7)))*43758.5453);}
float noise(vec3 p){
    vec3 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
    return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),
    mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z);
}
void main(){
    float n=noise(localPos*2.7)*.53+noise(localPos*11.)*.30+noise(localPos*48.)*.17;
    float bands=.92+.08*sin(localPos.z*13.+noise(localPos*2.)*5.);
    vec3 stone=color.rgb*(.62+.72*n)*bands;
    fragmentColor=vec4(stone*p3d_ColorScale.rgb,1.);
}
"""
    return Shader.make(Shader.SL_GLSL,vertex,fragment)


def skin_shader():
    vertex="""#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat4 p3d_ViewMatrix;
uniform vec3 worldSun;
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
    sunlight=normalize(mat3(p3d_ViewMatrix)*worldSun);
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
uniform vec4 p3d_ColorScale;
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
    fragmentColor=vec4(pow(clamp(lit,0.0,1.0),vec3(1.0/2.2))*p3d_ColorScale.rgb,1.0);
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


def habitat_geometry(region):
    rock=SceneryBatch()
    water=SceneryBatch()
    rng=np.random.default_rng(region.seed+1933)
    sides=36
    depths=np.linspace(region.site.cave_mouth_m,region.site.cave_mouth_m+region.site.cave_depth_m,33)
    angles=np.linspace(0,pi,sides+1)
    def ring(n,inner):
        width=float(region.cave_width(n) if inner else region.cave_outer_width(n))
        height=float(region.cave_height(n) if inner else region.cave_outer_height(n))
        indices=[]
        for j,angle in enumerate(angles):
            rough=1.+(.025 if inner else .065)*sin(j*.61+n*.8)+(.018 if inner else .04)*sin(j*.24-n*.43)
            lateral=float(region.cave_axis(n))+width*cos(angle)*rough
            x,y=map(float,region.xy(lateral,n))
            floor=float(region.ground(x,y))
            z=floor+height*sin(angle)*rough
            if j in (0,sides):
                z-=.09
            depthshade=1-.92*min(1,max(0,(n-depths[0])/17.)) if inner else .91+.09*sin(angle)
            layer=.84+.16*sin(z*3.1+n*.35)
            color=tuple(k*depthshade*layer*rng.uniform(.91,1.08) for k in (.49,.45,.39))
            indices.append(rock.vertex((x,y,z),color))
        return indices
    inner=[ring(n,True) for n in depths]
    outer=[ring(n,False) for n in depths]
    def bridge(a,b):
        for j in range(sides):
            rock.faces.extend(((a[j],b[j],a[j+1]),(a[j+1],b[j],b[j+1])))
    for j in range(len(depths)-1):
        bridge(outer[j],outer[j+1])
        bridge(inner[j+1],inner[j])
    bridge(outer[0],inner[0])
    bridge(inner[-1],outer[-1])
    bx,by=map(float,region.xy(region.cave_axis(depths[-1]),depths[-1]+1.7))
    back=rock.vertex((bx,by,float(region.ground(bx,by))+.5),(.10,.09,.08))
    for j in range(sides):
        rock.faces.append((inner[-1][j],inner[-1][j+1],back))
    ux,uy=map(float,region.xy(region.cave_axis(depths[-1]),depths[-1]+2.7))
    back_outer=rock.vertex((ux,uy,float(region.ground(ux,uy))+.1),(.39,.36,.31))
    for j in range(sides):
        rock.faces.append((outer[-1][j+1],outer[-1][j],back_outer))
    for side in (-1,1):
        for d in (1.,7.,15.,23.,31.):
            n=region.site.cave_mouth_m+d
            lateral=float(region.cave_axis(n)+side*(region.cave_outer_width(n)-.65))
            x,y=map(float,region.xy(lateral,n))
            z=float(region.ground(x,y))
            rock.ellipsoid((x,y,z+1.1),(2.6,3.8,2.4),(.40,.37,.31),rng,11,7,.22)
    half=region.site.river_width_m/2
    previous=None
    far=region.radius
    while far*2<=region.far_radius:
        far*=2
    extent=far*1.47+100.
    lo=max(-extent,region.river_extent[0])
    hi=min(extent,region.river_extent[1])
    near=np.arange(max(lo,-360.),min(hi,360.)+.1,2.)
    stations=np.unique(np.concatenate((np.arange(lo,min(hi,-360.),8.),near,np.arange(max(lo,360.),hi+.1,8.))))
    for s in stations:
        center=float(region.river_center(s))
        coords=[tuple(map(float,region.xy(s,center+offset))) for offset in np.linspace(-half,half,13)]
        if any(max(abs(x),abs(y))>far+2 for x,y in coords):
            previous=None
            continue
        row=[]
        for j,(x,y) in enumerate(coords):
            edge=abs(j-6)/6
            wave=.018*sin(s*.38+j*2)
            z=float(region.water_level(s))+.028+wave
            color=(.085+.13*edge+wave,.25+.14*edge+wave,.30+.12*edge+wave)
            row.append(water.vertex((x,y,z),color))
        if previous is not None:
            for j in range(len(row)-1):
                water.faces.extend(((previous[j],row[j],previous[j+1]),(row[j],row[j+1],previous[j+1])))
        previous=row
    return rock.node('natural rock shelter and open cave'),water.node('mapped river surface')


def prepare_geography(region):
    grounds=[terrain_geometry(region,min(256.,region.radius),LOCAL_STEP)]
    if region.radius>256.:
        grounds.append(terrain_geometry(region,region.radius,4.,256.))
    radius=region.radius
    while radius*2<=region.far_radius:
        next_radius=radius*2
        grounds.append(terrain_geometry(region,next_radius,max(8.,radius/32),radius))
        radius=next_radius
    scenery=scenery_geometry(region)
    if isinstance(region,HabitatRegion):
        scenery+=habitat_geometry(region)
    return grounds,scenery


def prepare_region(world):
    region=starting_region(world)
    grounds,scenery=prepare_geography(region)
    mesh=archaic_adam()
    threshold=float(mesh.vertices[eye_start(mesh):,1].mean())-.125
    poses=[person_geometry(mesh,mesh.pose(),threshold)]
    poses.extend(person_geometry(mesh,mesh.pose(2*pi*i/8,walking=True),threshold) for i in range(8))
    eva=archaic_eva()
    eva_threshold=float(eva.vertices[eye_start(eva):,1].mean())-.125
    eva_pose=person_geometry(eva,eva.pose(),eva_threshold)
    return region,grounds,scenery,poses,eva_pose


from .raspi_profile import configure_graphics, limit_graphics


class InhabitantViewer(ShowBase):
    def __init__(self,world):
        start=time.perf_counter()
        print('Genesis | Preparing local terrain and two adult body meshes...',flush=True)
        self.region,grounds,scenery,poses,eva_pose=prepare_region(world)
        self.companion=place_eva(self.region)
        self.person=ManualPerson(self.region,heading=(self.companion.heading+180.)%360.,companion=self.companion)
        print(f'Genesis | Geometry prepared in {time.perf_counter()-start:.2f} s | opening window',flush=True)
        configure_graphics('Genesis Raspberry | World v1.2 - Adam and Eva')
        super().__init__()
        limit_graphics()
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
            node=self.scenery.attachNewNode(geom)
            node.setTwoSided(True)
            if geom.getName()=="natural rock shelter and open cave":
                node.setShader(cave_rock_shader())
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
        self.actor.setShaderInput("worldSun",(-.43,-.48,.76))
        self.eva_actor=self.render.attachNewNode('Eva | stationary body')
        self.eva_actor.setLight(ambient_node)
        self.eva_actor.setLight(light)
        self.eva_actor.setShader(material)
        self.eva_actor.setShaderInput("worldSun",(-.43,-.48,.76))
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
        self.clock_days=0.
        self.clock_speed=1
        self.clock_last=time.perf_counter()
        self.header=OnscreenText(text='',parent=self.a2dTopLeft,pos=(.045,-.06),scale=.044,fg=(.97,.98,.96,1),shadow=(0,0,0,.9),align=TextNode.ALeft,mayChange=True)
        self.info=OnscreenText(text='',parent=self.a2dTopLeft,pos=(.045,-.125),scale=.033,fg=(.97,.98,.96,1),shadow=(0,0,0,.9),align=TextNode.ALeft,mayChange=True)
        self.help=OnscreenText(text='WASD walk | Shift run | Arrows look | M mouse look | V view body / eyes | F time preview | H HUD | Esc exit',parent=self.a2dBottomLeft,pos=(.045,.055),scale=.032,fg=(.97,.98,.96,1),shadow=(0,0,0,.9),align=TextNode.ALeft)
        for key in ('w','a','s','d','shift','arrow_left','arrow_right','arrow_up','arrow_down'):
            self.accept(key,self._key,[key,True])
            self.accept(key+'-up',self._key,[key,False])
            if key in ('w','a','s','d','arrow_left','arrow_right','arrow_up','arrow_down'):
                self.accept('shift-'+key,self._key,[key,True])
                self.accept('shift-'+key+'-up',self._key,[key,False])
        self.accept('v',self.cycle_view)
        self.accept('m',self.toggle_mouse)
        self.accept('h',self.toggle_hud)
        self.accept('f',self._time_speed)
        self.accept('escape',self.userExit)
        self.accept('window-event',self._window_event)
        self._update_camera()
        self.taskMgr.add(self.update,'manual-inhabitant')
        if isinstance(self.region,HabitatRegion):
            print(f'Natural cave and mapped river | spawn to water: {self.region.site.as_dict()["spawn_to_water_m"]:.0f} m',flush=True)
        print(f'Genesis World v1.2 | Adam (manual, {BODY_HEIGHT:.2f} m) | Eva (stationary, {EVA_HEIGHT:.2f} m) | no AI | {self.region.radius*2:.0f} m local walking area',flush=True)

    def destroy(self):
        if hasattr(self,"taskMgr"):
            self.taskMgr.remove("manual-inhabitant")
        super().destroy()

    def _time_speed(self):
        rates=(1,60,600,3600)
        self.clock_speed=rates[(rates.index(self.clock_speed)+1)%len(rates)]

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
        now=time.perf_counter()
        self.clock_days+=max(0.,now-self.clock_last)*self.clock_speed/DAY_SECONDS
        self.clock_last=now
        date=calendar_time(self.clock_days)
        lat=float(self.region.world["meta"].get("center_latitude_deg",37.))+self.region.origin_km[1]/111.2
        vector,elevation,_,hours=sun_state(date,lat)
        color,sky=light_colors(elevation)
        self.setBackgroundColor(*sky,1.)
        self.fog.setColor(*sky)
        self.scenery.setColorScale(*color,1.)
        for actor in (self.actor,self.eva_actor):
            actor.setColorScale(*color,1.)
            actor.setShaderInput("worldSun",vector)
        if self.last_hud<0 or task.time-self.last_hud>.18:
            self.last_hud=task.time
            mode=('Eyes','Body - behind','Body - front')[self.mode]
            x,y=self.region.global_xy(p.x,p.y)
            self.header.setText('GENESIS / ADAM')
            self.info.setText(f'{mode} | Manual | No AI\nX {float(x):+.5f} km   Y {float(y):+.5f} km\nElevation {self.region.origin_elevation+p.feet[2]:.1f} m | speed {p.speed:.2f} m/s\n{date:%d.%m.%Y %H:%M:%S} local solar | {season_name(date,lat)} | {self.clock_speed}x time preview')
        return task.cont
