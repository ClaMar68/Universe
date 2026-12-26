from math import sin, cos

import numpy as np
from panda3d.core import (
    Geom, GeomNode, GeomPoints, GeomVertexData, GeomVertexFormat,
    GeomVertexRewriter, GeomVertexWriter, GeomTriangles, NodePath, Point3, TransparencyAttrib, Vec3,
)

from universe.astronomy.minor_population import POPULATIONS
from universe.navigation.travel import ASTRONOMICAL_UNIT_M
from universe.rendering.geometry import sphere_node
from universe.rendering.scene_math import projected_sphere


def irregular_node(name: str, variant: int) -> GeomNode:
    node = sphere_node(name, 32, 16)
    geom = node.modifyGeom(0)
    data = geom.modifyVertexData()
    vertices = GeomVertexRewriter(data, "vertex")
    normals = GeomVertexRewriter(data, "normal")
    while not vertices.isAtEnd():
        point = vertices.getData3f()
        x, y, z = point
        phase = variant * 1.51
        radial = (0.92 + 0.15*sin(3*x + 4*y + phase)*cos(3*z - phase)
                  + 0.09*sin(8*x - 5*y + 4*z + phase) + 0.04*cos(12*y + 9*z))
        axes = (1.0, 0.78 + 0.07*(variant % 3), 0.63 + 0.08*(variant % 4))
        shaped = Vec3(x*radial*axes[0], y*radial*axes[1], z*radial*axes[2])
        vertices.setData3f(shaped)
        normal = Vec3(x/axes[0], y/axes[1], z/axes[2])
        normal.normalize()
        normals.setData3f(normal)
    return node


DETAIL_POOL_SIZE = 32


def local_detail_floors(population, offsets, distances, camera_radius_au, direction):
    limits_au = {
        "asteroid-belt": .55,
        "kuiper-belt": 5.0,
        "scattered-disk": max(5.0, min(70.0, camera_radius_au*.06)),
        "oort-cloud": max(150.0, min(8000.0, camera_radius_au*.10)),
        "comets": max(.20, min(3.0, camera_radius_au*.08)),
    }
    floors = np.zeros(len(distances))
    if direction is None:
        return floors
    direction = np.asarray(direction, dtype=np.float64)
    forward_cos = (offsets @ direction)/np.maximum(distances, 1.)
    for spec in POPULATIONS:
        bounds = population.groups[spec.key]
        limit = limits_au[spec.key]*ASTRONOMICAL_UNIT_M
        t = np.clip(1.-distances[bounds]/limit, 0., 1.)
        fade = t*t*(3.-2.*t)
        floors[bounds] = .018*fade*np.clip((forward_cos[bounds]-.25)/.35, 0., 1.)
    return floors


def comet_activity(distance_au):
    return max(0.0, min(1.0, (4.0-distance_au)/3.3))


