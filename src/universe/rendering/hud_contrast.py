from direct.filter.FilterManager import FilterManager
from panda3d.core import Shader, Texture, TransparencyAttrib, Vec4


VERTEX = """
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
in vec4 p3d_Color;
out vec2 uv;
out vec4 vertex_color;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uv = p3d_MultiTexCoord0;
    vertex_color = p3d_Color;
}
"""

SCENE_SAMPLE = """
uniform sampler2D cockpit_scene;
vec3 scene_pixel() {
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    return texelFetch(cockpit_scene, clamp(pixel, ivec2(0), textureSize(cockpit_scene, 0)-1), 0).rgb;
}
"""

PASSTHROUGH = """
#version 130
out vec4 fragColor;
""" + SCENE_SAMPLE + """
void main() {
    fragColor = vec4(scene_pixel(), 1.0);
}
"""

CONTRAST = SCENE_SAMPLE + """
vec3 linear_rgb(vec3 rgb) {
    return mix(rgb / 12.92, pow((rgb + 0.055) / 1.055, vec3(2.4)),
               step(vec3(0.04045), rgb));
}
float luminance(vec3 rgb) {
    return dot(linear_rgb(clamp(rgb, 0.0, 1.0)), vec3(0.2126, 0.7152, 0.0722));
}
vec3 readable(vec3 foreground) {
    float background = luminance(scene_pixel());
    if (background >= 0.179) {
        return vec3(0.0);
    }
    float ratio = (luminance(foreground) + 0.05) / (background + 0.05);
    return ratio >= 4.5 ? foreground : vec3(1.0);
}
"""

TEXT = """
#version 130
uniform sampler2D p3d_Texture0;
uniform vec4 hud_color;
in vec2 uv;
out vec4 fragColor;
""" + CONTRAST + """
void main() {
    float alpha = texture(p3d_Texture0, uv).a * hud_color.a;
    fragColor = vec4(readable(hud_color.rgb), alpha);
}
"""

LINES = """
#version 130
in vec4 vertex_color;
out vec4 fragColor;
""" + CONTRAST + """
void main() {
    vec3 foreground = luminance(scene_pixel()) >= 0.179 ? vec3(0.0) : vertex_color.rgb;
    fragColor = vec4(foreground, vertex_color.a);
}
"""


class CockpitContrast:
    def __init__(self, viewer):
        self.viewer = viewer
        self.manager = None
        self.scene = Texture("cockpit-scene")
        self.scene.setWrapU(Texture.WMClamp)
        self.scene.setWrapV(Texture.WMClamp)
        self.text_shader = None
        self.line_shader = None
        manager = None
        try:
            manager = FilterManager(viewer.win, viewer.cam)
            quad = manager.renderSceneInto(colortex=self.scene)
            if quad is None:
                raise RuntimeError("no scene colour buffer")
            quad.setColor(1,1,1,1)
            quad.setShader(Shader.make(Shader.SL_GLSL, VERTEX, PASSTHROUGH))
            quad.setShaderInput("cockpit_scene", self.scene)
            self.text_shader = Shader.make(Shader.SL_GLSL, VERTEX, TEXT)
            self.line_shader = Shader.make(Shader.SL_GLSL, VERTEX, LINES)
            self.manager = manager
        except Exception as error:
            if manager is not None:
                manager.cleanup()
                manager.ignoreAll()
            print(f"Adaptive cockpit contrast unavailable: {error}; using dark instrument panels.", flush=True)

    @property
    def available(self):
        return self.manager is not None

    def text(self, node, color):
        if not self.available:
            return
        node.setShader(self.text_shader)
        node.setShaderInput("cockpit_scene", self.scene)
        node.setShaderInput("hud_color", Vec4(*color))
        node.setTransparency(TransparencyAttrib.MAlpha)

    def lines(self, node):
        if not self.available:
            return
        node.setShader(self.line_shader)
        node.setShaderInput("cockpit_scene", self.scene)
        node.setTransparency(TransparencyAttrib.MAlpha)

    def close(self):
        if self.manager is not None:
            self.manager.cleanup()
            self.manager.ignoreAll()
            self.manager = None
