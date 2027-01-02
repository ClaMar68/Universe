from panda3d.core import Geom,GeomNode,GeomPoints,GeomVertexData,GeomVertexFormat,GeomVertexWriter,Mat4,Shader,TransparencyAttrib
from .celestial import equatorial_basis,lunar_view,moonlight,star_catalogue
from .inhabitant_viewer import SceneryBatch
import numpy as np


def star_shader():
    return Shader.make(Shader.SL_GLSL,vertex="""
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform vec3 localUp;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
out float brightness;
void main(){
    gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;
    brightness=p3d_Color.r*smoothstep(0.015,0.22,dot(p3d_Vertex.xyz,localUp));
}
""",fragment="""
#version 130
uniform float visibility;
in float brightness;
out vec4 fragColor;
void main(){
    fragColor=vec4(.84,.88,1.,brightness*visibility);
}
""")


def moon_shader():
    return Shader.make(Shader.SL_GLSL,vertex="""
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
out vec3 normal;
void main(){
    normal=p3d_Vertex.xyz;
    gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;
}
""",fragment="""
#version 130
uniform vec3 sunVector;
uniform vec3 skyColor;
in vec3 normal;
out vec4 fragColor;
void main(){
    vec3 n=normalize(normal);
    float lit=max(0.,dot(n,sunVector));
    float mottling=.85+.08*sin(n.x*18.+sin(n.z*11.))+.07*sin(n.y*13.+n.z*8.);
    vec3 lunar=vec3(.76,.74,.69)*mottling*pow(lit,.65);
    fragColor=vec4(mix(skyColor,lunar,max(0.,min(1.,lit*4.))),1.);
}
""")


class CelestialVisual:
    def __init__(self,parent):
        self.stars=parent.attachNewNode("synthetic night sky")
        self.stars.setShader(star_shader())
        dirs,brightness=star_catalogue()
        for bright in (False,True):
            data=GeomVertexData("stars",GeomVertexFormat.getV3c4(),Geom.UHStatic)
            indices=np.flatnonzero((brightness>.75)==bright)
            pos,col=GeomVertexWriter(data,"vertex"),GeomVertexWriter(data,"color")
            points=GeomPoints(Geom.UHStatic)
            for i,j in enumerate(indices):
                pos.addData3f(*map(float,dirs[j]))
                b=float(brightness[j])
                col.addData4f(b,b,b,1.)
                points.addVertex(i)
            geom=Geom(data)
            geom.addPrimitive(points)
            node=GeomNode("star points")
            node.addGeom(geom)
            self.stars.attachNewNode(node).setRenderModeThickness(1.6 if bright else 1.)
        self.stars.setTransparency(TransparencyAttrib.MAlpha)
        self.stars.setDepthWrite(False)
        self.stars.setDepthTest(False)
        self.stars.setBin("background",0)
        self.stars.setFogOff()
        self.stars.setLightOff()
        batch=SceneryBatch()
        batch.ellipsoid((0,0,0),(1,1,1),(1,1,1),np.random.default_rng(17),32,24,0.)
        self.moon=parent.attachNewNode(batch.node("lunar disk"))
        self.moon.setShader(moon_shader())
        self.moon.setTwoSided(False)
        self.moon.setLightOff()
        self.moon.setFogOff()
        self.moon.setBin("background",1)
        self.moon.setDepthWrite(False)
        self.moon.setDepthTest(False)
        self.stars.hide()
        self.moon.hide()

    def update(self,date,lat,camera,sun,elevation,sky,distance,cloud):
        direction,phase=lunar_view(date,lat,sun)
        self.moon.setPos(*(float(c)+v*distance*.85 for c,v in zip(camera,direction)))
        self.moon.setScale(distance*.85*.00436)
        self.moon.setShaderInput("sunVector",*sun)
        self.moon.setShaderInput("skyColor",*sky)
        self.moon.show() if direction[2]>-.006 and phase>.002 else self.moon.hide()
        basis=equatorial_basis(date,lat)
        a,b,c=basis*distance
        self.stars.setMat(Mat4(*map(float,(*a,0.,*b,0.,*c,0.,*camera,1.))))
        self.stars.setShaderInput("localUp",*map(float,basis[:,2]))
        visibility=max(0.,min(1.,(-elevation-6.)/12.))*(1.-.90*cloud)*(1.-.42*phase*max(0.,direction[2]))
        self.stars.setShaderInput("visibility",visibility)
        self.stars.show() if visibility>.001 else self.stars.hide()
        return moonlight(direction,phase,elevation,cloud)