def dust_tail_node(name):
    data = GeomVertexData(name, GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vertex = GeomVertexWriter(data, "vertex")
    color = GeomVertexWriter(data, "color")
    triangles = GeomTriangles(Geom.UHStatic)
    fractions = ((0., .003, .42), (.055, .018, .27), (.24, .038, .17),
                 (.58, .048, .07), (1., .025, 0.))
    for plane in range(3):
        angle = plane*np.pi/3
        for position, width, opacity in fractions:
            for side in (-1, 0, 1):
                vertex.addData3f(side*width*cos(angle), position, side*width*sin(angle))
                color.addData4f(.74, .83, .91, opacity if side == 0 else 0.)
        base = plane*len(fractions)*3
        for row in range(len(fractions)-1):
            for col in range(2):
                k = base+row*3+col
                triangles.addVertices(k,k+1,k+3)
                triangles.addVertices(k+1,k+4,k+3)
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


class MinorField:
    def __init__(self, root, population, shader, rock_texture, ice_texture):
        self.population = population
        self.points = {}
        self.meshes = []
        self.tails = []
        self.detailed_indices = set()
        self.root = root.attachNewNode("generated-minor-bodies")
        for spec in POPULATIONS:
            bounds = population.groups[spec.key]
            count = bounds.stop - bounds.start
            data = GeomVertexData(spec.key, GeomVertexFormat.getV3(), Geom.UHDynamic)
            data.setNumRows(count)
            primitive = GeomPoints(Geom.UHStatic)
            primitive.addConsecutiveVertices(0, count)
            primitive.closePrimitive()
            geom = Geom(data)
            geom.addPrimitive(primitive)
            node = GeomNode(spec.key)
            node.addGeom(geom)
            path = self.root.attachNewNode(node)
            path.setColor(*spec.color)
            path.setRenderModeThickness(spec.point_size)
            path.setLightOff()
            path.setShaderOff()
            path.setTextureOff()
            path.setDepthWrite(False)
            self.points[spec.key] = path
        for i in range(DETAIL_POOL_SIZE):
            mesh = self.root.attachNewNode(irregular_node(f"small-body-{i}", i))
            mesh.setShader(shader)
            mesh.setShaderInput("atmosphere", Vec3(0, 0, 0))
            mesh.setShaderInput("emissive", 0.0)
            mesh.setShaderInput("longitude_offset", 0.0)
            mesh.hide()
            self.meshes.append(mesh)
            tail = self.root.attachNewNode(dust_tail_node(f"comet-tail-{i}"))
            tail.setTransparency(TransparencyAttrib.MAlpha)
            tail.setTwoSided(True)
            tail.setLightOff()
            tail.setShaderOff()
            tail.setTextureOff()
            tail.setDepthWrite(False)
            tail.hide()
            self.tails.append(tail)
        self.rock_texture = rock_texture
        self.ice_texture = ice_texture

    def update(self, heliocentric, sun_m, origin, meters_per_unit, camera, tdb_days,
               visible: bool, markers: bool, selected_index=None, flight_direction=None):
        self.detailed_indices = set()
        for mesh, tail in zip(self.meshes, self.tails):
            mesh.hide()
            tail.hide()
        if not visible:
            self.root.hide()
            return
        self.root.show()
        camera = np.asarray(camera, dtype=np.float64)
        camera_helio = np.asarray(origin) - np.asarray(sun_m) + camera*meters_per_unit
        offsets = heliocentric - camera_helio
        distances = np.linalg.norm(offsets, axis=1)
        angles = self.population.radius / np.maximum(distances, 1.0)
        camera_radius_au = np.linalg.norm(camera_helio)/ASTRONOMICAL_UNIT_M
        floors = local_detail_floors(self.population, offsets, distances, camera_radius_au,
                                     flight_direction if markers else None)
        apparent = np.hypot(angles, floors)
        tail_angles = np.zeros(len(distances))
        comets = self.population.groups["comets"]
        activity = np.clip((4.-np.linalg.norm(heliocentric[comets], axis=1)/ASTRONOMICAL_UNIT_M)/3.3, 0., 1.)
        tail_angles[comets] = 1.2e9*activity/np.maximum(distances[comets], 1.)
        close = np.flatnonzero((angles >= .0009) | (floors >= .00055) | (tail_angles >= .0015))
        if selected_index is not None and (angles[selected_index] >= .0009 or floors[selected_index] >= .00055):
            close = np.unique(np.append(close, selected_index))
        if len(close):
            priority = np.where(angles[close] >= .0009, 1., 0.) + np.maximum(apparent[close], tail_angles[close]*.1)
            if selected_index is not None:
                priority += (close == selected_index)*2.
            close = close[np.argsort(priority)[-len(self.meshes):]]
        nearby = set(map(int, close))
        self.detailed_indices = nearby
        for mesh, tail, index in zip(self.meshes, self.tails, close):
            center, radius, _ = projected_sphere(
                offsets[index]/meters_per_unit+camera, camera,
                float(self.population.radius[index]/meters_per_unit), float(floors[index]),
            )
            mesh.setPos(*map(float, center))
            mesh.setScale(float(radius))
            heading = (tdb_days*24 / self.population.spin[index] * 360) % 360
            mesh.setHpr(float(heading), float(index % 180), float(index % 90))
            rotation = mesh.getQuat(self.root)
            toward_sun = -heliocentric[index] / max(1.0, np.linalg.norm(heliocentric[index]))
            local_sun = rotation.conjugate().xform(Vec3(*map(float, toward_sun)))
            mesh.setShaderInput("sunlight", local_sun)
            mesh.setShaderInput("emissive", float(.18 if floors[index] > 0 else 0.))
            mesh.setTexture(self.rock_texture if self.population.group[index] == 0 else self.ice_texture)
            mesh.show()
            if self.population.spec(int(index)).key == "comets":
                activity = comet_activity(np.linalg.norm(heliocentric[index])/ASTRONOMICAL_UNIT_M)
                if activity > 0:
                    render_distance = np.linalg.norm(np.asarray(center)-camera)
                    factor = render_distance / max(1e-12, distances[index]/meters_per_unit)
                    length = max(0.0, 1.2e9*activity/meters_per_unit*factor)
                    if markers:
                        length = max(length, radius*10*activity)
                    tail.setPos(*map(float, center))
                    tail.lookAt(Point3(*(np.asarray(center)-toward_sun)))
                    tail.setScale(float(length))
                    tail.show()

        for spec in POPULATIONS:
            path = self.points[spec.key]
            geom = path.node().modifyGeom(0)
            if not markers or (spec.key == "oort-cloud" and camera_radius_au < 2500):
                path.hide()
                continue
            bounds = self.population.groups[spec.key]
            delta = offsets[bounds] / meters_per_unit
            norms = np.linalg.norm(delta, axis=1)
            factor = np.minimum(1.0, 8000/np.maximum(norms, 1e-12))
            coords = delta*factor[:, None] + camera
            ratio = spec.radial_au[1] / max(camera_radius_au, spec.radial_au[1])
            fraction = min(1.0, max(.035, 12*ratio*ratio))
            stride = max(1, round(1/fraction))
            if stride > 1:
                coords[np.arange(len(coords)) % stride != 0] = camera
            for index in nearby:
                if bounds.start <= index < bounds.stop:
                    coords[index-bounds.start] = camera
            geom.modifyVertexData().modifyArray(0).modifyHandle().setData(
                np.ascontiguousarray(coords, dtype=np.float32).tobytes()
            )
            geom.markBoundsStale()
            path.node().markBoundsStale()
            path.show()
