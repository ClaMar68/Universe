from math import hypot

from direct.gui.OnscreenImage import OnscreenImage
from direct.gui.OnscreenText import OnscreenText
from direct.showbase.ShowBase import ShowBase
from direct.task import Task
from panda3d.core import (
    ClockObject, Filename, Mat3, NodePath, Point2, Point3, Quat, Shader,
    TextNode, Texture, TexturePool, Vec3, loadPrcFileData,
)

from universe.astronomy.physical import PHYSICAL_BODIES
from universe.astronomy.solar_system import SolarSystem, solar_id
from universe.core.universe_clock import UniverseClock
from universe.navigation.travel import ASTRONOMICAL_UNIT_M
from universe.rendering.geometry import ring_node, sphere_node
from universe.rendering.procedural import procedural_surface
from universe.rendering.scene_math import ViewState, local_direction, marker_radius, relative_units, unit_direction
from universe.rendering.texture_catalog import (
    TextureSource, asset_source, recorded_source, texture_directory, valid_texture,
)

KEY_TARGETS = {
    "0": "sun", "1": "mercury", "2": "venus", "3": "earth", "4": "mars",
    "5": "jupiter", "6": "saturn", "7": "uranus", "8": "neptune", "9": "moon",
}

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

FRAGMENT_SHADER = """
#version 130
uniform sampler2D p3d_Texture0;
uniform vec3 sunlight;
uniform vec3 atmosphere;
uniform float emissive;
uniform float longitude_offset;
in vec3 local_normal;
in vec3 view_normal;
in vec3 view_position;
in vec2 uv;
out vec4 fragColor;
void main() {
    float daylight = max(dot(normalize(local_normal), normalize(sunlight)), 0.0);
    float lighting = mix(0.13 + 0.87 * daylight, 1.0, emissive);
    float rim = pow(1.0 - max(dot(normalize(view_normal), normalize(-view_position)), 0.0), 3.0);
    vec3 surface = texture(p3d_Texture0, uv + vec2(longitude_offset, 0.0)).rgb * lighting;
    surface += atmosphere * rim * (0.25 + 0.75 * daylight);
    fragColor = vec4(clamp(surface, 0.0, 1.0), 1.0);
}
"""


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
    path = texture_directory() / source.filename
    if valid_texture(path, photo=source.kind == "photo"):
        return TexturePool.loadTexture(Filename.fromOsSpecific(str(path)))
    return None


def source_description(source: TextureSource) -> str:
    if recorded_source(source, texture_directory() / source.filename):
        return source.provenance.source
    return "Local image / source unverified"


def surface_texture(body: str, kind: str = "map") -> tuple[Texture, str, float]:
    source = asset_source(body, kind)
    if source is not None:
        texture = load_asset(source)
        if texture is not None:
            offset = source.longitude_offset if recorded_source(
                source, texture_directory() / source.filename
            ) else 0.0
            return configure_texture(texture), source_description(source), offset
    return procedural_texture(body), "Procedural / illustrative", 0.0


