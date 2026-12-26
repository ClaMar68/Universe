from math import sin, cos

import numpy as np
from panda3d.core import (
    Geom, GeomNode, GeomVertexData, GeomVertexFormat,
    GeomVertexRewriter, GeomVertexWriter, GeomTriangles, Point3, TransparencyAttrib, Vec3,
)

from universe.navigation.travel import ASTRONOMICAL_UNIT_M
from universe.rendering.geometry import sphere_node
from universe.rendering.galaxy_field import StarPoints
from universe.rendering.optics import EYE_MAGNITUDE, display_brightness, reflected_magnitude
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


def resolved_minor_indices(radii, distances, threshold):
    return np.flatnonzero(radii/np.maximum(distances, 1.) >= threshold)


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
        self.meshes = []
        self.tails = []
        self.detailed_indices = set()
        self.root = root.attachNewNode("generated-minor-bodies")
        self.points = StarPoints(self.root, "unresolved-minor-light", len(population), 1.)
        self.visible_points = np.zeros(len(population), dtype=bool)
        self.albedos = np.array([.12, .09, .07, .04, .04])[population.group]
        self.point_colors = np.array([(.9,.83,.73),(.77,.85,.96),(.77,.85,.96),(.76,.83,.94),(.8,.88,1.)])[population.group]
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
               visible: bool, min_ratio: float, selected_index=None, magnitude_limit=EYE_MAGNITUDE):
        self.detailed_indices = set()
        self.visible_points[:] = False
        self.points.node.hide()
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
        tail_angles = np.zeros(len(distances))
        comets = self.population.groups["comets"]
        activity = np.clip((4.-np.linalg.norm(heliocentric[comets], axis=1)/ASTRONOMICAL_UNIT_M)/3.3, 0., 1.)
        tail_angles[comets] = 1.2e9*activity/np.maximum(distances[comets], 1.)
        close = np.union1d(resolved_minor_indices(self.population.radius, distances, min_ratio),
                           np.flatnonzero(tail_angles >= min_ratio*12))
        if len(close):
            priority = np.where(angles[close] >= min_ratio, 1., 0.) + np.maximum(angles[close], tail_angles[close]*.1)
            if selected_index is not None:
                priority += (close == selected_index)*2.
            close = close[np.argsort(priority)[-len(self.meshes):]]
        nearby = set(map(int, close))
        self.detailed_indices = {index for index in nearby if angles[index] >= min_ratio}
        magnitude = reflected_magnitude(self.population.radius, self.albedos, heliocentric, offsets)
        brightness = display_brightness(magnitude, magnitude_limit)
        if self.detailed_indices:
            brightness[list(self.detailed_indices)] = 0.
        self.visible_points[:] = brightness > 0
        coordinates = offsets/meters_per_unit
        coordinates *= np.minimum(1., 6000./np.maximum(distances/meters_per_unit, 1e-12))[:, None]
        coordinates += camera
        coordinates[~self.visible_points] = camera
        self.points.fill(coordinates, self.point_colors*brightness[:, None])
        for mesh, tail, index in zip(self.meshes, self.tails, close):
            center, radius, _ = projected_sphere(
                offsets[index]/meters_per_unit+camera, camera,
                float(self.population.radius[index]/meters_per_unit),
            )
            mesh.setPos(*map(float, center))
            mesh.setScale(float(radius))
            heading = (tdb_days*24 / self.population.spin[index] * 360) % 360
            mesh.setHpr(float(heading), float(index % 180), float(index % 90))
            rotation = mesh.getQuat(self.root)
            toward_sun = -heliocentric[index] / max(1.0, np.linalg.norm(heliocentric[index]))
            local_sun = rotation.conjugate().xform(Vec3(*map(float, toward_sun)))
            mesh.setShaderInput("sunlight", local_sun)
            mesh.setTexture(self.rock_texture if self.population.group[index] == 0 else self.ice_texture)
            if angles[index] >= min_ratio:
                mesh.show()
            if self.population.spec(int(index)).key == "comets":
                activity = comet_activity(np.linalg.norm(heliocentric[index])/ASTRONOMICAL_UNIT_M)
                if activity > 0 and tail_angles[index] >= min_ratio*12:
                    render_distance = np.linalg.norm(np.asarray(center)-camera)
                    factor = render_distance / max(1e-12, distances[index]/meters_per_unit)
                    length = max(0.0, 1.2e9*activity/meters_per_unit*factor)
                    tail.setPos(*map(float, center))
                    tail.lookAt(Point3(*(np.asarray(center)-toward_sun)))
                    tail.setScale(float(length))
                    tail.show()

