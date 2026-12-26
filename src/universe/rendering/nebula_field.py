import numpy as np
from panda3d.core import Shader, Vec3

from universe.astronomy.nebulae import NEBULAE
from universe.rendering.geometry import sphere_node
from universe.rendering.optics import EYE_MAGNITUDE

VERTEX = """
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
out vec3 sightline;
void main() {
    sightline = p3d_Vertex.xyz;
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
}
"""

FRAGMENT = """
#version 130
uniform vec3 eye_local;
uniform float gain;
in vec3 sightline;
out vec4 fragColor;
vec2 cloud(vec3 p) {
    float radial = max(0.0, 1.0-dot(p,p));
    float clump = 0.55 + 0.22*sin(8.0*p.x+5.0*p.z)*cos(7.0*p.y-3.0*p.z)
        + 0.14*sin(16.0*p.z+8.0*p.x)*sin(12.0*p.y-5.0*p.x)
        + 0.07*cos(33.0*p.x+14.0*p.y)*sin(28.0*p.z-5.0*p.y);
    vec3 core = p-vec3(0.12,-0.10,0.07);
    float cavity = smoothstep(0.09,0.36,length(core));
    vec3 radial_dir = p/max(length(p),0.05);
    float ribbon = 0.5+0.5*sin(9.0*radial_dir.x+5.0*radial_dir.z
                       + 1.6*sin(6.0*radial_dir.y-4.0*radial_dir.z));
    float wisp = 0.5+0.5*sin(24.0*radial_dir.x+17.0*radial_dir.z
                     + 3.2*sin(11.0*radial_dir.y-9.0*radial_dir.z));
    float fine = 0.5+0.5*cos(47.0*radial_dir.x-31.0*radial_dir.z
                     + 2.0*sin(17.0*radial_dir.y+8.0*radial_dir.x));
    float lobe = (0.10+0.90*ribbon*ribbon)*(0.35+0.65*wisp*wisp)*(0.65+0.35*fine);
    float wall = exp(-pow((p.z+0.19*sin(6.0*p.x)+0.13*sin(5.0*p.y)-0.25)/0.11,2.0));
    float density = radial*radial*(max(0.0,clump)*lobe+0.45*wall)*(0.20+0.80*cavity);
    float ionized = 0.22+1.9*exp(-dot(core,core)*9.0);
    float filament = smoothstep(0.32,0.72,clump);
    return vec2(density,density*ionized*(0.30+0.70*filament));
}
void main() {
    vec3 direction = normalize(sightline);
    float b = dot(eye_local,direction);
    vec3 closest = eye_local-b*direction;
    float disc = 1.0-dot(closest,closest);
    if (disc <= 0.0) discard;
    float root = sqrt(disc);
    float near_t = max(0.0,-b-root);
    float far_t = -b+root;
    if (far_t <= near_t) discard;
    float step_t = (far_t-near_t)/20.0;
    float optical = 0.0;
    float emission = 0.0;
    for (int i=0; i<20; ++i) {
        vec3 p = closest+direction*(b+near_t+(float(i)+0.5)*step_t);
        vec2 material = cloud(p);
        emission += material.y*step_t*exp(-optical);
        optical += 0.7*material.x*step_t;
    }
    float light = pow(1.0-exp(-0.110*gain*emission),1.0/2.2);
    fragColor = vec4(vec3(clamp(light,0.0,0.70)),1.0);
}
"""


class NebulaField:
    def __init__(self, root):
        shader = Shader.make(Shader.SL_GLSL, VERTEX, FRAGMENT)
        self.nodes = {}
        for key in NEBULAE:
            node = root.attachNewNode(sphere_node(key, 32, 16))
            node.setShader(shader)
            node.setTwoSided(True)
            node.setLightOff()
            node.setDepthWrite(False)
            node.setDepthTest(False)
            node.setBin("background", 10)
            node.setScale(100.)
            node.hide()
            self.nodes[key] = node

    def update(self, eye_m, camera, scale_m, magnitude_limit, overview=False):
        camera = np.asarray(camera, dtype=float)
        for key, nebula in NEBULAE.items():
            node = self.nodes[key]
            if overview:
                node.hide()
                continue
            offset = nebula.center_m-np.asarray(eye_m, dtype=float)
            node.setPos(*map(float, camera))
            node.setShaderInput("eye_local", Vec3(*map(float, -offset/nebula.radius_m)))
            gain = 10. ** ((magnitude_limit-EYE_MAGNITUDE)/4.)
            node.setShaderInput("gain", float(min(15., gain)))
            node.show()