class SolarSystemViewer(ShowBase):
    def __init__(self) -> None:
        loadPrcFileData("", "window-title Universe Simulator\nwin-size 1280 800\nshow-frame-rate-meter false")
        super().__init__()
        self.disableMouse()
        self.setBackgroundColor(0.009, 0.014, 0.025, 1)
        self.camLens.setFov(55)
        self.camLens.setNearFar(0.025, 100000)
        self.view = ViewState()
        self.universe_clock = UniverseClock()
        self.solar_system = SolarSystem()
        self.frame_clock = ClockObject.getGlobalClock()
        self.states = {}
        self.snapshot_epoch = None
        self.snapshot_tdb = 0.0
        self.last_refresh = -100.0
        self.held = set()
        self.bodies = {}
        self.markers = {}
        self.labels = {}
        self.surface_sources = {}
        self.venus_radar = False
        self.reference_image = None
        self.reference_caption = None
        self._create_scene()
        self._create_hud()
        self._bind_controls()
        self.taskMgr.add(self.update, "universe-realtime")
        self.update(Task)

    def _create_scene(self) -> None:
        shader = body_shader()
        mesh = NodePath(sphere_node("unit-sphere"))
        marker_mesh = NodePath(sphere_node("marker-sphere", 16, 8))
        for key, physical in PHYSICAL_BODIES.items():
            body = mesh.copyTo(self.render)
            body.setName(key)
            body.setShader(shader)
            texture, description, offset = surface_texture(key)
            body.setTexture(texture)
            body.setShaderInput("sunlight", Vec3(0, 0, 1))
            body.setShaderInput("atmosphere", Vec3(*physical.atmosphere_color))
            body.setShaderInput("emissive", float(key == "sun"))
            body.setShaderInput("longitude_offset", offset)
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
        self.rings.setShaderOff()
        self.rings.setLightOff()
        self.rings.setTextureOff()
        self.rings.setTwoSided(True)

    def _create_hud(self) -> None:
        self.title_text = OnscreenText(
            text="UNIVERSE  /  SOLAR SYSTEM", parent=self.a2dTopLeft,
            pos=(0.055, -0.07), align=TextNode.ALeft, scale=0.055,
            fg=(0.77, 0.87, 1, 1),
        )
        self.info = OnscreenText(
            text="", parent=self.a2dTopLeft, pos=(0.055, -0.155),
            align=TextNode.ALeft, scale=0.043, fg=(0.85, 0.91, 0.98, 1),
            mayChange=True,
        )
        self.keys_text = OnscreenText(
            text="TARGET\n 0   Sun\n 1   Mercury\n 2   Venus\n 3   Earth\n 4   Mars\n 5   Jupiter\n"
                 " 6   Saturn\n 7   Uranus\n 8   Neptune\n 9   Moon",
            parent=self.a2dTopRight, pos=(-0.055, -0.09), scale=0.042,
            align=TextNode.ARight, fg=(0.76, 0.86, 0.99, 1),
        )
        self.help_text = OnscreenText(
            text="Arrows: orbit  |  Wheel / W,S: zoom  |  Home: overview  |  M: markers  |  L: labels\n"
                 "P: original image  |  V: Venus cloud / radar  |  Esc: exit",
            parent=self.a2dBottomLeft, pos=(0.055, 0.10), scale=0.034,
            align=TextNode.ALeft, fg=(0.72, 0.83, 0.97, 1),
        )

    def _bind_controls(self) -> None:
        for key, target in KEY_TARGETS.items():
            self.accept(key, self.focus_on, [target])
        for key in ("arrow_left", "arrow_right", "arrow_up", "arrow_down", "w", "s"):
            self.accept(key, self._press, [key])
            self.accept(f"{key}-up", self._release, [key])
        self.accept("wheel_up", self.zoom, [0.78])
        self.accept("wheel_down", self.zoom, [1.28])
        self.accept("home", self._overview)
        self.accept("m", self._toggle_markers)
        self.accept("l", self._toggle_labels)
        self.accept("p", self._toggle_reference)
        self.accept("v", self._toggle_venus_radar)
        self.accept("escape", self.userExit)

    def _press(self, key: str) -> None:
        self.held.add(key)

    def _release(self, key: str) -> None:
        self.held.discard(key)

    def _toggle_markers(self) -> None:
        self.view.markers = not self.view.markers

    def _toggle_labels(self) -> None:
        self.view.labels = not self.view.labels

    def _overview(self) -> None:
        self._clear_reference()
        self.view.overview()

    def _clear_reference(self) -> None:
        if self.reference_image is not None:
            self.reference_image.destroy()
            self.reference_image = None
        if self.reference_caption is not None:
            self.reference_caption.destroy()
            self.reference_caption = None

    def _toggle_reference(self) -> None:
        if self.reference_image is not None or self.reference_caption is not None:
            self._clear_reference()
            return

        body = self.view.focus
        source = asset_source(body, "photo") or asset_source(body)
        texture = load_asset(source) if source is not None else None
        if texture is None:
            self.reference_caption = OnscreenText(
                text="No source image cached for this body.\nRun --download-textures first.  P: close",
                parent=self.aspect2d, pos=(0, -0.5), scale=0.043,
                fg=(1, 1, 1, 1), bg=(0.025, 0.035, 0.055, 0.96), sort=51,
            )
            return

        path = texture_directory() / source.filename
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
        if self.view.focus != "venus":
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
        self._clear_reference()
        self.view.focus_on(key, PHYSICAL_BODIES[key].radius_m.value)

    def zoom(self, factor: float) -> None:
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
        body = self.view.focus
        if asset_source(body, "photo") is not None:
            return "P: historical spacecraft / telescope photograph" + (
                "  |  V: radar" if body == "venus" else ""
            )
        if asset_source(body) is not None:
            return "P: original image mosaic"
        return "No observational image in catalogue"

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
        orientation_days = self.snapshot_tdb + wall_delta / 86400.0
        dt = min(self.frame_clock.getDt(), 0.1)
        yaw = 75 * dt * (("arrow_right" in self.held) - ("arrow_left" in self.held))
        pitch = 75 * dt * (("arrow_up" in self.held) - ("arrow_down" in self.held))
        self.view.orbit(yaw, pitch)
        if "w" in self.held:
            self.zoom(0.18 ** dt)
        if "s" in self.held:
            self.zoom(5.5 ** dt)

        self.camera.setPos(*self.view.camera_position)
        self.camera.lookAt(0, 0, 0)
        origin = positions[self.view.focus]
        meters_per_unit = self.view.meters_per_unit
        for key, body in self.bodies.items():
            physical = PHYSICAL_BODIES[key]
            center = relative_units(positions[key], origin, meters_per_unit)
            radius = physical.radius_m.value / meters_per_unit
            camera_distance = hypot(*(a - b for a, b in zip(center, self.view.camera_position, strict=True)))
            marker = self.markers[key]
            label = self.labels[key]

            if camera_distance - radius > 95000:
                body.hide()
                marker.hide()
                label.hide()
                continue

            visible_marker = self.view.markers and radius < marker_radius(camera_distance)
            if visible_marker:
                body.hide()
                marker.setPos(*center)
                marker.setScale(marker_radius(camera_distance))
                marker.show()
            else:
                marker.hide()
                body.setPos(*center)
                body.setScale(radius)
                basis = physical.rotation.basis(orientation_days)
                rotation = Quat()
                rotation.setFromMatrix(Mat3(*(value for axis in basis for value in axis)))
                body.setQuat(rotation)
                direction = unit_direction(positions[key], positions["sun"])
                body.setShaderInput("sunlight", Vec3(*local_direction(direction, basis)))
                body.show()

            projected = Point2()
            point = self.cam.getRelativePoint(self.render, Point3(*center))
            if self.view.labels and visible_marker and self.camLens.project(point, projected):
                label.setPos(
                    projected.x * self.getAspectRatio() + 0.025,
                    projected.y + 0.018,
                )
                label.show()
            else:
                label.hide()

        physical = PHYSICAL_BODIES[self.view.focus]
        diameter_km = 2 * physical.radius_m.value / 1000
        altitude_km = max(0.0, self.view.distance_m - physical.radius_m.value) / 1000
        radius_note = "Markers ON (small bodies enlarged)" if self.view.markers else "True spherical radii"
        self.info.setText(
            f"{sample.utc.strftime('%Y-%m-%d  %H:%M:%S')} UTC  |  REAL TIME 1:1\n"
            f"Focus: {self.view.focus.title()}\n"
            f"Diameter: {diameter_km:,.0f} km  |  Mass: {physical.mass_kg.value:.3e} kg\n"
            f"Rotation: {physical.rotation.period_seconds / 3600:,.2f} h"
            f"{' (retrograde)' if physical.rotation.retrograde else ''}\n"
            f"Camera distance: {self.view.distance_m / ASTRONOMICAL_UNIT_M:.6f} AU\n"
            f"Height above mean radius: {altitude_km:,.0f} km\n"
            f"{radius_note}\n"
            f"Surface: {self.surface_sources[self.view.focus]}\n"
            f"{self._image_hint()}\n"
            "Approximate ephemeris / mean orientation"
        )
        return task.cont


def run_viewer() -> None:
    app = SolarSystemViewer()
    try:
        app.run()
    finally:
        app.destroy()
