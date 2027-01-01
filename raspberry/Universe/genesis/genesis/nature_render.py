from panda3d.core import Shader, TransparencyAttrib
from .inhabitant_viewer import SceneryBatch


def water_shader():
    return Shader.make(Shader.SL_GLSL, vertex="""
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform vec2 downstream;
uniform float waterPhase;
in vec4 p3d_Vertex;
out vec3 localPos;
void main(){
    vec4 p=p3d_Vertex;
    float s=dot(p.xy,downstream);
    float n=dot(p.xy,vec2(-downstream.y,downstream.x));
    float a=6.2831853*(s/3.7-waterPhase);
    float b=6.2831853*(s/1.1-waterPhase*3.363636+n/2.6);
    p.z+=.013*sin(a)+.007*sin(b);
    localPos=p.xyz;
    gl_Position=p3d_ModelViewProjectionMatrix*p;
}
""", fragment="""
#version 130
uniform vec4 p3d_ColorScale;
uniform vec2 downstream;
uniform float waterPhase;
uniform vec3 cameraLocal;
uniform vec3 sunDirection;
uniform vec3 skyColor;
in vec3 localPos;
out vec4 fragColor;
float rippleHash(vec2 p){
    p.x=mod(p.x,220.);
    return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);
}
float rippleNoise(vec2 p){
    vec2 i=floor(p),f=fract(p);
    vec2 u=f*f*(3.-2.*f);
    return mix(mix(rippleHash(i),rippleHash(i+vec2(1,0)),u.x),mix(rippleHash(i+vec2(0,1)),rippleHash(i+vec2(1,1)),u.x),u.y);
}
void main(){
    vec2 side=vec2(-downstream.y,downstream.x);
    float s=dot(localPos.xy,downstream);
    float n=dot(localPos.xy,side);
    vec2 q=vec2(s/3.7-waterPhase,n/3.7);
    float turbulence=rippleNoise(q);
    float detail=rippleNoise(q*3.0+vec2(13.,7.));
    float a=6.2831853*(q.x+.72*turbulence+.17*sin(q.y*3.));
    float b=6.2831853*(q.x*3.363636+n/2.6+.95*detail);
    float c=6.2831853*(q.x*.5+n/5.6+.57*turbulence);
    float d=6.2831853*(q.x*2.0-n/1.8+.8*rippleNoise(q*2.));
    vec2 grad=downstream*(.014*cos(a)+.018*cos(b)+.013*cos(c)+.010*cos(d))+side*(.012*cos(b)+.020*cos(c)-.013*cos(d));
    vec3 normal=normalize(vec3(-grad,1.0));
    vec3 viewDir=normalize(cameraLocal-localPos);
    float fresnel=.025+.92*pow(1.0-clamp(abs(dot(normal,viewDir)),0.0,1.0),5.0);
    float light=max(0.0,sunDirection.z);
    float glint=pow(max(0.0,dot(reflect(-sunDirection,normal),viewDir)),105.0)*light;
    float ripples=.92+.025*sin(a)+.018*sin(c)+.045*(turbulence-.5);
    vec3 body=vec3(.105,.205,.189)*ripples*p3d_ColorScale.rgb;
    vec3 color=mix(body,skyColor*.97,fresnel)+vec3(1.,.88,.66)*glint*.65;
    fragColor=vec4(clamp(color,0.,1.),mix(.43,.92,fresnel));
}
""")


def cloud_shader():
    return Shader.make(Shader.SL_GLSL, vertex="""
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
out vec2 worldXY;
void main(){
    worldXY=p3d_Vertex.xy;
    gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;
}
""", fragment="""
#version 130
uniform vec2 cloudOffset;
uniform float cloudCover;
uniform vec3 sunDirection;
uniform vec3 skyColor;
uniform vec4 p3d_ColorScale;
in vec2 worldXY;
out vec4 fragColor;
float genesisCloudHash(vec2 p){
    p=mod(p,4096.0);
    return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);
}
float genesisCloudNoise(vec2 p){
    vec2 i=floor(p),f=fract(p);
    vec2 u=f*f*(3.0-2.0*f);
    return mix(mix(genesisCloudHash(i),genesisCloudHash(i+vec2(1,0)),u.x),mix(genesisCloudHash(i+vec2(0,1)),genesisCloudHash(i+vec2(1,1)),u.x),u.y);
}
float genesisCloudFractal(vec2 p){
    float f=0.,a=.53;
    for(int i=0;i<5;i++){
        f+=a*genesisCloudNoise(p);
        p=p*2.0+vec2(5.2,1.7);
        a*=.49;
    }
    return f;
}
void main(){
    vec2 p=(worldXY-cloudOffset)/820.0;
    float density=genesisCloudFractal(p);
    float threshold=mix(.72,.30,cloudCover);
    float alpha=smoothstep(threshold,threshold+.12,density);
    float rim=genesisCloudFractal(p+sunDirection.xy*.12)-density;
    float lit=clamp(.80+rim*2.7+(1.0-alpha)*.18,.49,1.0);
    vec3 day=vec3(.91,.93,.95)*lit*p3d_ColorScale.rgb;
    vec3 color=mix(skyColor,day,.86);
    float horizon=1.0-smoothstep(6600.,9600.,length(worldXY));
    fragColor=vec4(color,alpha*horizon*.94);
}
""")


def make_cloud_layer(parent):
    batch=SceneryBatch()
    r=9800.
    z=1450.
    for p in ((-r,-r,z),(r,-r,z),(-r,r,z),(r,r,z)):
        batch.vertex(p,(1.,1.,1.))
    batch.faces.extend(((0,1,2),(1,3,2)))
    node=parent.attachNewNode(batch.node("advected cloud layer"))
    node.setTwoSided(True)
    node.setTransparency(TransparencyAttrib.MAlpha)
    node.setDepthWrite(False)
    node.setFogOff()
    node.setShader(cloud_shader())
    return node
