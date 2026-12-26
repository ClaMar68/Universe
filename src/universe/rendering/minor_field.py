from math import sin, cos

import numpy as np
from panda3d.core import (
    Geom, GeomNode, GeomPoints, GeomVertexData, GeomVertexFormat,
    GeomVertexRewriter, NodePath, Vec3,
)

from universe.astronomy.minor_population import POPULATIONS
from universe.navigation.travel import ASTRONOMICAL_UNIT_M
from universe.rendering.geometry import sphere_node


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


class MinorField:
    def __init__(self, root, population, shader, rock_texture, ice_texture):
        self.population = population
        self.points = {}
        self.meshes = []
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
        for i in range(8):
            mesh = self.root.attachNewNode(irregular_node(f"small-body-{i}", i))
            mesh.setShader(shader)
            mesh.setShaderInput("atmosphere", Vec3(0, 0, 0))
            mesh.setShaderInput("emissive", 0.0)
            mesh.setShaderInput("longitude_offset", 0.0)
            self.meshes.append(mesh)
        self.rock_texture = rock_texture
        self.ice_texture = ice_texture

    def update(self, heliocentric, sun_m, origin, meters_per_unit, camera, tdb_days,
               visible: bool, markers: bool, selected_index=None):
        for mesh in self.meshes:
            mesh.hide()
        if not visible:
            self.root.hide()
            return
        self.root.show()
        camera = np.asarray(camera, dtype=np.float64)
        camera_helio = np.asarray(origin) - np.asarray(sun_m) + camera*meters_per_unit
        offsets = heliocentric - camera_helio
        distances = np.linalg.norm(offsets, axis=1)
        angles = self.population.radius / np.maximum(distances, 1.0)
        close = np.flatnonzero(angles >= .0009)
        if len(close):
            close = close[np.argsort(angles[close])[-len(self.meshes):]]
            if selected_index is not None and angles[selected_index] >= .0009 and selected_index not in close:
                close[0] = selected_index
        nearby = set(map(int, close))
        for mesh, index in zip(self.meshes, close):
            center = offsets[index] / meters_per_unit + camera
            mesh.setPos(*map(float, center))
            mesh.setScale(float(self.population.radius[index] / meters_per_unit))
            heading = (tdb_days*24 / self.population.spin[index] * 360) % 360
            mesh.setHpr(float(heading), float(index % 180), float(index % 90))
            rotation = mesh.getQuat(self.root)
            toward_sun = -heliocentric[index] / max(1.0, np.linalg.norm(heliocentric[index]))
            local_sun = rotation.conjugate().xform(Vec3(*map(float, toward_sun)))
            mesh.setShaderInput("sunlight", local_sun)
            mesh.setTexture(self.rock_texture if self.population.group[index] == 0 else self.ice_texture)
            mesh.show()

        camera_radius_au = np.linalg.norm(camera_helio)/ASTRONOMICAL_UNIT_M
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
