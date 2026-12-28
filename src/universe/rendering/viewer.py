from collections import deque
from math import asin, cos, degrees, hypot, pi, sin, sqrt
from textwrap import fill

import numpy as np

from direct.gui import DirectGuiGlobals as DGG
from direct.gui.DirectButton import DirectButton
from direct.gui.DirectEntry import DirectEntry
from direct.gui.DirectFrame import DirectFrame
from direct.gui.OnscreenImage import OnscreenImage
from direct.gui.OnscreenText import OnscreenText
from direct.showbase.ShowBase import ShowBase
from direct.task import Task
from panda3d.core import (
    CardMaker, Filename, LineSegs, Mat3, NodePath, Point2, Point3, Quat, Shader,
    TextNode, Texture, TexturePool, TransparencyAttrib, Vec3, WindowProperties, loadPrcFileData,
)

from universe.astronomy.minor_population import MinorPopulation, POPULATIONS
from universe.astronomy.extras import ExtraCatalog, CATEGORIES
from universe.astronomy.object_info import object_info
from universe.astronomy.nebulae import NEBULAE
from universe.astronomy.galaxy import (
    GalaxyModel, GALACTIC_TARGETS, GALACTIC_EAST, ICRS_TO_GALACTIC, GALAXY_RADIUS_LY,
)
from universe.astronomy.stellar_catalog import StarCatalog, SEED_STARS, HYG_SOURCE
from universe.astronomy.physical import PHYSICAL_BODIES
from universe.astronomy.satellites import SATELLITES
from universe.astronomy.pluto import equatorial_to_ecliptic
from universe.astronomy.solar_system import SolarSystem, solar_id
from universe.core.universe_clock import UniverseClock
from universe.navigation.flight import FlightState, add, angles, approach_duration, arrival_radius, scale, subtract
from universe.navigation.manual import acquire_minor_index, nearby_minor_indices, parse_speed, target_solution
from universe.navigation.inspection import sunlit_inspection_offsets
from universe.navigation.radar import RadarFrame, RADAR_RANGES_M, local_radar_range, radar_contacts, radar_contact_indices
from universe.navigation.encounters import swept_encounters
from universe.navigation.regions import REGION_WAYPOINTS, heliocentric_region
from universe.navigation.travel import ASTRONOMICAL_UNIT_M, LIGHT_SPEED_M_S, LIGHT_YEAR_M
from universe.navigation.speed_scale import MAX_WARP_C, drive_speed
from universe.rendering.cockpit import Cockpit
from universe.rendering.hud_contrast import CockpitContrast
from universe.rendering.object_info_panel import ObjectInfoPanel
from universe.rendering.object_picking import pick_objects
from universe.physics.relativity import SublightClock, doppler_ratio
from universe.rendering.geometry import ring_node, sphere_node
from universe.rendering.extra_field import ExtraField
from universe.rendering.minor_field import MinorField, irregular_node
from universe.rendering.nebula_field import NebulaField
from universe.rendering.galaxy_field import GalaxyField, StarPoints, apparent_magnitude, model_absolute_magnitude
from universe.rendering.optics import (EXPOSURE_MODES, EYE_MAGNITUDE, MAJOR_ALBEDO, EyeAdaptation,
    display_brightness, reflected_magnitude, solar_irradiance_relative, field_illuminance,
    resolved_surface_peak, metered_surface_gain)
from universe.rendering.procedural import procedural_surface
from universe.rendering.scene_math import ViewState, local_direction, disk_resolvable, pixel_radius_ratio, projected_sphere, relative_units, unit_direction
from universe.rendering.texture_catalog import (
    TextureSource, asset_path, asset_source, recorded_source, texture_directory, valid_texture,
)

KEY_TARGETS = {
    "0": "sun", "1": "mercury", "2": "venus", "3": "earth", "4": "mars",
    "5": "jupiter", "6": "saturn", "7": "uranus", "8": "neptune", "9": "moon",
    "f1": "pluto",
}

KEY_REGIONS = {
    "f2": "asteroid-belt",
    "f3": "kuiper-belt",
    "f4": "scattered-disk",
    "f5": "oort-inner",
    "f6": "oort-outer",
}

KEY_SPEEDS = {
    "f7": 0.1,
    "f8": 0.3,
    "f9": 1.0,
    "f10": 8.0,
    "f11": 1000.0,
    "f12": MAX_WARP_C,
}


def speed_label(multiple: float) -> str:
    if 0 < multiple < 1e-6:
        return f"{multiple:.2e} c"
    return f"{multiple:,.6f}".rstrip("0").rstrip(".") + " c"


def velocity_label(m_s: float) -> str:
    if m_s == 0:
        return "0 km/s"
    if m_s < 1000:
        return f"{m_s:,.3f} m/s"
    km_s = m_s / 1000.0
    return f"{km_s:,.1f} km/s" if km_s < 100 else f"{km_s:,.0f} km/s"


def distance_label(meters: float) -> str:
    if meters >= LIGHT_YEAR_M:
        return f"{meters / LIGHT_YEAR_M:,.5f} ly"
    if meters >= ASTRONOMICAL_UNIT_M:
        return f"{meters / ASTRONOMICAL_UNIT_M:,.5f} AU"
    if meters >= 1000:
        return f"{meters / 1000:,.1f} km"
    return f"{meters:,.1f} m"


def duration_label(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f} s"
    if seconds < 3600:
        return f"{seconds / 60:.1f} min"
    if seconds < 86400:
        return f"{seconds / 3600:.2f} h"
    if seconds < 365.25 * 86400:
        return f"{seconds / 86400:.2f} days"
    return f"{seconds / (365.25 * 86400):.2f} years"


VERTEX_SHADER = """
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat3 p3d_NormalMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec2 p3d_MultiTexCoord0;
out vec3 local_normal;
out vec3 view_normal;
out vec3 view_position;
out vec2 uv;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    local_normal = p3d_Normal;
    view_normal = p3d_NormalMatrix * p3d_Normal;
    view_position = (p3d_ModelViewMatrix * p3d_Vertex).xyz;
    uv = p3d_MultiTexCoord0;
}
"""

RING_PROFILE_GLSL = """
float ring_depth(float r) {
    if (r >= 66970.0 && r < 74510.0) return 0.035;
    if (r >= 74510.0 && r < 92000.0) return 0.19;
    if (r >= 92000.0 && r < 117580.0) return 1.8;
    if (r >= 117580.0 && r < 122170.0) return 0.035;
    if (r >= 122170.0 && r < 136780.0) {
        if (abs(r-133590.0)<162.5 || abs(r-136530.0)<21.0) return 0.0;
        return 0.68;
    }
    if (r >= 140180.0 && r <= 140230.0) return 0.28;
    return 0.0;
}
vec3 display_surface(vec3 radiance, float gain) {
    vec3 signal = max(radiance*gain, vec3(0.0));
    return pow(signal/(vec3(1.0)+signal), vec3(1.0/2.2));
}
"""


FRAGMENT_SHADER = """
#version 130
uniform sampler2D p3d_Texture0;
uniform vec3 sunlight;
uniform vec3 atmosphere;
uniform float emissive;
uniform float longitude_offset;
uniform float illumination;
uniform float exposure_gain;
uniform vec3 surface_axes;
uniform float saturn_body;
uniform vec3 incident_color;
in vec3 local_normal;
in vec3 view_normal;
in vec3 view_position;
in vec2 uv;
out vec4 fragColor;
""" + RING_PROFILE_GLSL + """
void main() {
    vec3 light = normalize(sunlight);
    float daylight = max(dot(normalize(local_normal/surface_axes), light), 0.0);
    if (saturn_body > 0.5 && abs(light.z)>0.00001) {
        vec3 p = normalize(local_normal)*surface_axes;
        float t = -p.z/light.z;
        if (t>0.0) {
            float r = length((p+t*light).xy)*60268.0;
            daylight *= exp(-ring_depth(r)/max(abs(light.z), 0.025));
        }
    }
    float lighting = daylight * illumination;
    float rim = pow(1.0 - max(dot(normalize(view_normal), normalize(-view_position)), 0.0), 3.0);
    vec2 surface_uv = uv;
    if (saturn_body > 0.5) {
        vec3 p = normalize(local_normal)*surface_axes;
        surface_uv.y = atan(p.z, length(p.xy))/3.14159265359 + 0.5;
    }
    vec3 texel = texture(p3d_Texture0, surface_uv + vec2(longitude_offset, 0.0)).rgb;
    vec3 linear_surface = pow(texel, vec3(2.2)) * lighting * incident_color;
    linear_surface += atmosphere * rim * daylight * illumination;
    vec3 mapped = display_surface(linear_surface, exposure_gain);
    vec3 star_surface = mix(texel, vec3(1.0), 0.7);
    fragColor = vec4(mix(mapped, star_surface, emissive), 1.0);
}
"""


def ring_shader() -> Shader:
    return Shader.make(Shader.SL_GLSL, """
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat3 p3d_NormalMatrix;
in vec4 p3d_Vertex;
out vec3 local_position;
out vec3 view_position;
out vec3 plane_normal;
void main() {
    local_position = p3d_Vertex.xyz;
    view_position = (p3d_ModelViewMatrix*p3d_Vertex).xyz;
    plane_normal = p3d_NormalMatrix*vec3(0.0,0.0,1.0);
    gl_Position = p3d_ModelViewProjectionMatrix*p3d_Vertex;
}
""", """
#version 130
uniform vec3 sunlight;
uniform float illumination;
uniform float exposure_gain;
uniform vec3 surface_axes;
in vec3 local_position;
in vec3 view_position;
in vec3 plane_normal;
out vec4 fragColor;
""" + RING_PROFILE_GLSL + """
void main() {
    float r = length(local_position.xy)*60268.0;
    float depth = ring_depth(r);
    if (depth<=0.0) discard;
    float width = max(fwidth(r), 1.0);
    float wave = 0.17*sin(r*0.003)*exp(-width*0.003)
               + 0.12*sin(r*0.019+1.4)*exp(-width*0.019)
               + 0.07*sin(r*0.072)*exp(-width*0.072);
    depth *= 1.0+wave;
    vec3 light = normalize(sunlight);
    vec3 sphere_light = normalize(light/surface_axes);
    float t = -dot(local_position,sphere_light);
    vec3 nearest = local_position+max(0.0,t)*sphere_light;
    float shadow = (t>0.0 && dot(nearest,nearest)<1.0) ? 0.0 : 1.0;
    float view_angle = max(abs(dot(normalize(plane_normal),normalize(-view_position))),0.035);
    float alpha = 1.0-exp(-depth/view_angle);
    float incidence = abs(light.z);
    float lighting = incidence*illumination*shadow;
    vec3 ice = mix(vec3(0.55,0.49,0.41),vec3(0.83,0.79,0.70),clamp(depth,0.0,1.0));
    ice *= 1.0+wave*0.45;
    fragColor = vec4(display_surface(pow(ice,vec3(2.2))*lighting,exposure_gain),alpha);
}
""")


def body_shader() -> Shader:
    return Shader.make(Shader.SL_GLSL, VERTEX_SHADER, FRAGMENT_SHADER)


def procedural_texture(body: str) -> Texture:
    pixels = procedural_surface(body)
    height, width, _ = pixels.shape
    texture = Texture(f"{body}-procedural")
    texture.setup2dTexture(width, height, Texture.T_unsigned_byte, Texture.F_rgb)
    texture.setRamImageAs(pixels.tobytes(), "RGB")
    texture.setKeepRamImage(True)
    return configure_texture(texture)


def configure_texture(texture: Texture) -> Texture:
    texture.setWrapU(Texture.WM_repeat)
    texture.setWrapV(Texture.WM_clamp)
    texture.setMinfilter(Texture.FT_linear_mipmap_linear)
    texture.setMagfilter(Texture.FT_linear)
    return texture


def load_asset(source: TextureSource) -> Texture | None:
    path = asset_path(source)
    if valid_texture(path, photo=source.kind == "photo"):
        return TexturePool.loadTexture(Filename.fromOsSpecific(str(path)))
    return None


def source_description(source: TextureSource) -> str:
    if recorded_source(source, asset_path(source)):
        return source.provenance.source
    return "Local image / source unverified"


def surface_texture(body: str, kind: str = "map") -> tuple[Texture, str, float]:
    source = asset_source(body, kind)
    if source is not None:
        texture = load_asset(source)
        if texture is not None:
            offset = source.longitude_offset if recorded_source(
                source, asset_path(source)
            ) else 0.0
            return configure_texture(texture), source_description(source), offset
    return procedural_texture(body), "Procedural / illustrative", 0.0


