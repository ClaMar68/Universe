import numpy as np
from panda3d.core import Shader, Vec3

from universe.astronomy.nebulae import NEBULAE
from universe.rendering.geometry import sphere_node
from universe.rendering.optics import EYE_MAGNITUDE

VERTEX = """
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
out vec3 local_position;
void main() {
    local_position = p3d_Vertex.xyz;
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
}
"""

FRAGMENT = """
#version 130
uniform vec3 eye_local;
uniform float gain;
in vec3 local_position;
out vec4 fragColor;
float cloud(vec3 p) {
    float radial = max(0.0, 1.0-dot(p,p));
    float clump = 0.52 + 0.18*sin(8.0*p.x+5.0*p.z)*cos(7.0*p.y-3.0*p.z)
        + 0.14*sin(16.0*p.z+8.0*p.x)*sin(12.0*p.y-5.0*p.x)
        + 0.09*cos(27.0*p.x+14.0*p.y)*sin(22.0*p.z-5.0*p.y);
    float hollow = smoothstep(0.1, 0.65, length(p-vec3(0.22,-0.17,0.12)));
    return radial * max(0.0, clump) * (0.25 + 0.75*hollow);
}
void main() {
    bool inside = dot(eye_local,eye_local) < 1.0;
    if ((inside && gl_FrontFacing) || (!inside && !gl_FrontFacing)) discard;
    vec3 direction = normalize(local_position-eye_local);
    float b = dot(eye_local,direction);
    float disc = b*b-dot(eye_local,eye_local)+1.0;
    if (disc <= 0.0) discard;
    float near_t = max(0.0,-b-sqrt(disc));
    float far_t = -b+sqrt(disc);
    float step_t = max(0.0,far_t-near_t)/28.0;
    float optical = 0.0;
    float emission = 0.0;
    for (int i=0; i<28; ++i) {
        vec3 p = eye_local+direction*(near_t+(float(i)+0.5)*step_t);
        float density = cloud(p);
        emission += density*step_t*exp(-optical);
        optical += 0.5*density*step_t;
    }
    float light = clamp(0.06*gain*emission,0.0,0.22);
    fragColor = vec4(vec3(light),1.0);
}
"""


class NebulaField:
    def __init__(self, root):
        shader = Shader.make(Shader.SL_GLSL, VERTEX, FRAGMENT)
        self.nodes = {}
        for key in NEBULAE:
            node = root.attachNewNode(sphere_node(key, 48, 24))
            node.setShader(shader)
            node.setTwoSided(True)
            node.setLightOff()
            node.setDepthWrite(False)
            node.setDepthTest(False)
            node.setBin("background", 10)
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
            radius = nebula.radius_m
            distance = np.linalg.norm(offset)
            factor = min(1., 5000./max(distance/scale_m, radius/scale_m, 1.e-12))
            node.setPos(*map(float, camera+offset/scale_m*factor))
            node.setScale(float(radius/scale_m*factor))
            node.setShaderInput("eye_local", Vec3(*map(float, -offset/radius)))
            gain = 10. ** ((magnitude_limit-EYE_MAGNITUDE)/4.)
            node.setShaderInput("gain", float(min(3., gain)))
            node.show()