class SolarSystemViewer(ShowBase):
    def __init__(self) -> None:
        loadPrcFileData("", "window-title Universe Simulator | Optical v13 - International scientific archives\nwin-size 1280 800\nshow-frame-rate-meter false")
        super().__init__()
        self.disableMouse()
        self.setBackgroundColor(0, 0, 0, 1)
        self.render.setShaderInput("illumination", 1.0)
        self.render.setShaderInput("exposure_gain", 1800.0)
        self.render.setShaderInput("surface_axes", Vec3(1,1,1))
        self.render.setShaderInput("saturn_body", 0.0)
        self.render.setShaderInput("incident_color", Vec3(1,1,1))
        self.camLens.setFov(55)
        self.camLens.setNearFar(0.025, 100000)
        self.view = ViewState()
        self.universe_clock = UniverseClock()
        self.solar_system = SolarSystem()
        from universe.astronomy.international_ephemeris import load_comparison
        self.international_comparison = load_comparison()
        self.states = {}
        self.snapshot_epoch = None
        self.snapshot_tdb = 0.0
        self.last_refresh = -100.0
        self.held = set()
        self.last_control = "Ready - click the window or a button"
        self.control_foreground = None
        self.bodies = {}
        self.markers = {}
        self.labels = {}
        self.surface_sources = {}
        self.positions = {}
        self.flight = None
        self.sublight_clock = SublightClock()
        self.flight_speed_c = 1.0
        self.flight_target = "sun"
        self.cockpit_hidden = False
        self.fine_control = False
        self.relative_assist = False
        self.relative_reference = None
        self.contact_notice = ""
        self.target_menu = None
        self.contact_dialog = None
        self.details_open = False
        self.minor_inspection = []
        self.inspection_index = None
        self.waypoint_offset = None
        self.minor_visible = True
        self.exposure_index = 0
        self.sensor_enabled = False
        self.eye_adaptation = EyeAdaptation()
        self.sensor_geometry = None
        self.sensor_count = 0
        self.visible_major = set()
        self.minor_population = MinorPopulation()
        self.minor_positions_m = None
        self.minor_target_index = None
        self.star_catalog = StarCatalog()
        self.extras = ExtraCatalog(self.star_catalog)
        self.extra_positions_m = None
        self.extra_target_index = None
        self.extra_dialog = None
        self.inspection_kind = None
        self.galaxy_model = GalaxyModel()
        self.star_positions_m = None
        self.galaxy_positions_m = None
        self.stellar_target_index = None
        self.galaxy_epoch = 0.0
        self.galaxy_overview = False
        self.galaxy_visible = True
        self.galaxy_yaw = -90.0
        self.galaxy_pitch = 80.0
        self.galaxy_distance_m = 125000*LIGHT_YEAR_M
        self.star_dialog = None
        self.moon_dialog = None
        self.object_dialog = None
        self.star_entry = None
        self.speed_entry = None
        self.speed_prompt = None
        self.speed_cancel = None
        self.nav_map_last = -100.0
        self.nav_map_geometry = None
        self.radar_local = True
        self.radar_range_index = 0
        self.closest_passes = {}
        self.between_frame_disks = set()
        self.nearest_star = None
        self.radar_frame = None
        self.radar_trail = deque(maxlen=300)
        self.radar_previous = None
        self.radar_travelled = 0.0
        self.venus_radar = False
        self.reference_image = None
        self.reference_caption = None
        self._create_scene()
        self.cockpit_contrast = CockpitContrast(self)
        self._create_hud()
        self._bind_controls()
        self.taskMgr.add(self.update, "universe-realtime")
        self.update(Task)
        if self.win is not None and hasattr(self.win, "requestProperties"):
            properties = WindowProperties()
            properties.setForeground(True)
            self.win.requestProperties(properties)
        print(f"Universe Simulator ready | Optical v13 - International scientific archives | {len(PHYSICAL_BODIES)} physical bodies | {len(SATELLITES)+1} moons | ship-centered radar. HYG: {self.star_catalog.hyg_count:,} | Gaia: {self.star_catalog.gaia_count:,}", flush=True)
        if self.star_catalog.hyg_error:
            print(f"HYG catalogue unavailable: {self.star_catalog.hyg_error}", flush=True)

    def _create_scene(self) -> None:
        shader = body_shader()
        mesh = NodePath(sphere_node("unit-sphere"))
        marker_mesh = NodePath(sphere_node("marker-sphere", 16, 8))
        for key, physical in PHYSICAL_BODIES.items():
            body = (self.render.attachNewNode(irregular_node(key, len(self.bodies)))
                    if key in SATELLITES and physical.radius_m.value < 250000 else mesh.copyTo(self.render))
            body.setName(key)
            body.setShader(shader)
            texture, description, offset = surface_texture(key)
            body.setTexture(texture)
            body.setShaderInput("sunlight", Vec3(0, 0, 1))
            body.setShaderInput("atmosphere", Vec3(*physical.atmosphere_color))
            body.setShaderInput("emissive", float(key == "sun"))
            body.setShaderInput("longitude_offset", offset)
            if key == "saturn":
                body.setShaderInput("surface_axes", Vec3(1,1,54364/60268))
                body.setShaderInput("saturn_body", 1.0)
            self.bodies[key] = body
            self.surface_sources[key] = description
            marker = marker_mesh.copyTo(self.render)
            marker.setColor(*physical.marker_color, 1)
            marker.setLightOff()
            marker.hide()
            self.markers[key] = marker
            label = OnscreenText(
                text=key.title(), parent=self.aspect2d, pos=(0, 0), scale=0.035,
                fg=(0.80, 0.88, 0.97, 1), align=TextNode.ALeft, mayChange=True,
                shadow=(0, 0, 0, 1),
            )
            label.hide()
            self.labels[key] = label

        self.rings = self.bodies["saturn"].attachNewNode(ring_node("saturn-rings"))
        self.rings.setShader(ring_shader())
        self.rings.setLightOff()
        self.rings.setTransparency(TransparencyAttrib.MAlpha)
        self.rings.setTextureOff()
        self.rings.setTwoSided(True)
        self.rings.setDepthWrite(False)

        self.minor_field = MinorField(
            self.render, self.minor_population, shader,
            procedural_texture("minor-rock"), procedural_texture("minor-ice"),
            {comet.key: procedural_texture(comet.key) for comet in self.minor_population.known.values()},
        )
        self.nebula_field = NebulaField(self.render)
        self.comet_labels = {}
        for index, comet in self.minor_population.known.items():
            label = OnscreenText(text=comet.name, parent=self.aspect2d, pos=(0,0),
                scale=.034, fg=(.80,.88,.97,1), align=TextNode.ALeft, mayChange=True,
                shadow=(0,0,0,1))
            label.hide()
            self.comet_labels[index] = label
        self.galaxy_field = GalaxyField(
            self.render, self.star_catalog, self.galaxy_model, shader,
            tuple(procedural_texture(name) for name in
                  ("star-red", "star-warm", "star-white", "star-blue")),
        )
        self.extra_field = ExtraField(self.render,self.extras,shader,{
            "rock":procedural_texture("exoplanet-rock"),
            "ice":procedural_texture("exoplanet-ice"),
            "gas":procedural_texture("exoplanet-gas"),
            "white":procedural_texture("star-white"),
            "warm":procedural_texture("star-red"),
        })
        self.extra_labels=[]
        for _ in range(10):
            label=OnscreenText(text="",parent=self.aspect2d,pos=(0,0),scale=.032,
                fg=(.88,.83,.98,1),align=TextNode.ALeft,shadow=(0,0,0,1),mayChange=True)
            label.hide()
            self.extra_labels.append(label)
        self.planet_points = StarPoints(self.render, "unresolved-planet-light", len(PHYSICAL_BODIES), 1.)
        self.galaxy_markers = {}
        self.galaxy_labels = {}
        for key, name, color in (
            ("solar", "Solar system", (1, .84, .4)), ("center", "Galactic center", (1, .65, .25)),
            ("ship", "You", (.35, .9, 1)),
        ):
            marker = marker_mesh.copyTo(self.render)
            marker.setColor(*color, 1)
            marker.setLightOff()
            marker.hide()
            self.galaxy_markers[key] = marker
            label = OnscreenText(text=name, parent=self.aspect2d, pos=(0, 0), scale=.036,
                                 fg=(*color, 1), align=TextNode.ALeft, shadow=(0,0,0,1))
            label.hide()
            self.galaxy_labels[key] = label
        self.near_star_labels = []
        for _ in range(8):
            label = OnscreenText(text="", parent=self.aspect2d, pos=(0,0), scale=.034,
                                 fg=(.88,.91,1,1), align=TextNode.ALeft, shadow=(0,0,0,1),
                                 mayChange=True)
            label.hide()
            self.near_star_labels.append(label)
        self.waypoint_marker = marker_mesh.copyTo(self.render)
        self.waypoint_marker.setColor(1.0, 0.78, 0.22, 1.0)
        self.waypoint_marker.setLightOff()
        self.waypoint_marker.hide()
        self.waypoint_label = OnscreenText(
            text="", parent=self.aspect2d, pos=(0, 0), scale=0.035,
            fg=(1.0, 0.82, 0.40, 1), align=TextNode.ALeft, mayChange=True,
            shadow=(0, 0, 0, 1),
        )
        self.waypoint_label.hide()

    def _create_hud(self) -> None:
        self.details_panel = DirectFrame(parent=self.aspect2d, frameSize=(-1.38,1.38,-.93,.93),
            frameColor=(.027,.04,.05,1), sortOrder=72)
        self.title_text = OnscreenText(text="UNIVERSE / SOLAR SYSTEM", parent=self.details_panel,
            pos=(-1.31,.85), align=TextNode.ALeft, scale=.045, fg=(.79,.88,.92,1), mayChange=True, sort=73)
        self.info = OnscreenText(text="", parent=self.details_panel, pos=(-1.31,.765),
            align=TextNode.ALeft, scale=.038, fg=(.85,.91,.94,1), mayChange=True, sort=73)
        self.help_text = OnscreenText(text="", parent=self.details_panel, pos=(-1.31,-.70),
            scale=.030, mayChange=True, align=TextNode.ALeft, fg=(.72,.83,.88,1), sort=73)
        DirectButton(text="Close / Shift+D", parent=self.details_panel, pos=(1.11,0,.853),
            text_scale=.026, text_pos=(0,-.008), frameSize=(-.21,.21,-.032,.032),
            text_fg=(.87,.93,.95,1), frameColor=(.10,.17,.21,1), relief=DGG.FLAT,
            command=self._toggle_details, sortOrder=74)
        self.details_panel.hide()
        self.nav_map = self.a2dBottomRight.attachNewNode("navigation-map")
        self.nav_map.setPos(-0.43, 0, 0.43)
        background = CardMaker("navigation-background")
        background.setFrame(-0.37, 0.37, -0.335, 0.31)
        panel = self.nav_map.attachNewNode(background.generate())
        panel.setColor(0.018, 0.027, 0.044, 0.0 if self.cockpit_contrast.available else 0.92)
        panel.setTransparency(TransparencyAttrib.MAlpha)
        panel.setDepthTest(False)
        panel.setDepthWrite(False)
        panel.setBin("fixed", 1)
        self.nav_map_title = OnscreenText(
            text="LOCAL FLIGHT RADAR (R)", parent=self.nav_map, pos=(0, 0.255),
            scale=0.034, fg=(0.80, 0.90, 1, 1), sort=2, mayChange=True,
        )
        self.nav_map_scale = OnscreenText(
            text="", parent=self.nav_map, pos=(0, -0.235), scale=0.028,
            fg=(0.74, 0.84, 0.95, 1), sort=3, mayChange=True,
        )
        self.nav_map_status = OnscreenText(
            text="", parent=self.nav_map, pos=(0, 0.205),
            scale=0.031, fg=(0.52, 0.93, 1.0, 1), sort=3, mayChange=True,
        )
        self.nav_map_details = OnscreenText(
            text="", parent=self.nav_map, pos=(0, -0.275),
            scale=0.027, fg=(0.72, 0.82, 0.94, 1), sort=3, mayChange=True,
        )
        self.nav_map_legend = OnscreenText(
            text="", parent=self.nav_map, pos=(0,-0.307), scale=0.023,
            fg=(0.68,0.78,0.90,1), sort=3, mayChange=True,
        )
        for label, color in (
            (self.nav_map_title, (.80,.90,1,1)),
            (self.nav_map_scale, (.74,.84,.95,1)),
            (self.nav_map_status, (.52,.93,1,1)),
            (self.nav_map_details, (.72,.82,.94,1)),
            (self.nav_map_legend, (.68,.78,.90,1)),
        ):
            self.cockpit_contrast.text(label, color)
        self.nav_map.hide()
        self.crosshair = OnscreenText(
            text="+", parent=self.aspect2d, pos=(0, -0.016), scale=0.06,
            fg=(0.75, 0.86, 0.96, 0.8), shadow=(0, 0, 0, 1), sort=3,
        )
        self.crosshair.hide()
        self.cockpit = Cockpit(self, distance_label, velocity_label, speed_label, duration_label)
        self.object_info_panel = ObjectInfoPanel(self)

    def _reset_radar(self, clear_trail: bool = False) -> None:
        self.radar_frame = None
        self.radar_previous = self.flight.position_m if self.flight is not None else None
        if clear_trail:
            self._reset_encounters()
            self.radar_travelled = 0.0
            self.radar_trail.clear()
            if self.radar_previous is not None:
                self.radar_trail.append(self.radar_previous)
        self.nav_map_last = -100.0

    def _toggle_radar(self) -> None:
        if self.flight is not None and self.speed_entry is None:
            self.radar_local = not self.radar_local
            self._reset_radar()

    def _radar_radius(self):
        selected = RADAR_RANGES_M[getattr(self,"radar_range_index",0)]
        return local_radar_range(max(self.flight.speed.meters_per_second,hypot(*self.flight.velocity_m_s))) if selected is None else selected

    def _cycle_radar_range(self):
        if self.flight is None:
            self._enter_flight()
        if self.flight is not None and self.speed_entry is None:
            self.radar_local = True
            self.radar_range_index = (getattr(self,"radar_range_index",0)+1)%len(RADAR_RANGES_M)
            self._reset_radar()

    def _reset_encounters(self):
        self.closest_passes = {}
        self.between_frame_disks = set()

    def _record_encounters(self, before, after, previous_sun, sun, previous_fields, min_ratio):
        datasets = (
            ("minor",previous_fields[0],self.minor_positions_m,
             subtract(before,previous_sun),subtract(after,sun),self.minor_population.radius),
            ("observed star",previous_fields[1],self.star_positions_m,before,after,self.star_catalog.radii_m),
            ("model star",previous_fields[2],self.galaxy_positions_m,before,after,self.galaxy_model.radii_m),
        )
        for kind,old,new,start,end,radii in datasets:
            if old is None or new is None or (kind == "model star" and not self.galaxy_visible):
                continue
            encounter,missed = swept_encounters(old,new,start,end,radii,min_ratio)
            if encounter is None:
                continue
            best = self.closest_passes.get(kind)
            if best is None or encounter.distance_m < best.distance_m:
                self.closest_passes[kind] = encounter
            self.between_frame_disks.update((kind,int(index)) for index in missed)

    def _encounter_name(self,kind,index):
        if kind == "minor":
            return self.minor_population.name(index)
        if kind == "observed star":
            return self.star_catalog.stars[index].name
        return self.galaxy_model.name(index)

    def _encounter_status(self):
        lines = []
        if self.nearest_star is not None:
            kind,index,distance = self.nearest_star
            lines.append(f"Nearest catalogue/galaxy star: {self._encounter_name(kind,index)} | {distance_label(distance)}")
        for group, label in ((("minor",), "Closest minor pass"),(("observed star","model star"), "Closest other star pass")):
            candidates = [(self.closest_passes[kind].distance_m,kind,self.closest_passes[kind].index)
                          for kind in group if kind in self.closest_passes]
            if candidates:
                distance,kind,index = min(candidates)
                lines.append(f"{label}: {self._encounter_name(kind,index)} | {distance_label(distance)}")
        if self.between_frame_disks:
            lines.append(f"Disk-size crossings between frames: {len(self.between_frame_disks)} (geometric, not visibility)")
        return "\n".join(lines)+("\n" if lines else "")

    def _update_nav_map(self, sample, positions, moved_m: float) -> None:
        if self.flight is None or self.cockpit_hidden:
            self.nav_map.hide()
            self.crosshair.hide()
            self.nav_map_last = -100.0
            return
        self.nav_map.show()
        if self.sensor_enabled:
            self.crosshair.show()
        else:
            self.crosshair.hide()
        real_speed = moved_m / sample.elapsed_seconds if sample.elapsed_seconds else 0.0
        self.nav_map_status.setText(
            "MOVING" if real_speed > 0 else
            ("TARGET HOLD" if self.flight.arrived else "STOPPED")
        )
        if sample.session_elapsed_seconds - self.nav_map_last < 0.08:
            return
        self.nav_map_last = sample.session_elapsed_seconds
        ship_m = self.flight.position_m
        target_m = self._target_position(positions)
        if not self.radar_trail or self.flight.travelled_m > self.radar_travelled:
            self.radar_trail.append(ship_m)
        self.radar_travelled = self.flight.travelled_m
        extent = 0.177
        center_y = -0.015

        lines = LineSegs("navigation-map-lines")
        lines.setThickness(1.5)

        def point(x, y):
            return x*extent, 0, y*extent + center_y

        def mark(x, y, color, size=0.035):
            lines.setColor(*color)
            lines.moveTo(*point(x-size, y))
            lines.drawTo(*point(x+size, y))
            lines.moveTo(*point(x, y-size))
            lines.drawTo(*point(x, y+size))

        def radar_mark(x,y,depth,kind):
            weight = 1.-.6*min(abs(depth),1.)
            colors = {"minor":(.93,.65,.31,1), "catalog":(.66,.84,1.,1), "model":(.68,.68,.73,1), "external":(.80,.57,.97,1)}
            color = colors[kind]
            color = tuple(c*weight for c in color[:3])+(1.,)
            if kind == "catalog":
                mark(x,y,color,.013)
                return
            size = .016 if kind == "minor" else .013
            lines.setColor(*color)
            if kind in ("minor","external"):
                vertices = ((x-size,y),(x,y+size),(x+size,y),(x,y-size),(x-size,y))
            else:
                vertices = tuple((x+size*cos(i*pi/4),y+size*sin(i*pi/4)) for i in range(9))
            lines.moveTo(*point(*vertices[0]))
            for v in vertices[1:]:
                lines.drawTo(*point(*v))

        def circle(radius, color):
            lines.setColor(*color)
            for i in range(65):
                angle = 2*pi*i/64
                p = point(radius*cos(angle), radius*sin(angle))
                if i == 0:
                    lines.moveTo(*p)
                else:
                    lines.drawTo(*p)

        def draw_trail(project):
            previous = None
            lines.setColor(0.20, 0.69, 0.82, 1)
            for world in self.radar_trail:
                x, y, depth = project(world)
                if hypot(x, y) <= 0.98 and abs(depth) <= 0.98:
                    if previous is None:
                        lines.moveTo(*point(x, y))
                    else:
                        lines.drawTo(*point(x, y))
                    previous = (x, y)
                else:
                    previous = None

        def route(x, y, tx, ty):
            dx, dy = tx-x, ty-y
            if hypot(tx, ty) > 0.97:
                a = dx*dx + dy*dy
                if a:
                    b = x*dx + y*dy
                    c = x*x + y*y - 0.97**2
                    t = (-b + sqrt(max(0.0, b*b - a*c))) / a
                    tx, ty = x + dx*t, y + dy*t
            lines.setColor(0.95, 0.72, 0.29, 1)
            lines.moveTo(*point(x, y))
            lines.drawTo(*point(tx, ty))
            mark(tx, ty, (0.95, 0.72, 0.29, 1), 0.055)

        def heading_mark(x, y, hx, hy):
            length = hypot(hx, hy)
            if length:
                lines.setColor(0.52, 0.93, 1.0, 1)
                lines.moveTo(*point(x, y))
                lines.drawTo(*point(x+0.12*hx/length, y+0.12*hy/length))
            mark(x, y, (0.52, 0.93, 1.0, 1), 0.055)

        if self.radar_local:
            radius_m = self._radar_radius()
            frame = RadarFrame.at(ship_m, self.flight.direction, radius_m, self.flight.manual_direction(0,0,1))
            self.radar_frame = frame

            project = frame.coordinates
            self.nav_map_title.setText("LOCAL RADAR")
            circle(1.0, (0.27, 0.37, 0.46, 1))
            circle(0.5, (0.16, 0.28, 0.36, 1))
            mark(0, 0, (0.30, 0.39, 0.46, 1), 0.022)
            counts = {"minor":0,"catalog":0,"model":0}
            if self.minor_visible and self.view.markers:
                offsets = self.minor_positions_m - np.asarray(subtract(frame.anchor_m, positions["sun"]))
                visible,counts["minor"] = radar_contacts(offsets, frame.radius_m)
                projected = offsets[visible] @ np.asarray((frame.right, frame.forward, frame.normal)).T / frame.radius_m
                for bx,by,bz in projected:
                    radar_mark(bx,by,bz,"minor")
            for kind, field in (("catalog", self.star_positions_m), ("model", self.galaxy_positions_m)):
                if kind=="model" and not self.galaxy_visible:
                    continue
                offsets = field-np.asarray(frame.anchor_m)
                visible,counts[kind] = radar_contacts(offsets, frame.radius_m)
                projected = offsets[visible] @ np.asarray((frame.right,frame.forward,frame.normal)).T/frame.radius_m
                for bx,by,bz in projected:
                    radar_mark(bx,by,bz,kind)
            external=self.extra_positions_m[self.extras.renderable]-np.asarray(frame.anchor_m)
            visible,external_count=radar_contacts(external,frame.radius_m)
            projected=external[visible]@np.asarray((frame.right,frame.forward,frame.normal)).T/frame.radius_m
            for bx,by,bz in projected:
                radar_mark(bx,by,bz,"external")
            for key, world in positions.items():
                bx, by, bz = project(world)
                if hypot(bx, by, bz) <= 0.97:
                    mark(bx, by, (*PHYSICAL_BODIES[key].marker_color, 1), 0.035)
            draw_trail(project)
            tx, ty, depth = project(target_m)
            beyond_range = hypot(tx, ty, depth) > 1
            planar = hypot(tx, ty)
            if beyond_range and planar > 0:
                tx, ty = tx * .97 / planar, ty * .97 / planar
            route(0, 0, tx, ty)
            heading_mark(0, 0, 0, 1)
            mode = "AUTO speed" if self.radar_range_index == 0 else "FIXED"
            self.nav_map_scale.setText(f"{distance_label(frame.radius_m)} | {mode}")
            self.nav_map_details.setText(
                f"Minor {counts['minor']:,} | Obs. {counts['catalog']:,} | Model {counts['model']:,} | Ext. {external_count:,}"
            )
            self.nav_map_legend.setText("Amber minor | Blue star | Gray model | Violet ext.")
        else:
            sun = positions["sun"]
            observer = equatorial_to_ecliptic(subtract(ship_m, sun))
            target = equatorial_to_ecliptic(subtract(target_m, sun))
            range_au = max(50.0, hypot(*observer)/ASTRONOMICAL_UNIT_M*1.15,
                           hypot(*target)/ASTRONOMICAL_UNIT_M*1.15)
            range_m = range_au * ASTRONOMICAL_UNIT_M
            stellar_scale = range_m > 1.6*LIGHT_YEAR_M

            def project(world):
                delta = subtract(world, sun)
                x, y, z = (np.asarray(delta) @ ICRS_TO_GALACTIC.T if stellar_scale
                           else equatorial_to_ecliptic(delta))
                return x/range_m, y/range_m, z/range_m

            self.nav_map_title.setText("GALACTIC MAP (R)" if stellar_scale else "SYSTEM MAP (R)")
            if stellar_scale:
                for kind, field in (("catalog",self.star_positions_m),("model",self.galaxy_positions_m)):
                    if kind=="model" and not self.galaxy_visible:
                        continue
                    delta = (field-np.asarray(sun)) @ ICRS_TO_GALACTIC.T / range_m
                    valid = np.flatnonzero(np.hypot(delta[:,0],delta[:,1]) <= .97)
                    step = max(1, (len(valid)+219)//220)
                    for index in valid[::step]:
                        bx, by, _ = delta[index]
                        mark(bx, by, (.54,.66,.85,1) if kind=="catalog" else (.33,.41,.53,1), .009)
            if not stellar_scale and self.minor_visible and self.view.markers:
                for spec in POPULATIONS:
                    if spec.key == "oort-cloud" and range_au < 2500:
                        continue
                    bounds = self.minor_population.groups[spec.key]
                    step = max(1, (bounds.stop-bounds.start)//160)
                    for offset in self.minor_positions_m[bounds][::step]:
                        bx, by, _ = equatorial_to_ecliptic(tuple(offset))
                        bx, by = bx/range_m, by/range_m
                        if hypot(bx, by) <= .97:
                            mark(bx, by, spec.color, .008)
            for key, world in positions.items():
                if stellar_scale and key != "sun":
                    continue
                bx, by, _ = project(world)
                mark(bx, by, (*PHYSICAL_BODIES[key].marker_color, 1), 0.045 if key == "sun" else 0.026)
            draw_trail(project)
            x, y, _ = project(ship_m)
            tx, ty, _ = project(target_m)
            route(x, y, tx, ty)
            hx, hy, _ = (np.asarray(self.flight.direction) @ ICRS_TO_GALACTIC.T if stellar_scale
                         else equatorial_to_ecliptic(self.flight.direction))
            heading_mark(x, y, hx, hy)
            self.nav_map_scale.setText(f"Linear +/-{range_m/LIGHT_YEAR_M:,.1f} ly" if stellar_scale
                                       else f"Linear +/-{range_au:,.0f} AU")
            self.nav_map_details.setText("Cyan: ship/trail  |  Amber: target")
            self.nav_map_legend.setText("R: local radar | Shift+R: range")

        self.radar_previous = ship_m
        if self.nav_map_geometry is not None:
            self.nav_map_geometry.removeNode()
        self.nav_map_geometry = self.nav_map.attachNewNode(lines.create())
        self.nav_map_geometry.setDepthTest(False)
        self.nav_map_geometry.setDepthWrite(False)
        self.nav_map_geometry.setBin("fixed", 2)
        self.cockpit_contrast.lines(self.nav_map_geometry)

    def _update_sensor_overlay(self, positions):
        if self.sensor_geometry is not None:
            self.sensor_geometry.removeNode()
            self.sensor_geometry = None
        self.sensor_count = 0
        if self.cockpit_hidden or not self.sensor_enabled or self.flight is None or self.galaxy_overview:
            return
        origin = np.asarray(self.flight.position_m)
        radius = self._radar_radius()
        lines = LineSegs("sensor-contact-indicators")
        lines.setThickness(1.)
        aspect = self.getAspectRatio()
        projected = Point2()
        forward = np.asarray(self.flight.direction)

        def draw(offset, color, size=.009):
            distance = np.linalg.norm(offset)
            if distance <= 1. or np.dot(offset, forward) <= 0.:
                return
            direction = Point3(*map(float, offset/distance*100.))
            point = self.cam.getRelativePoint(self.render, direction)
            if not self.camLens.project(point, projected):
                return
            x, y = projected.x*aspect, projected.y
            lines.setColor(*color)
            lines.moveTo(x-size, 0, y)
            lines.drawTo(x, 0, y+size)
            lines.drawTo(x+size, 0, y)
            lines.drawTo(x, 0, y-size)
            lines.drawTo(x-size, 0, y)
            self.sensor_count += 1

        if self.minor_visible and self.view.markers:
            offsets = self.minor_positions_m - (origin-np.asarray(positions["sun"]))
            for index in radar_contact_indices(offsets, radius):
                if index not in self.minor_field.detailed_indices and not self.minor_field.visible_points[index]:
                    draw(offsets[index], (.50,.75,.80,.85))
        for field, visibility, color in (
            (self.star_positions_m, self.galaxy_field.visible_catalog, (.60,.78,.96,.85)),
            (self.galaxy_positions_m, self.galaxy_field.visible_model, (.47,.64,.81,.85)),
        ):
            if field is self.galaxy_positions_m and not self.galaxy_visible:
                continue
            offsets = field-origin
            for index in radar_contact_indices(offsets, radius):
                if not visibility[index]:
                    draw(offsets[index], color)
        indices=np.flatnonzero(self.extras.renderable)
        offsets=self.extra_positions_m[indices]-origin
        for k in radar_contact_indices(offsets,radius):
            index=indices[k]
            if not self.extra_field.visible[index]:
                draw(offsets[k],(.80,.57,.97,.88))
        for key, world in positions.items():
            offset = np.asarray(world)-origin
            if key not in self.visible_major and np.linalg.norm(offset) <= .97*radius:
                draw(offset, (.88,.74,.45,.90))
        if self.flight_target=="minor-object":
            selected=np.asarray(self._target_position(positions))-origin
            selected_distance=np.linalg.norm(selected)
            if selected_distance<=.97*radius:
                draw(selected,(.98,.75,.30,.95),.024)
        if self.sensor_count:
            self.sensor_geometry = self.aspect2d.attachNewNode(lines.create())
            self.sensor_geometry.setDepthTest(False)
            self.sensor_geometry.setDepthWrite(False)
            self.sensor_geometry.setTransparency(TransparencyAttrib.MAlpha)
            self.sensor_geometry.setBin("fixed", 0)

    def _toggle_cockpit(self):
        if self.speed_entry is not None:
            return
        self.cockpit_hidden = not self.cockpit_hidden
        if self.cockpit_hidden:
            self.cockpit.root.hide()
            self.details_open=False
            self.details_panel.hide()
            self.object_info_panel.close()
            self._close_target_menu()
            self._close_contacts()
            self._clear_reference()
        else:
            self.cockpit.root.show()
            self.nav_map_last=-100.

    def _toggle_details(self):
        if self.cockpit_hidden:
            self._toggle_cockpit()
        self.details_open=not self.details_open
        if self.details_open:
            self.details_panel.show()
        else:
            self.details_panel.hide()

    def _manual_flight(self):
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is None:
            return
        self.galaxy_overview=False
        self.minor_inspection=[]
        self.flight.disengage()
        if not self.flight.inertial:
            self.flight.stop()
        self.held.clear()

    def _toggle_inertial(self):
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is not None:
            self.flight.set_inertial(not self.flight.inertial)
            self.relative_assist=False
            self.relative_reference=None
            self.galaxy_overview=False
            self.minor_inspection=[]
            self.held.clear()

    def _toggle_relative(self):
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is None:
            return
        self.relative_assist=not getattr(self,"relative_assist",False)
        self.relative_reference=None
        self.flight.set_inertial(False)
        self.galaxy_overview=False
        self.minor_inspection=[]
        self.held.clear()

    def _toggle_fine(self):
        if self.speed_entry is None:
            self.fine_control=not getattr(self,"fine_control",False)

    def _menu_button(self, parent, text, x, y, width, callback, args=()):
        return DirectButton(text=text, parent=parent, pos=(x,0,y),
            text_scale=.035, text_pos=(0,-.011), text_fg=(.86,.92,.95,1),
            frameSize=(-width/2,width/2,-.038,.038), frameColor=(.085,.14,.18,1),
            relief=DGG.FLAT, command=callback, extraArgs=list(args), sortOrder=93)

    def _open_target_menu(self):
        if self.speed_entry is not None:
            return
        if self.target_menu is not None:
            self._close_target_menu()
            return
        self.held.clear()
        if self.cockpit_hidden:
            self._toggle_cockpit()
        self.target_menu=DirectFrame(parent=self.aspect2d, frameSize=(-.92,.92,-.72,.72),
            frameColor=(.032,.052,.065,.99), sortOrder=91)
        panel=self.target_menu
        OnscreenText(text="DESTINATION / CATALOGUES", parent=panel, pos=(0,.635),
            scale=.046, fg=(.84,.93,.96,1), sort=92)
        entries=[(body.title(),self.focus_on,(body,)) for body in KEY_TARGETS.values()]
        entries.extend((REGION_WAYPOINTS[key].name,self.select_region,(key,)) for key in KEY_REGIONS.values())
        for i,(name,callback,args) in enumerate(entries):
            self._menu_button(panel,name,-.60+(i%3)*.60,.53-(i//3)*.093,.568,
                self._choose_target_menu,(callback,args))
        items=(("Stars / J",self._open_star_dialog),("Moons / O",self._open_moon_dialog),
            ("Objects / V",self._open_extra_dialog),("Comets / TAB",self._open_object_dialog),
            ("Milky Way / Y",self._toggle_galaxy_overview),("Galaxy center / U",self._select_galactic_center),
            ("Home / Overview",self._overview),("Free / Orbit (F)",self._toggle_flight))
        for i,(name,callback) in enumerate(items):
            self._menu_button(panel,name,-.60+(i%3)*.60,-.04-(i//3)*.108,.568,
                self._choose_target_menu,(callback,()))
        self._menu_button(panel,"Close / Esc",0,-.60,.75,self._close_target_menu)

    def _choose_target_menu(self,callback,args):
        self._close_target_menu()
        callback(*args)
        if callback == self.focus_on:
            self._show_object_info("major",args[0])

    def _close_target_menu(self):
        menu=getattr(self,"target_menu",None)
        if menu is not None:
            menu.destroy()
            self.target_menu=None

    def _set_minor_contact(self,index):
        if not 0<=index<len(self.minor_positions_m) or self.flight is None:
            return
        self.flight.disengage()
        if not self.flight.inertial:
            self.flight.stop()
        self.relative_assist=False
        self.relative_reference=None
        self.contact_notice=""
        self.flight_target="minor-object"
        self.minor_target_index=int(index)
        self.stellar_target_index=None
        self.extra_target_index=None
        self.minor_inspection=[]
        self.galaxy_overview=False
        self.waypoint_offset=None
        self.minor_visible=True
        self.contact_notice="Contact selected - manual flight"
        self._clear_reference()
        self._reset_radar()

    def _open_contacts(self):
        if self.speed_entry is not None:
            return
        if getattr(self,"contact_dialog",None) is not None:
            self._close_contacts()
            return
        self._enter_flight()
        if self.flight is None or self.minor_positions_m is None:
            return
        self.held.clear()
        if self.cockpit_hidden:
            self._toggle_cockpit()
        self.contact_dialog=DirectFrame(parent=self.aspect2d, frameSize=(-.88,.88,-.75,.75),
            frameColor=(.032,.052,.065,.99), sortOrder=91)
        panel=self.contact_dialog
        OnscreenText(text="SMALL-BODY CONTACTS",parent=panel,pos=(0,.66),scale=.046,
            fg=(.84,.93,.96,1),sort=92)
        radius=self._radar_radius()
        indices=nearby_minor_indices(self.minor_positions_m,subtract(self.flight.position_m,self.positions["sun"]),radius,12)
        OnscreenText(text=f"Sensor range: {distance_label(radius)} | nearest contacts (snapshot)",parent=panel,
            pos=(0,.59),scale=.030,fg=(.64,.77,.82,1),sort=92)
        for row,index in enumerate(indices):
            target=add(self.positions["sun"],tuple(self.minor_positions_m[index]))
            solution=target_solution(self.flight,target)
            name=self.minor_population.name(int(index))
            text=f"{name}   |   {distance_label(solution.distance_m)}   |   AZ {solution.bearing_deg:+.1f}° / EL {solution.elevation_deg:+.1f}°"
            self._menu_button(panel,text,0,.49-row*.083,1.65,self._choose_contact,(int(index),))
        if not len(indices):
            OnscreenText(text="No modeled small bodies in this range. Increase radar range.",parent=panel,
                pos=(0,.31),scale=.033,fg=(.87,.76,.55,1),sort=92)
        self._menu_button(panel,"Range + / refresh",-.43,-.62,.76,self._refresh_contacts)
        self._menu_button(panel,"Close / Esc",.43,-.62,.76,self._close_contacts)

    def _refresh_contacts(self):
        self._close_contacts()
        self._cycle_radar_range()
        self._open_contacts()

    def _choose_contact(self,index):
        self._close_contacts()
        self._set_minor_contact(index)
        self._show_object_info("minor-object",index)

    def _close_contacts(self):
        menu=getattr(self,"contact_dialog",None)
        if menu is not None:
            menu.destroy()
            self.contact_dialog=None

    def _acquire_minor(self):
        if self.flight is None or self.minor_positions_m is None or self.speed_entry is not None:
            return
        index=acquire_minor_index(self.minor_positions_m,subtract(self.flight.position_m,self.positions["sun"]),
            self.flight.direction,self._radar_radius())
        if index is None:
            self.contact_notice="No small body within aim cone"
        else:
            self._set_minor_contact(index)

    def _invoke_control(self, action, callback, args=()) -> None:
        if getattr(self,"target_menu",None) is not None and action not in ("shift-t","escape","space"):
            return
        if getattr(self,"contact_dialog",None) is not None and action not in ("shift-n","escape","space"):
            return
        if getattr(self,"extra_dialog",None) is not None and action not in ("v","escape","space"):
            return
        if getattr(self, "star_dialog", None) is not None and action not in ("j", "escape","space"):
            return
        if getattr(self, "moon_dialog", None) is not None and action not in ("o", "escape","space"):
            return
        if getattr(self, "object_dialog", None) is not None and action not in ("tab", "escape","space"):
            return
        self.last_control = action.upper()
        callback(*args)

    def _bind_controls(self) -> None:
        commands = (
            *((key, self.focus_on, (target,)) for key, target in KEY_TARGETS.items()),
            *((key, self.select_region, (target,)) for key, target in KEY_REGIONS.items()),
            *((key, self._set_preset_speed, (multiple,)) for key, multiple in KEY_SPEEDS.items()),
            ("r", self._toggle_radar, ()),
            ("shift-r", self._cycle_radar_range, ()) ,
            ("wheel_up", self.zoom, (0.78,)),
            ("wheel_down", self.zoom, (1.28,)),
            ("home", self._overview, ()),
            ("m", self._toggle_markers, ()),
            ("x", self._toggle_sensor, ()),
            ("z", self._toggle_exposure, ()),
            ("l", self._toggle_labels, ()),
            ("p", self._toggle_reference, ()),
            ("shift-v", self._toggle_venus_radar, ()),
            ("f", self._toggle_flight, ()),
            ("g", self._start_autopilot, ()),
            ("shift-g", self._start_minor_inspection, ()),
            ("c", self._toggle_cruise, ()),
            ("space", self._stop_flight, ()),
            ("page_up", self._change_speed, (True,)),
            ("page_down", self._change_speed, (False,)),
            ("b", self._open_speed_entry, ()),
            ("h", self._toggle_minor_field, ()),
            ("n", self._select_nearest_minor, ()),
            ("tab", self._open_object_dialog, ()),
            ("y", self._toggle_galaxy_overview, ()),
            ("o", self._open_moon_dialog, ()),
            ("j", self._open_star_dialog, ()),
            ("v", self._open_extra_dialog, ()),
            ("k", self._nearest_catalog_star, ()),
            ("i", self._nearest_model_star, ()),
            ("u", self._select_galactic_center, ()),
            ("t", self._toggle_galaxy_model, ()) ,
            ("shift-h", self._toggle_cockpit, ()),
            ("shift-d", self._toggle_details, ()),
            ("shift-i", self._show_target_info, ()),
            ("mouse1", self._pick_window_object, ()),
            ("shift-t", self._open_target_menu, ()),
            ("shift-n", self._open_contacts, ()),
            ("shift-f", self._toggle_fine, ()),
            ("shift-m", self._toggle_relative, ()),
            ("shift-c", self._toggle_inertial, ()),
            ("enter", self._acquire_minor, ()),
            ("escape", self._escape, ()),
        )
        for key, callback, args in commands:
            self.accept(key, self._invoke_control, [key, callback, args])
        for key in ("arrow_left", "arrow_right", "arrow_up", "arrow_down", "w", "s", "a", "d", "q", "e", "insert", "delete"):
            self.accept(key, self._invoke_control, [key, self._press, (key,)])
            self.accept(f"{key}-up", self._release, [key])

    def windowEvent(self, win):
        super().windowEvent(win)
        if win != self.win or not hasattr(self, "held"):
            return
        properties = win.getProperties()
        if not properties.hasForeground():
            return
        foreground = properties.getForeground()
        if self.control_foreground is True and not foreground:
            self.held.clear()
        self.control_foreground = foreground

    def _turn_step(self, yaw: float, pitch: float) -> None:
        if self.speed_entry is not None:
            return
        factor=.05 if getattr(self,"fine_control",False) else 1.
        self._steer(yaw*factor, pitch*factor)

    def _steer(self, yaw: float, pitch: float) -> None:
        if getattr(self, "galaxy_overview", False):
            self.galaxy_yaw = (self.galaxy_yaw+yaw) % 360
            self.galaxy_pitch = max(-88., min(88., self.galaxy_pitch+pitch))
            return
        if self.flight is None:
            self.view.orbit(yaw, pitch)
        elif yaw or pitch:
            if self.flight.autopilot:
                self.flight.disengage() if self.flight.inertial else self.flight.stop()
            self.flight.steer(-yaw, pitch)

    def _press(self, key: str) -> None:
        if self.speed_entry is None:
            self.held.add(key)

    def _release(self, key: str) -> None:
        self.held.discard(key)

    def _toggle_sensor(self) -> None:
        if self.speed_entry is None:
            self.sensor_enabled = not self.sensor_enabled

    def _toggle_exposure(self) -> None:
        if self.speed_entry is None:
            self.exposure_index = (self.exposure_index+1) % len(EXPOSURE_MODES)

    def _toggle_markers(self) -> None:
        if self.speed_entry is not None:
            return
        self.view.markers = not self.view.markers
        self.nav_map_last = -100.0

    def _toggle_labels(self) -> None:
        if self.speed_entry is not None:
            return
        self.view.labels = not self.view.labels

    def _overview(self) -> None:
        if self.speed_entry is not None:
            return
        self.galaxy_overview = False
        self._clear_reference()
        if self.flight is not None:
            self.flight_speed_c = self.flight.speed.light_speed_multiple
            self.flight = None
        self.held.clear()
        self.view.overview()

    def _active_body(self) -> str:
        return self.view.focus if self.flight is None else self.flight_target

    def _reference_body(self):
        body = self._active_body()
        if body == "minor-object":
            comet = self.minor_population.known.get(self.minor_target_index)
            return comet.key if comet is not None else body
        return body

    def _toggle_minor_field(self) -> None:
        if self.speed_entry is None:
            self.minor_visible = not self.minor_visible
            self.nav_map_last = -100.0

    def _select_nearest_minor(self) -> None:
        if self.speed_entry is not None or self.minor_positions_m is None:
            return
        self._enter_flight()
        if self.flight is None:
            return
        region = self.flight_target if self.flight_target in REGION_WAYPOINTS else None
        if self.flight_target == "minor-object":
            region = self.minor_population.spec(self.minor_target_index).key
        index = self.minor_population.nearest(
            subtract(self.flight.position_m, self.positions["sun"]), self.minor_positions_m, region,
        )
        self._set_minor_contact(index)


    def _open_object_dialog(self):
        if self.speed_entry is not None:
            return
        if getattr(self, "object_dialog", None) is not None:
            self._close_object_dialog()
            return
        self.held.clear()
        panel = DirectFrame(parent=self.aspect2d, frameSize=(-.66,.66,-.48,.48),
                            frameColor=(.025,.045,.075,.98), sortOrder=85)
        self.object_dialog = panel
        self.object_widgets = [OnscreenText(text="KNOWN OBJECTS", parent=panel,
            pos=(0,.39), scale=.047, fg=(.88,.95,1,1), sort=86)]
        targets = [(comet.name, self._select_and_inform, (self._select_known_comet,(index,),"minor-object",index))
                   for index, comet in self.minor_population.known.items()]
        targets.extend((nebula.name, self._select_and_inform, (self._select_nebula,(key,),"nebula",key)) for key, nebula in NEBULAE.items())
        targets.append(("Close (TAB / Esc)", self._close_object_dialog, ()))
        for row, (label, callback, args) in enumerate(targets):
            self.object_widgets.append(DirectButton(text=label, parent=panel,
                pos=(0,0,.26-row*.12), text_scale=.034, text_pos=(0,-.011),
                frameSize=(-.56,.56,-.041,.041), text_fg=(.88,.94,1,1),
                frameColor=(.09,.15,.23,1), relief=DGG.FLAT,
                command=callback, extraArgs=list(args), sortOrder=87))

    def _close_object_dialog(self):
        if getattr(self, "object_dialog", None) is not None:
            for widget in self.object_widgets:
                widget.destroy()
            self.object_dialog.destroy()
            self.object_dialog = None

    def _select_known_comet(self, index):
        self._close_object_dialog()
        self._enter_flight()
        if self.flight is None or index not in self.minor_population.known:
            return
        self.flight.stop()
        self.relative_assist=False
        self.relative_reference=None
        self.contact_notice=""
        self.flight_target = "minor-object"
        self.minor_target_index = index
        self.stellar_target_index = None
        self.galaxy_overview = False
        self.waypoint_offset = None
        self.minor_visible = True
        self._clear_reference()
        self._reset_radar()

    def _select_nebula(self, key):
        self._close_object_dialog()
        if key in NEBULAE:
            self._select_galactic_waypoint(key)

    def _toggle_galaxy_overview(self) -> None:
        if self.speed_entry is not None:
            return
        self.galaxy_overview = not self.galaxy_overview
        self.held.clear()
        self._clear_reference()

    def _toggle_galaxy_model(self) -> None:
        if self.speed_entry is None:
            self.galaxy_visible = not self.galaxy_visible
            self.nav_map_last = -100.0

    def _select_stellar(self, kind, index) -> None:
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is None:
            return
        self.galaxy_overview = False
        self.flight.stop()
        self.relative_assist=False
        self.relative_reference=None
        self.contact_notice=""
        self.flight_target = kind
        self.stellar_target_index = index
        self.minor_target_index = None
        if kind == "model-star":
            self.galaxy_visible = True
        self._clear_reference()
        self._reset_radar()
        self._close_star_dialog()

    def _nearest_catalog_star(self) -> None:
        if self.speed_entry is not None or self.star_positions_m is None:
            return
        self._enter_flight()
        if self.flight is not None:
            self._select_stellar("catalog-star", self.star_catalog.nearest(
                self.flight.position_m, self.star_positions_m))

    def _nearest_model_star(self) -> None:
        if self.speed_entry is not None or self.galaxy_positions_m is None:
            return
        self._enter_flight()
        if self.flight is not None:
            self._select_stellar("model-star", self.galaxy_model.nearest(
                self.flight.position_m, self.galaxy_positions_m))

    def _select_galactic_center(self) -> None:
        self._select_galactic_waypoint("galactic-center")

    def _select_galactic_waypoint(self, key) -> None:
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is None:
            return
        self.galaxy_overview = False
        self.flight.stop()
        self.relative_assist=False
        self.relative_reference=None
        self.contact_notice=""
        self.flight_target = key
        self.stellar_target_index = None
        self.minor_target_index = None
        self._clear_reference()
        self._reset_radar()
        self._close_star_dialog()

    def _open_moon_dialog(self):
        if self.speed_entry is not None:
            return
        if getattr(self, "moon_dialog", None) is not None:
            self._close_moon_dialog()
            return
        self.held.clear()
        self.moon_dialog = DirectFrame(parent=self.aspect2d, frameSize=(-.98,.98,-.84,.84),
                                      frameColor=(.025,.045,.075,.99), sortOrder=90)
        panel = self.moon_dialog
        self.moon_widgets = []
        self.moon_widgets.append(OnscreenText(text="MOON NAVIGATION", parent=panel,
            pos=(0,.76), scale=.047, fg=(.88,.95,1,1), sort=91))
        self.moon_widgets.append(OnscreenText(text="Select a moon; G starts the autopilot in flight.",
            parent=panel, pos=(0,.69), scale=.031, fg=(.8,.89,1,1), sort=91))
        groups = (
            ("Earth / Mars", ["moon", "phobos", "deimos"]),
            ("Jupiter", [key for key, moon in SATELLITES.items() if moon.parent == "jupiter"]),
            ("Saturn", [key for key, moon in SATELLITES.items() if moon.parent == "saturn"]),
            ("Uranus", [key for key, moon in SATELLITES.items() if moon.parent == "uranus"]),
            ("Neptune", [key for key, moon in SATELLITES.items() if moon.parent == "neptune"]),
            ("Pluto", [key for key, moon in SATELLITES.items() if moon.parent == "pluto"]),
        )
        def button(label, x, y, callback, args=()):
            self.moon_widgets.append(DirectButton(text=label, parent=panel, pos=(x,0,y),
                text_scale=.030, text_pos=(0,-.010), frameSize=(-.21,.21,-.029,.029),
                text_fg=(.88,.94,1,1), frameColor=(.09,.15,.23,1), relief=DGG.FLAT,
                command=callback, extraArgs=list(args), sortOrder=92))
        columns = ((-.72, groups[0:2]),(-.24,groups[2:3]),(.24,groups[3:5]),(.72,groups[5:6]))
        for x, column in columns:
            y = .59
            for heading, names in column:
                self.moon_widgets.append(OnscreenText(text=heading.upper(), parent=panel, pos=(x,y),
                    scale=.032, fg=(.63,.8,.98,1), sort=91))
                for key in names:
                    y -= .064
                    label = "Earth's Moon" if key == "moon" else key.title()
                    button(label, x, y, self._select_moon, (key,))
                y -= .08
        button("Close (O / Esc)", .72, -.72, self._close_moon_dialog)

    def _close_moon_dialog(self):
        if getattr(self, "moon_dialog", None) is not None:
            for widget in self.moon_widgets:
                widget.destroy()
            self.moon_dialog.destroy()
            self.moon_dialog = None

    def _select_moon(self, key):
        self._close_moon_dialog()
        self.focus_on(key)
        self._show_object_info("major",key)

    def _open_star_dialog(self) -> None:
        if self.speed_entry is not None:
            return
        if self.star_dialog is not None:
            self._close_star_dialog()
            return
        self.held.clear()
        self.star_dialog = DirectFrame(
            parent=self.aspect2d, frameSize=(-.76,.76,-.60,.60),
            frameColor=(.025,.045,.075,.98), sortOrder=80
        )
        panel = self.star_dialog
        self.star_dialog_title = OnscreenText(
            text=f"STELLAR NAVIGATION   |   {len(self.star_catalog):,} catalogue stars",
            parent=panel, pos=(0,.51), scale=.044, fg=(.88,.95,1,1), sort=81)
        self.star_dialog_status = OnscreenText(
            text="Choose a named star or enter its name / HIP or Gaia DR3 ID.",
            parent=panel, pos=(0,.43), scale=.033, fg=(.8,.89,1,1), mayChange=True, sort=81)
        self.star_entry = DirectEntry(
            parent=panel, pos=(-.65,0,.33), scale=.046, width=23,
            initialText="", numLines=1, focus=1, suppressKeys=1,
            command=self._search_star, sortOrder=82)
        self.star_dialog_widgets = []
        def item(label, x, y, callback, args=()):
            btn = DirectButton(text=label, parent=panel, pos=(x,0,y),
                               text_scale=.034, text_pos=(0,-.011),
                               frameSize=(-.32,.32,-.033,.033), text_fg=(.88,.94,1,1),
                               frameColor=(.09,.15,.23,1), relief=DGG.FLAT,
                               command=callback, extraArgs=list(args), sortOrder=83)
            self.star_dialog_widgets.append(btn)
        for i, star in enumerate(SEED_STARS):
            distance = np.linalg.norm(self.star_positions_m[i])/LIGHT_YEAR_M
            item(f"{star.name}  ({distance:.2f} ly)", -.35 if i%2==0 else .35,
                 .22-(i//2)*.082, self._select_and_inform, (self._select_stellar,("catalog-star",i),"catalog-star",i))
        item("K  Nearest catalogue star", -.35, -.15, self._nearest_catalog_star)
        item("I  Nearest model star", .35, -.15, self._nearest_model_star)
        item("Galactic center", -.35, -.25, self._select_galactic_waypoint, ("galactic-center",))
        item("Far side of galaxy", .35, -.25, self._select_galactic_waypoint, ("far-side-disk",))
        item("V  External objects", -.35, -.49, self._switch_extra_dialog)
        item("Close", .35, -.49, self._close_star_dialog)
        self.star_dialog_hint = OnscreenText(
            text="After choosing a target, set travel speed and press G.",
            parent=panel, pos=(0,-.38), scale=.033, fg=(.75,.85,.98,1), sort=81)

    def _search_star(self, query) -> None:
        index = self.star_catalog.find(query)
        if index is None:
            matches=self.extras.matches(query) if query.strip() else []
            if len(matches)==1:
                self._close_star_dialog()
                self._select_extra_info(matches[0])
                return
            self.star_dialog_status.setText("Name / ID not found or ambiguous. Use V for other types.")
            self.star_entry["focus"] = 1
        else:
            self._select_and_inform(self._select_stellar,("catalog-star",index),"catalog-star",index)

    def _close_star_dialog(self) -> None:
        if getattr(self, "star_dialog", None) is not None:
            self.star_entry.destroy()
            for widget in self.star_dialog_widgets:
                widget.destroy()
            self.star_dialog_title.destroy()
            self.star_dialog_status.destroy()
            self.star_dialog_hint.destroy()
            self.star_dialog.destroy()
            self.star_entry = None
            self.star_dialog = None

    def _switch_extra_dialog(self):
        self._close_star_dialog()
        self._open_extra_dialog()

    def _open_extra_dialog(self):
        if self.speed_entry is not None:
            return
        if self.extra_dialog is not None:
            self._close_extra_dialog()
            return
        self.held.clear()
        self.extra_dialog=DirectFrame(parent=self.aspect2d,frameSize=(-1.08,1.08,-.85,.85),
                                    frameColor=(.025,.045,.075,.99),sortOrder=100)
        panel=self.extra_dialog
        self.extra_dialog_widgets=[]
        self.extra_result_widgets=[]
        self.extra_category=None
        self.extra_query=""
        self.extra_page=0

        def button(label,x,y,w,callback,args=()):
            b=DirectButton(text=label,parent=panel,pos=(x,0,y),text_scale=.029,
                text_pos=(0,-.01),frameSize=(-w,w,-.029,.029),text_fg=(.88,.94,1,1),
                frameColor=(.09,.15,.23,1),relief=DGG.FLAT,command=callback,
                extraArgs=list(args),sortOrder=102)
            self.extra_dialog_widgets.append(b)
            return b

        self.extra_dialog_widgets.append(OnscreenText(text="EXTERNAL OBJECTS  |  OBSERVATIONS / SCIENTIFIC CANDIDATES",
            parent=panel,pos=(0,.78),scale=.037,fg=(.88,.95,1,1),sort=101))
        self.extra_entry=DirectEntry(parent=panel,pos=(-.99,0,.68),scale=.038,width=36,
            initialText="",numLines=1,focus=1,suppressKeys=1,command=self._search_extra,sortOrder=102)
        button("Search",.78,.68,.23,self._apply_extra_search)
        for i,category in enumerate((None,*CATEGORIES)):
            row,col=divmod(i,5)
            label="All objects" if category is None else category
            button(label,-.84+col*.42,.57-row*.065,.203,self._extra_category,(category,))
        self.extra_dialog_status=OnscreenText(text="",parent=panel,pos=(0,.34),
            scale=.031,fg=(.8,.89,1,1),mayChange=True,sort=101)
        self.extra_dialog_widgets.append(self.extra_dialog_status)
        button("Previous",-.73,-.69,.29,self._extra_turn_page,(-1,))
        button("Next",0,-.69,.29,self._extra_turn_page,(1,))
        button("Close (V / Esc)",.73,-.69,.29,self._close_extra_dialog)
        self.extra_dialog_widgets.append(OnscreenText(text="Select an entry for information. G flies only to available targets.",
            parent=panel,pos=(0,-.78),scale=.030,fg=(.75,.85,.98,1),sort=101))
        self._refresh_extra_dialog()

    def _apply_extra_search(self):
        self._search_extra(self.extra_entry.get())

    def _search_extra(self,query):
        self.extra_query=query.strip()
        self.extra_page=0
        self._refresh_extra_dialog()

    def _extra_category(self,category):
        self.extra_category=category
        self.extra_query=""
        self.extra_entry.enterText("")
        self.extra_page=0
        self._refresh_extra_dialog()

    def _extra_turn_page(self,step):
        self.extra_page=max(0,self.extra_page+step)
        self._refresh_extra_dialog()

    def _refresh_extra_dialog(self):
        for widget in self.extra_result_widgets:
            widget.destroy()
        self.extra_result_widgets=[]
        matches=self.extras.matches(self.extra_query,self.extra_category)
        if not self.extra_query:
            matches.sort(key=lambda i:(not self.extras.targets[i].available,
                np.linalg.norm(self.extra_positions_m[i]) if self.extras.targets[i].available else float("inf")))
        page_size=13
        pages=max(1,(len(matches)+page_size-1)//page_size)
        self.extra_page=min(self.extra_page,pages-1)
        self.extra_dialog_status.setText(f"{self.extra_category or 'All types'}  |  {len(matches):,} results   |   Page {self.extra_page+1}/{pages}   |   Distance from Sun")
        for row,i in enumerate(matches[self.extra_page*page_size:(self.extra_page+1)*page_size]):
            t=self.extras.targets[i]
            name=t.name
            d=np.linalg.norm(self.extra_positions_m[i])/LIGHT_YEAR_M
            suffix=("information only" if not t.available else
                    f"{d:,.2f} ly | host waypoint" if t.mode=="waypoint" else f"{d:,.2f} ly")
            label=f"{name[:43]}  |  {t.category}  |  {suffix}"
            b=DirectButton(text=label,parent=self.extra_dialog,pos=(0,0,.273-row*.069),
                text_scale=.031,text_pos=(0,-.011),frameSize=(-.99,.99,-.030,.030),
                text_fg=(.88,.94,1,1),frameColor=(.07,.12,.19,1),relief=DGG.FLAT,
                command=self._select_extra_info,extraArgs=[i],sortOrder=102)
            self.extra_result_widgets.append(b)

    def _close_extra_dialog(self):
        if getattr(self,"extra_dialog",None) is None:
            return
        self.extra_entry.destroy()
        for widget in self.extra_result_widgets+self.extra_dialog_widgets:
            widget.destroy()
        self.extra_dialog.destroy()
        self.extra_dialog=None

    def _select_extra(self,index):
        if self.speed_entry is not None:
            return
        target=self.extras.targets[index]
        if not target.available:
            if self.extra_dialog is not None:
                self.extra_dialog_status.setText("No reliable distance in catalogue; target cannot be flown to.")
            return
        self._enter_flight()
        if self.flight is None:
            return
        self.flight.stop()
        self.relative_assist=False
        self.relative_reference=None
        self.contact_notice=""
        self.flight_target="external-object"
        self.extra_target_index=index
        self.stellar_target_index=None
        self.minor_target_index=None
        self.minor_inspection=[]
        self.galaxy_overview=False
        self._clear_reference()
        self._reset_radar()
        self._close_extra_dialog()
        self._close_star_dialog()

    def _select_and_inform(self, callback, args, kind, key):
        callback(*args)
        self._show_object_info(kind,key)

    def _select_extra_info(self,index):
        if self.speed_entry is not None:
            return
        if self.extras.targets[index].available:
            self._select_extra(index)
        else:
            self._close_extra_dialog()
        self._show_object_info("external-object",index)

    def _show_object_info(self, kind, key):
        panel = getattr(self,"object_info_panel",None)
        if panel is None or key is None:
            return
        record = object_info(self,kind,key)
        if record is not None:
            panel.show((kind,key),record)

    def _show_target_info(self):
        panel = getattr(self,"object_info_panel",None)
        if panel is None:
            return
        if panel.key is not None:
            panel.close()
            return
        target = self.view.focus if self.flight is None else self.flight_target
        if target in PHYSICAL_BODIES:
            self._show_object_info("major",target)
        elif target in NEBULAE:
            self._show_object_info("nebula",target)
        elif target == "minor-object":
            self._show_object_info(target,self.minor_target_index)
        elif target in ("catalog-star","model-star"):
            self._show_object_info(target,self.stellar_target_index)
        elif target == "external-object":
            self._show_object_info(target,self.extra_target_index)

    def _pick_window_object(self):
        if self.galaxy_overview or self.details_open or self.speed_entry is not None or not self.mouseWatcherNode.hasMouse():
            return
        if any(getattr(self,name,None) is not None for name in
               ("target_menu","contact_dialog","extra_dialog","star_dialog","moon_dialog","object_dialog")):
            return
        point = self.mouseWatcherNode.getMouse()
        aspect = self.getAspectRatio()
        if self.object_info_panel.contains(point.x*aspect,point.y):
            return
        if not self.cockpit_hidden and point.y < -1+.802*min(1.,aspect/1.6):
            return
        near, far = Point3(), Point3()
        if not self.camLens.extrude(point,near,far):
            return
        ray = self.cam.getQuat(self.render).xform(far-near)
        groups = []
        major = list(self.visible_major)
        groups.append(("major",major,[self.positions[k] for k in major],
            [PHYSICAL_BODIES[k].radius_m.value for k in major],False))
        minor = np.unique(np.concatenate((np.flatnonzero(self.minor_field.visible_points),
            np.array(list(self.minor_field.detailed_indices),dtype=int))))
        groups.append(("minor-object",minor,self.minor_positions_m[minor]+np.asarray(self.positions["sun"]),
            self.minor_population.radius[minor],False))
        for kind, field, visibility, radii in (
            ("catalog-star",self.star_positions_m,self.galaxy_field.visible_catalog,self.star_catalog.radii_m),
            ("model-star",self.galaxy_positions_m,self.galaxy_field.visible_model,self.galaxy_model.radii_m)):
            ids = np.flatnonzero(visibility)
            groups.append((kind,ids,field[ids],radii[ids],False))
        ids = np.unique(np.concatenate((np.flatnonzero(self.extra_field.visible),
            np.array(list(self.extra_field.resolved),dtype=int))))
        for extended in (False,True):
            subset = ids[np.isin(self.extras.mode[ids],("cluster","remnant","disk"))==extended]
            groups.append(("external-object",subset,self.extra_positions_m[subset],self.extras.radius[subset],extended))
        keys = [k for k in NEBULAE if not self.nebula_field.nodes[k].isHidden()]
        groups.append(("nebula",keys,[NEBULAE[k].center_m for k in keys],[NEBULAE[k].radius_m for k in keys],True))
        tolerance = np.deg2rad(self.camLens.getFov()[1])*7/max(1,self.win.getYSize())
        result = pick_objects(tuple(ray),self.info_eye_world,groups,tolerance)
        if result is not None:
            self._show_object_info(*result)

    def _update_object_info(self):
        panel = self.object_info_panel
        if panel.key is None:
            return
        panel.resize()
        kind,key = panel.key
        position, velocity = None,None
        if kind == "major":
            position = self.positions[key]
            velocity = self.states[key].velocity_m_s
        elif kind == "minor-object":
            position = self.minor_positions_m[key]+np.asarray(self.positions["sun"])
            velocity = self.minor_population.velocity_m_s(key,self.galaxy_epoch)+np.asarray(self.states["sun"].velocity_m_s)
        elif kind == "catalog-star":
            position = self.star_positions_m[key]
            velocity = self.star_catalog.velocity_m_s[key]
        elif kind == "model-star":
            position = self.galaxy_positions_m[key]
            velocity = self.galaxy_model.velocity_m_s(key,self.galaxy_epoch)
        elif kind == "external-object" and self.extras.targets[key].available:
            position = self.extra_positions_m[key]
            velocity = self.extras.velocity_m_s(key,self.galaxy_epoch,self.star_catalog.velocity_m_s)
        elif kind == "nebula":
            position = NEBULAE[key].center_m
        if position is None:
            panel.live.setText("Information only | no navigation point")
            return
        offset = np.asarray(position)-self.info_eye_world
        distance = float(np.linalg.norm(offset))
        delay = distance/LIGHT_SPEED_M_S
        light_time = f"{delay*1000:.3g} ms" if delay < 1. else duration_label(delay)
        line = f"Model range: {distance_label(distance)} | light travel: {light_time}"
        if self.flight is not None and not self.galaxy_overview and velocity is not None and self.sublight_clock.rate is not None:
            ratio = doppler_ratio(self.flight.velocity_m_s,velocity,offset)
            if ratio is not None:
                line += f"\nSR Doppler f(obs)/f(emit): {ratio:.6g} (diagnostic)"
        panel.live.setText(line)

    def _enter_flight(self) -> None:
        if self.flight is not None or not self.positions:
            return
        self._clear_reference()
        camera_offset = scale(self.view.camera_position, self.view.meters_per_unit)
        self.galaxy_overview = False
        self.flight = FlightState(add(self.positions[self.view.focus], camera_offset))
        self.sublight_clock = SublightClock()
        self.relative_assist=False
        self.relative_reference=None
        self.flight.orient(scale(camera_offset, -1.0))
        self.flight.set_speed(self.flight_speed_c)
        self.flight_target = self.view.focus
        self.stellar_target_index = None
        self.minor_target_index = None
        self.waypoint_offset = None
        self._reset_radar(clear_trail=True)
        self.held.clear()

    def _toggle_flight(self) -> None:
        if self.speed_entry is not None:
            return
        self.galaxy_overview = False
        if self.flight is None:
            self._enter_flight()
            return
        body = self.flight_target if self.flight_target in PHYSICAL_BODIES else "sun"
        offset = subtract(self.flight.position_m, self.positions[body])
        self.view.focus = body
        self.view.distance_m = max(
            PHYSICAL_BODIES[body].radius_m.value * 1.12, hypot(*offset)
        )
        yaw, pitch = angles(offset)
        self.view.yaw_deg = yaw
        self.view.pitch_deg = max(-88.0, min(88.0, pitch))
        self.flight_speed_c = self.flight.speed.light_speed_multiple
        self.flight = None
        self.held.clear()
        self._clear_reference()

    def select_region(self, key: str) -> None:
        if self.speed_entry is not None:
            return
        self.galaxy_overview = False
        self._enter_flight()
        if self.flight is None:
            return
        self._clear_reference()
        self.flight.stop()
        self.relative_assist=False
        self.relative_reference=None
        self.contact_notice=""
        self.flight_target = key
        self.stellar_target_index = None
        self.minor_target_index = None
        self.waypoint_offset = REGION_WAYPOINTS[key].offset_from_sun(
            subtract(self.flight.position_m, self.positions["sun"])
        )

    def _target_position(self, positions):
        if self.flight_target=="external-object":
            return tuple(self.extra_positions_m[self.extra_target_index])
        if self.flight_target in PHYSICAL_BODIES:
            return positions[self.flight_target]
        if self.flight_target == "minor-object":
            return add(positions["sun"], tuple(self.minor_positions_m[self.minor_target_index]))
        if self.flight_target == "catalog-star":
            return tuple(self.star_positions_m[self.stellar_target_index])
        if self.flight_target == "model-star":
            return tuple(self.galaxy_positions_m[self.stellar_target_index])
        if self.flight_target in NEBULAE:
            return tuple(NEBULAE[self.flight_target].center_m)
        if self.flight_target in GALACTIC_TARGETS:
            return self.galaxy_model.waypoint_m(self.flight_target, self.galaxy_epoch)
        return add(positions["sun"], self.waypoint_offset)

    def _target_velocity(self):
        target = self.flight_target
        if target in PHYSICAL_BODIES:
            state = self.states.get(target)
            return state.velocity_m_s if state is not None else None
        if target in REGION_WAYPOINTS or target == "minor-object":
            sun = self.states.get("sun")
            if sun is None:
                return None
            if target == "minor-object":
                return np.asarray(sun.velocity_m_s) + self.minor_population.velocity_m_s(
                    self.minor_target_index, self.galaxy_epoch)
            return sun.velocity_m_s
        if target == "catalog-star":
            return self.star_catalog.velocity_m_s[self.stellar_target_index]
        if target == "model-star" or target in GALACTIC_TARGETS:
            index = self.stellar_target_index if target == "model-star" else None
            return self.galaxy_model.velocity_m_s(index, self.galaxy_epoch)
        if target == "external-object":
            return self.extras.velocity_m_s(self.extra_target_index, self.galaxy_epoch,
                                            self.star_catalog.velocity_m_s)
        if target in NEBULAE:
            return (0., 0., 0.)
        return None

    def _stop_radius(self) -> float:
        if self.flight_target=="external-object":
            return self.extras.stop_radius(self.extra_target_index,self.extra_positions_m[self.extra_target_index])
        if self.flight_target in PHYSICAL_BODIES:
            return arrival_radius(self.flight_target, PHYSICAL_BODIES[self.flight_target].radius_m.value)
        if self.flight_target == "minor-object":
            return float(self.minor_population.radius[self.minor_target_index]) * 4.2
        if self.flight_target == "catalog-star":
            return float(self.star_catalog.radii_m[self.stellar_target_index])*4.2
        if self.flight_target == "model-star":
            return float(self.galaxy_model.radii_m[self.stellar_target_index])*4.2
        if self.flight_target in NEBULAE:
            return 0.0
        if self.flight_target in GALACTIC_TARGETS:
            return LIGHT_YEAR_M*.05
        return 0.0

    def _smooth_approach(self) -> bool:
        return self.flight_target in PHYSICAL_BODIES or self.flight_target in (
            "minor-object", "catalog-star", "model-star", "external-object",
        )

    def _target_name(self) -> str:
        if self.flight_target=="external-object":
            t=self.extras.targets[self.extra_target_index]
            return t.name+(" (host waypoint)" if t.mode=="waypoint" else "")
        if self.flight_target == "catalog-star":
            return self.star_catalog.stars[self.stellar_target_index].name
        if self.flight_target == "model-star":
            return self.galaxy_model.name(self.stellar_target_index)
        if self.flight_target in NEBULAE:
            return NEBULAE[self.flight_target].name
        if self.flight_target in GALACTIC_TARGETS:
            return GALACTIC_TARGETS[self.flight_target]
        if self.flight_target == "minor-object":
            return self.minor_population.name(self.minor_target_index)
        if self.flight_target in REGION_WAYPOINTS:
            return REGION_WAYPOINTS[self.flight_target].name + " waypoint"
        return self.flight_target.title()

    def _inspection_active(self):
        if not getattr(self,"minor_inspection",[]) or self.flight is None or not (self.flight.autopilot or self.flight.arrived):
            return False
        if self.flight_target=="external-object":
            return getattr(self,"inspection_kind",None)=="external-object" and self.extra_target_index==self.inspection_index
        return self.flight_target=="minor-object" and self.minor_target_index==self.inspection_index


    def _navigation_target(self, positions):
        center = self._target_position(positions)
        return add(center, self.minor_inspection[0]) if self._inspection_active() else center

    def _navigation_stop_radius(self):
        if not self._inspection_active():
            return self._stop_radius()
        if self.flight_target=="external-object":
            t=self.extras.targets[self.extra_target_index]
            return max(t.radius_m*.05,64*max(abs(np.spacing(float(x))) for x in self.extra_positions_m[self.extra_target_index]))
        return float(self.minor_population.radius[self.minor_target_index])*.05


    def _start_minor_inspection(self):
        if self.speed_entry is not None:
            return
        if self.flight_target=="external-object":
            if self.flight is None:
                return
            i=self.extra_target_index
            t=self.extras.targets[i]
            if t.mode!="planet":
                return
            center=self.extra_positions_m[i]
            offset=center-self.star_positions_m[t.host]
            self.minor_inspection=sunlit_inspection_offsets(
                np.asarray(self.flight.position_m)-center,offset,t.radius_m)
            self.inspection_index=i
            self.inspection_kind="external-object"
            self._reset_encounters()
            self.relative_assist=False
            self.relative_reference=None
            self.flight.start_autopilot()
            self.flight.orient(subtract(self._navigation_target(self.positions),self.flight.position_m))
            self.held.clear()
            self.galaxy_overview=False
            self._reset_radar()
            return
        if self.flight_target != "minor-object":
            self._select_nearest_minor()
        if self.flight is None or self.flight_target != "minor-object":
            return
        index = self.minor_target_index
        center = self._target_position(self.positions)
        self.minor_inspection = sunlit_inspection_offsets(
            subtract(self.flight.position_m,center), self.minor_positions_m[index],
            float(self.minor_population.radius[index]),
        )
        self.inspection_index = index
        self.inspection_kind = "minor-object"
        self._reset_encounters()
        self.relative_assist=False
        self.relative_reference=None
        self.flight.start_autopilot()
        self.flight.orient(subtract(self._navigation_target(self.positions),self.flight.position_m))
        self.held.clear()
        self.galaxy_overview = False
        self._reset_radar()

    def _advance_flight(self, elapsed, positions, manual):
        flight = self.flight
        if hypot(*manual) > 0.:
            self.minor_inspection = []
        was_autopilot = flight.autopilot
        inspection = self._inspection_active()
        reference_displacement=None
        if getattr(self,"relative_assist",False) and not (flight.autopilot or flight.cruise or flight.inertial):
            key=(self.flight_target,getattr(self,"minor_target_index",None),getattr(self,"stellar_target_index",None),
                 getattr(self,"extra_target_index",None))
            current=np.asarray(self._target_position(positions))
            previous=self.relative_reference
            if previous is not None and previous[0]==key and elapsed>0.:
                reference_displacement=tuple(current-previous[1])
            else:
                reference_displacement=(0.,0.,0.)
            self.relative_reference=(key,current)
        else:
            self.relative_reference=None
        moved = flight.advance(elapsed, self._navigation_target(positions),
                               self._navigation_stop_radius(), manual, smooth_approach=self._smooth_approach(),
                               reference_displacement=reference_displacement)
        if inspection and was_autopilot and flight.arrived:
            if len(self.minor_inspection) > 1:
                self.minor_inspection.pop(0)
                flight.start_autopilot()
            else:
                flight.orient(subtract(self._target_position(positions),flight.position_m))
        return moved

    def _start_autopilot(self) -> None:
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is not None:
            self.minor_inspection = []
            self.galaxy_overview = False
            self.held.clear()
            self._reset_encounters()
            self.relative_assist=False
            self.relative_reference=None
            self.flight.start_autopilot()
            self.flight.orient(subtract(self._target_position(self.positions), self.flight.position_m))
            self._reset_radar()

    def _toggle_cruise(self) -> None:
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is None:
            return
        cruising = not self.flight.cruise
        self.flight.stop()
        self.flight.inertial = False
        self.relative_assist=False
        self.relative_reference=None
        self.flight.cruise = cruising

    def _stop_flight(self) -> None:
        if self.speed_entry is None and self.flight is not None:
            self.minor_inspection = []
            self.flight.stop()
            self.relative_assist=False
            self.relative_reference=None
            self.held.clear()

    def _set_preset_speed(self, multiple: float) -> None:
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is not None:
            self.flight.set_speed(multiple)
            self.nav_map_last = -100.0

    def _change_speed(self, increase: bool) -> None:
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is not None:
            self.flight.change_speed(increase)
            self.nav_map_last = -100.0

    def _open_speed_entry(self) -> None:
        if self.speed_entry is not None:
            return
        self._enter_flight()
        if self.flight is None:
            return
        self.held.clear()
        self.speed_prompt = OnscreenText(
            text=f"Set speed: Warp 1-30, Impulse % c, c, km/s or m/s\nCurrent: {drive_speed(self.flight.speed.light_speed_multiple)}",
            parent=self.aspect2d, pos=(0, 0.28), scale=0.05, fg=(1, 1, 1, 1),
            bg=(0.025, 0.035, 0.055, 1), mayChange=True, sort=60,
        )
        self.speed_entry = DirectEntry(
            parent=self.aspect2d, pos=(-0.58, 0, 0.06), scale=0.065,
            width=12, numLines=1, initialText="",
            focus=1, command=self._apply_speed, suppressKeys=1, sortOrder=61,
        )
        self.speed_shortcuts=[]
        for x, multiple in ((-.45,1e8),(0.,1e10),(.45,1e12)):
            self.speed_shortcuts.append(DirectButton(text=f"Ext {multiple:.0e} c", parent=self.aspect2d,
                pos=(x,0,-.10), text_scale=.039, text_pos=(0,-.012), frameSize=(-.20,.20,-.041,.041),
                text_fg=(.86,.94,.96,1), frameColor=(.08,.14,.18,1), relief=DGG.FLAT,
                command=self._apply_speed, extraArgs=[str(multiple)], sortOrder=62))
        self.speed_cancel = DirectButton(
            text="Cancel", parent=self.aspect2d, pos=(0.44, 0, 0.06),
            scale=0.052, command=self._close_speed_entry, sortOrder=62,
        )

    def _apply_speed(self, text: str) -> None:
        try:
            self.flight.set_speed(parse_speed(text))
        except ValueError:
            self.speed_prompt.setText("Invalid: Warp 1-30, Impulse 0-<100% c, or 0-1e12 c.\nEnter: apply")
            self.speed_entry["focus"] = 1
            return
        self._close_speed_entry()
        self.nav_map_last = -100.0

    def _close_speed_entry(self) -> None:
        for shortcut in getattr(self,"speed_shortcuts",[]):
            shortcut.destroy()
        self.speed_shortcuts=[]
        if self.speed_entry is not None:
            self.speed_entry.destroy()
            self.speed_entry = None
        if self.speed_prompt is not None:
            self.speed_prompt.destroy()
            self.speed_prompt = None
        if self.speed_cancel is not None:
            self.speed_cancel.destroy()
            self.speed_cancel = None

    def _escape(self) -> None:
        if getattr(self,"contact_dialog",None) is not None:
            self._close_contacts()
        elif getattr(self,"target_menu",None) is not None:
            self._close_target_menu()
        elif getattr(self,"details_open",False):
            self._toggle_details()
        elif getattr(self,"extra_dialog",None) is not None:
            self._close_extra_dialog()
        elif getattr(self, "object_dialog", None) is not None:
            self._close_object_dialog()
        elif getattr(self, "moon_dialog", None) is not None:
            self._close_moon_dialog()
        elif getattr(self, "star_dialog", None) is not None:
            self._close_star_dialog()
        elif self.speed_entry is not None:
            self._close_speed_entry()
        elif getattr(self,"object_info_panel",None) is not None and self.object_info_panel.key is not None:
            self.object_info_panel.close()
        elif self.reference_image is not None or self.reference_caption is not None:
            self._clear_reference()
        else:
            self.userExit()


    def _clear_reference(self) -> None:
        if self.reference_image is not None:
            self.reference_image.destroy()
            self.reference_image = None
        if self.reference_caption is not None:
            self.reference_caption.destroy()
            self.reference_caption = None

    def _toggle_reference(self) -> None:
        if self.speed_entry is not None:
            return
        if self.reference_image is not None or self.reference_caption is not None:
            self._clear_reference()
            return

        body = self._reference_body()
        if body == "minor-object" or body in ("catalog-star", "model-star") or body in GALACTIC_TARGETS or body in NEBULAE:
            return
        source = asset_source(body, "photo") or asset_source(body)
        texture = load_asset(source) if source is not None else None
        if texture is None:
            self.reference_caption = OnscreenText(
                text="No source image cached for this body.\nRun --download-textures first.  P: close",
                parent=self.aspect2d, pos=(0, -0.5), scale=0.043,
                fg=(1, 1, 1, 1), bg=(0.025, 0.035, 0.055, 0.96), sort=51,
            )
            return

        path = asset_path(source)
        from panda3d.core import PNMImage

        original = PNMImage()
        if not original.read(Filename.fromOsSpecific(str(path))):
            return
        ratio = original.getXSize() / original.getYSize()
        half_height = min(0.61, 0.80 * self.getAspectRatio() / ratio)
        half_width = half_height * ratio
        self.reference_image = OnscreenImage(
            image=texture, parent=self.aspect2d, pos=(0, 0, 0.06),
            scale=(half_width, 1, half_height), sort=50,
        )
        credit = source.credit if recorded_source(source, path) else "Source unverified"
        self.reference_caption = OnscreenText(
            text=f"{source_description(source)}\n{credit}\nP: close original image",
            parent=self.aspect2d, pos=(0, 0.06 - half_height - 0.05), scale=0.032,
            fg=(1, 1, 1, 1), bg=(0.025, 0.035, 0.055, 0.96),
            wordwrap=48, sort=51,
        )

    def _toggle_venus_radar(self) -> None:
        if self.speed_entry is not None or self._active_body() != "venus":
            return
        source = asset_source("venus", "radar")
        if not self.venus_radar and (source is None or load_asset(source) is None):
            return
        self.venus_radar = not self.venus_radar
        kind = "radar" if self.venus_radar else "map"
        texture, description, offset = surface_texture("venus", kind)
        body = self.bodies["venus"]
        body.setTexture(texture)
        body.setShaderInput("longitude_offset", offset)
        body.setShaderInput("atmosphere", Vec3(0, 0, 0) if self.venus_radar else Vec3(
            *PHYSICAL_BODIES["venus"].atmosphere_color
        ))
        self.surface_sources["venus"] = description

    def focus_on(self, key: str) -> None:
        if self.speed_entry is not None:
            return
        self.galaxy_overview = False
        self._clear_reference()
        if self.flight is not None:
            self.flight.stop()
            self.relative_assist=False
            self.relative_reference=None
            self.contact_notice=""
            self.flight_target = key
            self.stellar_target_index = None
            self.minor_target_index = None
            self.waypoint_offset = None
        else:
            self.view.focus_on(key, PHYSICAL_BODIES[key].radius_m.value)

    def zoom(self, factor: float) -> None:
        if self.speed_entry is not None:
            return
        if getattr(self, "galaxy_overview", False):
            self.galaxy_distance_m = max(8000*LIGHT_YEAR_M, min(500000*LIGHT_YEAR_M,
                                                               self.galaxy_distance_m*factor))
            return
        if self.flight is not None:
            self.flight.change_speed(factor < 1)
        else:
            self.view.zoom(factor, PHYSICAL_BODIES[self.view.focus].radius_m.value)

    def _refresh(self, sample) -> None:
        model = self.solar_system.snapshot(sample.utc)
        self.states = {
            key: model.get_object(solar_id(key)).state for key in PHYSICAL_BODIES
        }
        self.snapshot_epoch = sample.utc
        from astropy.utils import iers

        with iers.conf.set_temp("auto_download", False):
            time = sample.astronomical_time().tdb
        self.snapshot_tdb = (float(time.jd1) - 2451545.0) + float(time.jd2)
        self.last_refresh = sample.session_elapsed_seconds

    def _image_hint(self) -> str:
        body = self._reference_body()
        if asset_source(body, "photo") is not None:
            return "P: historical spacecraft / telescope photograph" + (
                "  |  Shift+V: radar" if body == "venus" else ""
            )
        if asset_source(body) is not None:
            return "P: original image mosaic"
        return "No observational image in catalogue"

    def _project_label(self, label, center: tuple[float, float, float]) -> None:
        projected = Point2()
        point = self.cam.getRelativePoint(self.render, Point3(*center))
        if not getattr(self,"cockpit_hidden",False) and self.view.labels and self.camLens.project(point, projected):
            x = projected.x * self.getAspectRatio() + 0.025
            y = projected.y + 0.018
            box = (x, x + max(0.06, len(label.getText()) * 0.019), y - 0.027, y + 0.027)
            if not any(
                box[0] < other[1] and box[1] > other[0] and
                box[2] < other[3] and box[3] > other[2]
                for other in self.label_regions
            ):
                self.label_regions.append(box)
                label.setPos(x, y)
                label.show()
                return
        label.hide()

    def _marker_center(self, center, camera):
        displacement = subtract(center, camera)
        distance = hypot(*displacement)
        if distance > 8000:
            return add(camera, scale(displacement, 8000 / distance)), 8000.0
        return center, distance

    def _update_waypoint(self, positions, origin, meters_per_unit, camera) -> None:
        self.waypoint_marker.hide()
        self.waypoint_label.hide()

    def _orbit_hud(self, sample) -> None:
        physical = PHYSICAL_BODIES[self.view.focus]
        diameter_km = 2 * physical.radius_m.value / 1000
        altitude_km = max(0.0, self.view.distance_m - physical.radius_m.value) / 1000
        radius_note = "True optical angular sizes"
        mass_note = f"{physical.mass_kg.value:.3e} kg" if physical.mass_kg is not None else "unknown"
        rotation_note = "Illustrative rotation" if self.view.focus in SATELLITES else "Rotation"
        self.info.setText(
            f"{sample.utc.strftime('%Y-%m-%d  %H:%M:%S')} UTC  |  REAL TIME 1:1\n"
            f"ORBIT / OVERVIEW  |  Focus: {self.view.focus.title()}\n"
            f"Last input: {self.last_control}\n"
            f"Diameter: {diameter_km:,.1f} km  |  Mass: {mass_note}\n"
            f"{rotation_note}: {physical.rotation.period_seconds / 3600:,.2f} h"
            f"{' (negative rotation rate)' if physical.rotation.retrograde else ''}\n"
            f"Camera distance: {self.view.distance_m / ASTRONOMICAL_UNIT_M:.6f} AU\n"
            f"Height above mean radius: {altitude_km:,.0f} km\n"
            f"{radius_note}\n"
            f"Surface: {self.surface_sources[self.view.focus]}\n"
            f"{self._image_hint()}\n"
            f"Small bodies: {self._minor_status()}\n"
            f"Stars: {self.star_catalog.hyg_count:,} HYG | {self.star_catalog.gaia_count:,} Gaia | {self.extras.added_host_count:,} hosts | {len(self.galaxy_model):,} model (T)\n"
            f"Exposure: {EXPOSURE_MODES[self.exposure_index][0]} (Z)"

        )
        self.help_text.setText(
            "Targets: Shift+T | F: free flight / orbit | C: cruise | Manual drift: Shift+C\n"
            "Arrows: orbit | Wheel / W,S: zoom | Home: overview\n"
            "M: radar markers  |  L: visible-body labels  |  H: small bodies  |  O: moons  |  P: original image\n"
            "0-9 / F1: direct inspection  |  F2-F6: select region  |  TAB: comets / nebula  |  Esc: exit"
        )

    def _flight_hud(self, sample, positions, moved_m: float) -> None:
        flight = self.flight
        target = self._target_position(positions)
        distance = hypot(*subtract(target, flight.position_m))
        nav_target = self._navigation_target(positions)
        nav_radius = self._navigation_stop_radius()
        nav_distance = hypot(*subtract(nav_target,flight.position_m))
        remaining = 0.0 if flight.arrived else flight.remaining_m(nav_target, nav_radius)
        from_sun = subtract(flight.position_m, positions["sun"])
        sun_distance = hypot(*from_sun)
        ecliptic = equatorial_to_ecliptic(from_sun)
        latitude = degrees(asin(max(-1.0, min(1.0, ecliptic[2] / sun_distance)))) if sun_distance else 0.0
        region = heliocentric_region(sun_distance / ASTRONOMICAL_UNIT_M, latitude)
        if sun_distance > 1.6*LIGHT_YEAR_M:
            center_distance = hypot(*subtract(flight.position_m, self.galaxy_model.waypoint_m(
                "galactic-center", self.galaxy_epoch)))/LIGHT_YEAR_M
            region = f"Galactic center distance: {center_distance:,.2f} ly"
        selected_speed = flight.speed.light_speed_multiple
        actual_m_s = moved_m / sample.elapsed_seconds if sample.elapsed_seconds else 0.0
        actual = actual_m_s / LIGHT_SPEED_M_S
        if remaining == 0 or flight.arrived:
            eta = "arrived"
        elif not flight.autopilot:
            eta = "manual / not estimated"
        elif selected_speed == 0:
            eta = "stationary"
        else:
            try:
                eta = duration_label(approach_duration(nav_distance, nav_radius, flight.speed.meters_per_second)
                                     if flight.autopilot and self._smooth_approach()
                                     else flight.speed.travel_time_seconds(remaining))
            except ValueError:
                eta = "outside numerical range"
        if flight.arrived:
            status = "ARRIVED / TARGET HOLD"
        elif flight.autopilot:
            status = ("AUTOPILOT / APPROACH BRAKING" if self._smooth_approach() and
                      sample.elapsed_seconds > 0 and actual < selected_speed*.995 else "AUTOPILOT")
        elif flight.cruise:
            status = "CRUISE"
        elif flight.inertial:
            status = "MANUAL / INERTIAL DRIFT"
        elif self.relative_assist:
            status = "MANUAL / TARGET RELATIVE"
        elif actual > 0:
            status = "MANUAL FLIGHT"
        else:
            status = "STATIONARY"
        altitude_detail = ""
        if self.flight_target in PHYSICAL_BODIES and distance < 0.01 * ASTRONOMICAL_UNIT_M:
            altitude = max(0.0, distance - PHYSICAL_BODIES[self.flight_target].radius_m.value)
            altitude_detail = f"Target altitude: {altitude / 1000:,.1f} km\n"
        progress = flight.route_progress(nav_target, nav_radius)
        progress_detail = f"Approach progress: {progress*100:.4f} %\n" if progress is not None else ""
        if self.flight_target == "minor-object":
            radius = float(self.minor_population.radius[self.minor_target_index])
            spec = self.minor_population.spec(self.minor_target_index)
            comet = self.minor_population.known.get(self.minor_target_index)
            target_detail = (f"{self.minor_population.orbit_detail(self.minor_target_index, self.galaxy_epoch)} | approximate shape | {self._image_hint()}" if comet else
                             f"{spec.label} | model radius {radius/1000:,.2f} km")
            altitude_detail = f"Target altitude: {max(0.0, distance-radius)/1000:,.1f} km\n"
            if self._inspection_active():
                target_detail += " | sunlit inspection"
        elif self.flight_target=="external-object":
            t=self.extras.targets[self.extra_target_index]
            target_detail=t.detail
            if t.uncertainty_m:
                target_detail+=f" | catalogue distance uncertainty ~{distance_label(t.uncertainty_m)}"
            if t.mode=="cluster":
                count=self.extra_field.cluster_visible_counts.get(self.extra_target_index,0)
                altitude_detail=f"Cluster: {t.count:,} modeled stars | {count:,} light points in sight cone\n"
                nearest=self.extra_field.cluster_nearest.get(self.extra_target_index)
                if nearest is not None:
                    altitude_detail+=f"Nearest modeled cluster member: {distance_label(nearest)}\n"
            if t.mode not in ("waypoint","cluster","disk","remnant"):
                altitude_detail=f"Model radius: {t.radius_m/1000:,.1f} km | clearance: {max(0.,distance-t.radius_m)/1000:,.1f} km\n"
            if self._inspection_active():
                target_detail+=" | sunlit inspection"
            target_detail=fill(target_detail,width=78,break_long_words=False)
        elif self.flight_target == "catalog-star":
            star = self.star_catalog.stars[self.stellar_target_index]
            radius = float(self.star_catalog.radii_m[self.stellar_target_index])
            target_detail = ("Gaia DR3 catalogue" if star.name.startswith("Gaia DR3") else
                             "HYG astrometry (radial speed may be missing)" if star.source == HYG_SOURCE else
                             "Observed astrometry (seed)")
            target_detail += f" | Approx. radius {radius/1000:,.0f} km"
            altitude_detail = f"Target altitude: {max(0., distance-radius)/1000:,.0f} km\n"
        elif self.flight_target == "model-star":
            radius = float(self.galaxy_model.radii_m[self.stellar_target_index])
            target_detail = f"Simulated star | model radius {radius/1000:,.0f} km"
            altitude_detail = f"Target altitude: {max(0., distance-radius)/1000:,.0f} km\n"
        elif self.flight_target in NEBULAE:
            target_detail = "Observed position; illustrative gas/dust volume (not measured 3D density)"
        elif self.flight_target in GALACTIC_TARGETS:
            target_detail = "Approximate galactic navigation waypoint, not a black-hole model"
        elif self.flight_target in REGION_WAYPOINTS:
            target_detail = REGION_WAYPOINTS[self.flight_target].description
        else:
            target_detail = f"Surface: {self.surface_sources[self.flight_target]}"
            if self.flight_target in SATELLITES:
                moon = SATELLITES[self.flight_target]
                target_detail += f" | {moon.parent.title()} moon | approximate orbit"

        self.info.setText(
            f"{sample.utc.strftime('%Y-%m-%d  %H:%M:%S')} UTC  |  REAL TIME 1:1\n"
            f"FLIGHT  |  {status}\n"
            f"Last input: {self.last_control}\n"
            f"Destination: {self._target_name()}\n"
            f"Selected: {drive_speed(selected_speed)}\n"
            f"Moving (model): {drive_speed(hypot(*flight.velocity_m_s)/LIGHT_SPEED_M_S)}\n"
            f"Distance flown: {flight.travelled_m/1000:,.1f} km\n"
            f"Target distance: {distance_label(distance)}\n"
            f"{altitude_detail}"
            f"Remaining: {distance_label(remaining)}  |  ETA approx.: {eta}\n"
            f"{progress_detail}"
            f"Sun distance: {sun_distance / ASTRONOMICAL_UNIT_M:,.5f} AU"
            f"  ({sun_distance / LIGHT_YEAR_M:.5g} ly)\n"
            f"{region}\n"
            f"{target_detail}\n"
            f"External catalogue: {self.extras.n_exoplanets:,} NASA entries | V: all types\n"
            f"Small bodies: {self._minor_status()}\n"
            f"{self._encounter_status()}"
            f"Stars: {self.star_catalog.hyg_count:,} HYG | {self.star_catalog.gaia_count:,} Gaia | {self.extras.added_host_count:,} hosts | {len(self.galaxy_model):,} model (T)\n"
            f"Exposure: {EXPOSURE_MODES[self.exposure_index][0]} (Z) | Sensor: "
            f"{str(self.sensor_count) + ' contacts' if self.sensor_enabled else 'OFF'} (X)"
        )
        self.help_text.setText(
            "Arrows: yaw/pitch | Ins/Del: roll | W/S/A/D/Q/E: translate | Shift+C: drift | Shift+M: relative\n"
            "B: Warp / Impulse / c / km/s / m/s | G: autopilot | Space: stop | R: radar | Shift+R: range\n"
            "F7: Impulse 10%   F8: Impulse 30%   F9: Warp 1   F10: Warp 2   F11: Warp 10   F12: Warp 30\n"
            "Shift+T: targets | Shift+N: contacts | N: nearest | Enter: acquire | Shift+F: fine | Shift+H: window"
        )

    def _minor_status(self) -> str:
        if not self.minor_visible:
            return "hidden (H)"
        status = f"{len(self.minor_field.detailed_indices)} resolved | {np.count_nonzero(self.minor_field.visible_points)} light points (H)"
        if self.minor_field.nearest_index is not None:
            index = self.minor_field.nearest_index
            status += f"\nNearest: {self.minor_population.name(index)} | {distance_label(self.minor_field.nearest_distance_m)} (N)"
        return status

    def update(self, task):
        sample = self.universe_clock.sample()
        wall_delta = 0.0 if self.snapshot_epoch is None else (
            sample.utc - self.snapshot_epoch
        ).total_seconds()
        if (
            self.snapshot_epoch is None
            or sample.session_elapsed_seconds - self.last_refresh >= 1.0
            or wall_delta < 0
            or wall_delta > 2
        ):
            self._refresh(sample)
            wall_delta = 0.0

        positions = {
            key: tuple(p + v * wall_delta for p, v in zip(
                state.position_m, state.velocity_m_s, strict=True
            ))
            for key, state in self.states.items()
        }
        previous_sun = self.positions.get("sun",positions["sun"])
        previous_fields = (self.minor_positions_m,self.star_positions_m,self.galaxy_positions_m)
        self.positions = positions
        orientation_days = self.snapshot_tdb + wall_delta / 86400.0
        self.minor_positions_m = self.minor_population.positions_m(orientation_days)
        self.galaxy_epoch = orientation_days
        self.star_positions_m = self.star_catalog.positions_m(orientation_days)
        self.galaxy_positions_m = self.galaxy_model.positions_m(orientation_days)
        self.extra_positions_m = self.extras.positions_m(orientation_days,self.star_positions_m)
        dt = min(sample.elapsed_seconds, 0.1)
        turn_rate = 3. if self.fine_control else 75.
        yaw = turn_rate * dt * (("arrow_right" in self.held) - ("arrow_left" in self.held))
        pitch = turn_rate * dt * (("arrow_up" in self.held) - ("arrow_down" in self.held))
        moved_m = 0.0
        self._steer(yaw, pitch)
        if self.flight is not None and not self.galaxy_overview:
            roll=turn_rate*dt*(("insert" in self.held)-("delete" in self.held))
            if roll:
                if self.flight.autopilot:
                    self.flight.disengage() if self.flight.inertial else self.flight.stop()
                self.flight.roll(roll)
        if self.flight is None:
            if "w" in self.held:
                self.zoom(0.18 ** dt)
            if "s" in self.held:
                self.zoom(5.5 ** dt)
            origin = positions[self.view.focus]
            meters_per_unit = self.view.meters_per_unit
            camera = self.view.camera_position
            self.camera.setPos(*camera)
            self.camera.lookAt(0, 0, 0)
        else:
            flight = self.flight
            manual = (0.,0.,0.) if self.galaxy_overview else flight.manual_direction(
                ("w" in self.held) - ("s" in self.held),
                ("d" in self.held) - ("a" in self.held),
                ("e" in self.held) - ("q" in self.held),
            )
            if self.galaxy_overview:
                if "w" in self.held:
                    self.zoom(.18 ** dt)
                if "s" in self.held:
                    self.zoom(5.5 ** dt)
            before = flight.position_m
            was_auto = flight.autopilot
            was_ftl = was_auto and flight.speed.light_speed_multiple >= 1.
            moved_m = self._advance_flight(sample.elapsed_seconds, positions, manual)
            clock_velocity = flight.velocity_m_s
            if was_auto and flight.arrived and sample.elapsed_seconds > 0:
                clock_velocity = scale(subtract(flight.position_m,before),1./sample.elapsed_seconds)
            self.sublight_clock.advance(sample.elapsed_seconds,clock_velocity,
                fictional_segment=was_ftl and moved_m>0.)
            origin = flight.position_m
            if moved_m > 0.:
                height = self.win.getYSize() if self.win is not None else 800
                self._record_encounters(before,origin,previous_sun,positions["sun"],previous_fields,
                    pixel_radius_ratio(1.,self.camLens.getFov()[1],height))

            camera = (0.0, 0.0, 0.0)
            nearest_major = min(hypot(*subtract(center, origin)) for center in positions.values())
            minor_offsets = self.minor_positions_m - np.asarray(subtract(origin, positions["sun"]))
            nearest_minor = float(np.sqrt(np.min(np.einsum("ij,ij->i", minor_offsets, minor_offsets))))
            stellar_distances = []
            nearest_stars = []
            for kind,field in (("observed star",self.star_positions_m),("model star",self.galaxy_positions_m)):
                offsets = field-np.asarray(origin)
                distance2 = np.einsum("ij,ij->i",offsets,offsets)
                index = int(np.argmin(distance2))
                distance = float(np.sqrt(distance2[index]))
                stellar_distances.append(distance)
                if kind != "model star" or self.galaxy_visible:
                    nearest_stars.append((distance,kind,index))
            nearest = min(nearest_stars)
            self.nearest_star = (nearest[1],nearest[2],nearest[0])
            external=self.extra_positions_m[self.extras.renderable]-np.asarray(origin)
            nearest_extra=float(np.min(np.linalg.norm(external,axis=1))) if len(external) else float("inf")
            meters_per_unit = max(1., min(nearest_major, nearest_minor, nearest_extra, *stellar_distances)/10.)
            self.camera.setPos(0, 0, 0)
            self.camera.lookAt(Point3(*flight.direction), Vec3(*flight.manual_direction(0, 0, 1)))

        if self.galaxy_overview:
            origin = self.galaxy_model.waypoint_m("galactic-center", self.galaxy_epoch)
            meters_per_unit = self.galaxy_distance_m/10.
            yaw_rad, pitch_rad = self.galaxy_yaw*pi/180, self.galaxy_pitch*pi/180
            galactic_camera = np.array((cos(pitch_rad)*cos(yaw_rad), cos(pitch_rad)*sin(yaw_rad),
                                        sin(pitch_rad)))*10
            camera = tuple(galactic_camera @ ICRS_TO_GALACTIC)
            self.camera.setPos(*camera)
            self.camera.lookAt(Point3(0,0,0), Vec3(*GALACTIC_EAST))
        eye_world = add(origin, scale(camera, meters_per_unit))
        self.info_eye_world = np.asarray(eye_world)
        sun_distance_m = hypot(*subtract(eye_world, positions["sun"]))
        is_interstellar = sun_distance_m >= 1.6*LIGHT_YEAR_M
        self.title_text.setText("UNIVERSE  /  MILKY WAY" if self.galaxy_overview or is_interstellar
                                else "UNIVERSE  /  SOLAR SYSTEM")
        self.scene_meters_per_unit = meters_per_unit
        height = self.win.getYSize() if self.win is not None else 800
        min_ratio = pixel_radius_ratio(1.0, self.camLens.getFov()[1], height)
        magnitude_limit = EXPOSURE_MODES[self.exposure_index][1]
        requested_gain = 1800. if self.exposure_index == 0 else (3000. if self.exposure_index == 1 else 12000.)
        scene_peak = 0.
        forward = tuple(self.camera.getQuat(self.render).getForward())
        half_fov = max(self.camLens.getFov())/2.
        if not self.galaxy_overview:
            solar_offset = np.asarray(positions["sun"]) - np.asarray(eye_world)
            solar_mag = apparent_magnitude(4.83, sun_distance_m)
            glare = field_illuminance(np.array([solar_offset]), np.array([solar_mag]),
                                      forward, max(self.camLens.getFov())/2.)
            stellar_offsets = self.star_positions_m - np.asarray(eye_world)
            stellar_distances = np.linalg.norm(stellar_offsets, axis=1)
            stellar_mag = apparent_magnitude(self.star_catalog.absolute_mag, stellar_distances)
            bright = stellar_mag < -1.
            if np.any(bright):
                glare += field_illuminance(stellar_offsets[bright], stellar_mag[bright],
                                           forward, max(self.camLens.getFov())/2.)
            for key, position in positions.items():
                if key == "sun":
                    continue
                offset = subtract(position, eye_world)
                toward_sun = subtract(positions["sun"], position)
                radius_m = PHYSICAL_BODIES[key].radius_m.value
                scene_peak = max(scene_peak, resolved_surface_peak(
                    offset, radius_m, toward_sun, forward, half_fov))
                mag = reflected_magnitude(radius_m,
                                          MAJOR_ALBEDO.get(key, .12),
                                          subtract(position, positions["sun"]), offset)
                if mag < -1.:
                    glare += field_illuminance(np.array([offset]), np.array([mag]),
                                               forward, max(self.camLens.getFov())/2.)
            eye_limit = self.eye_adaptation.update(glare, sample.elapsed_seconds)
            if self.exposure_index == 0:
                magnitude_limit = eye_limit
                requested_gain = self.eye_adaptation.surface_gain
        self.nebula_field.update(eye_world, camera, meters_per_unit, magnitude_limit, self.galaxy_overview)
        self.minor_field.update(
            self.minor_positions_m, positions["sun"], origin, meters_per_unit, camera,
            orientation_days, self.minor_visible and not is_interstellar and not self.galaxy_overview,
            min_ratio, self.minor_target_index, magnitude_limit,
        )
        if not self.galaxy_overview and not is_interstellar:
            for index in self.minor_field.detailed_indices:
                position = self.minor_positions_m[index]
                offset = position + np.asarray(positions["sun"]) - np.asarray(eye_world)
                scene_peak = max(scene_peak, resolved_surface_peak(
                    offset, float(self.minor_population.radius[index]), -position, forward, half_fov,
                    reflectance=.25))
        external_peak=self.extra_field.update(self.extra_positions_m,self.star_positions_m,eye_world,camera,
            meters_per_unit,forward,half_fov,min_ratio,magnitude_limit,self.galaxy_overview,
            self.extra_target_index if self.flight_target=="external-object" else None)
        scene_peak=max(scene_peak,external_peak)
        self.render.setShaderInput("exposure_gain", metered_surface_gain(requested_gain, scene_peak))
        self.galaxy_field.update(self.star_positions_m, self.galaxy_positions_m,
                                 origin, meters_per_unit, camera, self.galaxy_overview,
                                 self.galaxy_visible, self.flight_target, self.stellar_target_index, min_ratio, magnitude_limit)
        self.label_regions = []
        for label in self.extra_labels:
            label.hide()
        if self.view.labels and not self.galaxy_overview:
            indices=np.flatnonzero(self.extra_field.visible)
            if len(indices):
                distances=np.linalg.norm(self.extra_positions_m[indices]-np.asarray(eye_world),axis=1)
                j=0
                for index in indices[np.argsort(distances)[:80]]:
                    center,_=self._marker_center(relative_units(tuple(self.extra_positions_m[index]),origin,meters_per_unit),camera)
                    label=self.extra_labels[j]
                    label.setText(self.extras.targets[index].name)
                    self._project_label(label,center)
                    if not label.isHidden():
                        j+=1
                        if j==len(self.extra_labels): break
        for index, label in self.comet_labels.items():
            label.hide()
            if (self.view.labels and not is_interstellar and not self.galaxy_overview and
                    (index in self.minor_field.detailed_indices or self.minor_field.visible_points[index])):
                center, _ = self._marker_center(relative_units(
                    add(positions["sun"], tuple(self.minor_positions_m[index])), origin, meters_per_unit), camera)
                self._project_label(label, center)
        for key, marker in self.galaxy_markers.items():
            marker.hide()
            self.galaxy_labels[key].hide()
        for label in self.near_star_labels:
            label.hide()
        if self.galaxy_overview:
            destinations = {"solar": positions["sun"],
                            "center": self.galaxy_model.waypoint_m("galactic-center", self.galaxy_epoch)}
            if self.flight is not None:
                destinations["ship"] = self.flight.position_m
            for key, world in destinations.items():
                center = relative_units(world, origin, meters_per_unit)
                marker = self.galaxy_markers[key]
                marker.setPos(*center)
                marker.setScale(.047)
                marker.show()
                self._project_label(self.galaxy_labels[key], center)
        elif is_interstellar and self.view.labels:
            offsets = self.star_positions_m - np.asarray(eye_world)
            distances = np.linalg.norm(offsets, axis=1)
            candidates = np.flatnonzero((distances < 5000 * LIGHT_YEAR_M) &
                                            self.galaxy_field.visible_catalog)
            if len(candidates) > 48:
                candidates = candidates[np.argpartition(distances[candidates], 47)[:48]]
            label_index = 0
            for i in candidates[np.argsort(distances[candidates])]:
                label = self.near_star_labels[label_index]
                label.setText(f"{self.star_catalog.stars[i].name} ({distances[i]/LIGHT_YEAR_M:,.1f} ly)")
                center, _ = self._marker_center(relative_units(tuple(self.star_positions_m[i]),
                                                                origin, meters_per_unit), camera)
                self._project_label(label, center)
                if not label.isHidden():
                    label_index += 1
                    if label_index == len(self.near_star_labels):
                        break
        light_positions = np.tile(camera, (len(PHYSICAL_BODIES), 1))
        light_colors = np.zeros_like(light_positions, dtype=float)
        self.visible_major = set()
        for index, (key, body) in enumerate(sorted(self.bodies.items(), key=lambda item: item[0] != self._active_body())):
            if self.galaxy_overview or (is_interstellar and key != "sun"):
                body.hide()
                self.markers[key].hide()
                self.labels[key].hide()
                continue
            physical = PHYSICAL_BODIES[key]
            center = relative_units(positions[key], origin, meters_per_unit)
            radius = physical.radius_m.value / meters_per_unit
            camera_distance = hypot(*subtract(center, camera))
            marker = self.markers[key]
            label = self.labels[key]

            marker.hide()
            label.hide()
            projected_center, projected_radius, ratio = projected_sphere(center, camera, radius)
            extent = radius*(140230/58232) if key == "saturn" else radius
            if not disk_resolvable(extent, camera_distance, min_ratio):
                body.hide()
                if key == "sun" and self.galaxy_field.show_unresolved_sun(center, camera,
                                                                        camera_distance*meters_per_unit, magnitude_limit):
                    self.visible_major.add(key)
                    self._project_label(label, projected_center)
                elif key != "sun" and not is_interstellar:
                    magnitude = reflected_magnitude(
                        physical.radius_m.value, MAJOR_ALBEDO.get(key, .12),
                        subtract(positions[key], positions["sun"]), subtract(positions[key], eye_world),
                    )
                    brightness = float(display_brightness(magnitude, magnitude_limit))
                    if brightness > 0.:
                        light_positions[index] = projected_center
                        light_colors[index] = np.asarray(physical.marker_color)*brightness
                        self.visible_major.add(key)
                continue
            self.visible_major.add(key)
            if ratio < .035:
                self._project_label(label, projected_center)
            body.setPos(*projected_center)
            if key == "saturn":
                body.setScale(projected_radius*60268/58232, projected_radius*60268/58232,
                              projected_radius*54364/58232)
            else:
                body.setScale(projected_radius)
            basis = physical.rotation.basis(orientation_days)
            rotation = Quat()
            rotation.setFromMatrix(Mat3(*(value for axis in basis for value in axis)))
            body.setQuat(rotation)
            direction = unit_direction(positions[key], positions["sun"])
            body.setShaderInput("sunlight", Vec3(*local_direction(direction, basis)))
            if key != "sun":
                irradiance = float(solar_irradiance_relative(hypot(*subtract(positions[key], positions["sun"]))))
                body.setShaderInput("illumination", irradiance)
            body.show()

        self.planet_points.fill(light_positions, light_colors)
        self._update_waypoint(positions, origin, meters_per_unit, camera)
        self._update_sensor_overlay(positions)
        self._update_nav_map(sample, positions, moved_m)
        if self.galaxy_overview:
            self.crosshair.hide()
            self.info.setText(
                f"{sample.utc.strftime('%Y-%m-%d  %H:%M:%S')} UTC  |  REAL TIME 1:1\n"
                "MILKY WAY OVERVIEW  |  View only, no teleport\n"
                f"Last input: {self.last_control}\n"
                f"Illustrative diameter: {2*GALAXY_RADIUS_LY:,.0f} ly\n"
                f"Sun to center: {26_000:,.0f} ly (approx.)\n"
                f"{len(self.galaxy_model):,} simulated stellar samples\n"
                f"{len(self.star_catalog):,} observed astrometric sources\n"
                f"Model stars: {'visible' if self.galaxy_visible else 'hidden'} (T)\n"
                + (f"Ship to Sun: {distance_label(hypot(*subtract(self.flight.position_m, positions['sun'])))}\n"
                   f"Destination: {self._target_name()}\n"
                   f"Moving: {velocity_label(moved_m/sample.elapsed_seconds if sample.elapsed_seconds else 0)}"
                   if self.flight is not None else "Ship remains in solar system view")
            )
            self.help_text.setText(
                "Y: return to ship/solar view | Arrows: rotate galaxy | Wheel / W,S: zoom\n"
                "J: catalogue stars and destinations | U: galactic center | T: simulated stars\n"
                "The star cloud is an illustrative galaxy model, not an observed map."
            )
        elif self.flight is None:
            self._orbit_hud(sample)
        else:
            self._flight_hud(sample, positions, moved_m)
        self.cockpit.update(sample,positions)
        self._update_object_info()
        self.details_panel.setScale(min(1.,self.getAspectRatio()/1.42))
        if self.details_open and self.flight is not None:
            xyz=self.flight.position_m
            precision=max(abs(float(np.spacing(value))) for value in xyz)
            self.info.setText(self.info.getText()+f"\nModel ICRS/SSB X/Y/Z [m]: {xyz[0]:.10e} / {xyz[1]:.10e} / {xyz[2]:.10e}"
                +f"\nCoordinate spacing: {precision:.3g} m (numeric resolution, not astrometric accuracy)"
                +f"\nSR clock: {self.sublight_clock.proper_seconds:.2f} s sublight only; excluded: {self.sublight_clock.excluded_seconds:.2f} s")
        return task.cont


    def destroy(self):
        contrast = getattr(self, "cockpit_contrast", None)
        if contrast is not None:
            contrast.close()
        super().destroy()


def run_viewer() -> None:
    app = SolarSystemViewer()
    try:
        app.run()
    finally:
        app.destroy()

