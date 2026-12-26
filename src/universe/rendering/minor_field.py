from math import sin, cos, exp

import numpy as np
from panda3d.core import (
    Geom, GeomNode, GeomVertexData, GeomVertexFormat,
    GeomVertexRewriter, GeomVertexWriter, GeomTriangles, Point3, TransparencyAttrib, Vec3,
)

from universe.navigation.travel import ASTRONOMICAL_UNIT_M
from universe.rendering.geometry import sphere_node
from universe.rendering.galaxy_field import StarPoints
from universe.rendering.optics import EYE_MAGNITUDE, display_brightness, reflected_magnitude, solar_irradiance_relative
from universe.rendering.scene_math import projected_sphere


def irregular_node(name: str, variant: int, shape=None) -> GeomNode:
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
        neck = 1.0
        if shape is not None:
            axes = shape.axes
            neck = 1.0 - shape.neck * exp(-((x+.10)/.30)**2)
        shaped = Vec3(x*radial*axes[0], y*radial*axes[1]*neck, z*radial*axes[2]*neck)
        vertices.setData3f(shaped)
        normal = Vec3(x/axes[0], y/(axes[1]*neck), z/(axes[2]*neck))
        normal.normalize()
        normals.setData3f(normal)
    return node


DETAIL_POOL_SIZE = 32


def resolved_minor_indices(radii, distances, threshold):
    return np.flatnonzero(radii/np.maximum(distances, 1.) >= threshold)


def comet_activity(distance_au):
    return max(0.0, min(1.0, (4.0-distance_au)/3.3))


def dust_tail_node(name, ion=False):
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
                spread = width * (.27 if ion else 1.)
                bend = 0. if ion else position*position*.055
                vertex.addData3f(side*spread*cos(angle)+bend, position, side*spread*sin(angle))
                tint = (.68,.73,.77) if ion else (.79,.77,.71)
                color.addData4f(*tint, opacity if side == 0 else 0.)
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


def coma_node(name):
    data = GeomVertexData(name, GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vertex = GeomVertexWriter(data, "vertex")
    color = GeomVertexWriter(data, "color")
    triangles = GeomTriangles(Geom.UHStatic)
    segments = 32
    rings = ((0., .45), (.12, .25), (.38, .10), (.72, .025), (1., 0.))
    for plane in range(3):
        angle = plane*np.pi/3
        base = plane*len(rings)*(segments+1)
        for radius, opacity in rings:
            for segment in range(segments+1):
                theta = 2*np.pi*segment/segments
                x, y = radius*cos(theta), radius*sin(theta)
                vertex.addData3f(x*cos(angle), y, x*sin(angle))
                color.addData4f(.78,.78,.76,opacity)
        for ring in range(len(rings)-1):
            for segment in range(segments):
                k = base+ring*(segments+1)+segment
                triangles.addVertices(k,k+1,k+segments+1)
                triangles.addVertices(k+1,k+segments+2,k+segments+1)
    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


class MinorField:
    def __init__(self, root, population, shader, rock_texture, ice_texture, named_textures=None):
        self.population = population
        self.meshes = []
        self.tails = []
        self.ion_tails = []
        self.comae = []
        self.named_meshes = {}
        self.named_textures = named_textures or {}
        self.variants = [irregular_node(f"shape-{i}", i).getGeom(0).makeCopy() for i in range(DETAIL_POOL_SIZE)]
        self.detailed_indices = set()
        self.root = root.attachNewNode("generated-minor-bodies")
        self.points = StarPoints(self.root, "unresolved-minor-light", len(population), 1.)
        self.visible_points = np.zeros(len(population), dtype=bool)
        self.nearest_index = None
        self.nearest_distance_m = None
        self.albedos = np.array([.12, .09, .07, .04, .04])[population.group]
        self.point_colors = np.array([(.9,.83,.73),(.77,.85,.96),(.77,.85,.96),(.76,.83,.94),(.8,.88,1.)])[population.group]
        def configure_mesh(mesh):
            mesh.setShader(shader)
            mesh.setShaderInput("atmosphere", Vec3(0, 0, 0))
            mesh.setShaderInput("emissive", 0.0)
            mesh.setShaderInput("longitude_offset", 0.0)
            mesh.hide()
            return mesh

        def configure_effect(node):
            effect = self.root.attachNewNode(node)
            effect.setTransparency(TransparencyAttrib.MAlpha)
            effect.setTwoSided(True)
            effect.setLightOff()
            effect.setShaderOff()
            effect.setTextureOff()
            effect.setDepthWrite(False)
            effect.hide()
            return effect

        for index, comet in self.population.known.items():
            self.named_meshes[index] = configure_mesh(
                self.root.attachNewNode(irregular_node(comet.key, list(self.population.known).index(index)+2, comet)))

        for i in range(DETAIL_POOL_SIZE):
            mesh = self.root.attachNewNode(irregular_node(f"small-body-{i}", i))
            self.meshes.append(configure_mesh(mesh))
            self.tails.append(configure_effect(dust_tail_node(f"dust-tail-{i}")))
            self.ion_tails.append(configure_effect(dust_tail_node(f"ion-tail-{i}", True)))
            self.comae.append(configure_effect(coma_node(f"coma-{i}")))
        self.rock_texture = rock_texture
        self.ice_texture = ice_texture

    def update(self, heliocentric, sun_m, origin, meters_per_unit, camera, tdb_days,
               visible: bool, min_ratio: float, selected_index=None, magnitude_limit=EYE_MAGNITUDE):
        self.detailed_indices = set()
        self.visible_points[:] = False
        self.nearest_index = None
        self.nearest_distance_m = None
        self.points.node.hide()
        for mesh in (*self.meshes, *self.named_meshes.values(), *self.tails, *self.ion_tails, *self.comae):
            mesh.hide()
        if not visible:
            self.root.hide()
            return
        self.root.show()
        camera = np.asarray(camera, dtype=np.float64)
        camera_helio = np.asarray(origin) - np.asarray(sun_m) + camera*meters_per_unit
        offsets = heliocentric - camera_helio
        distances = np.linalg.norm(offsets, axis=1)
        self.nearest_index = int(np.argmin(distances))
        self.nearest_distance_m = float(distances[self.nearest_index])
        angles = self.population.radius / np.maximum(distances, 1.0)
        tail_angles = np.zeros(len(distances))
        comets = self.population.groups["comets"]
        activity = np.clip((4.-np.linalg.norm(heliocentric[comets], axis=1)/ASTRONOMICAL_UNIT_M)/3.3, 0., 1.)
        tail_angles[comets] = 1.2e9*activity/np.maximum(distances[comets], 1.)
        coma_mag = reflected_magnitude(4.e6*activity, .003, heliocentric[comets], offsets[comets])
        coma_brightness = np.zeros(len(distances))
        coma_brightness[comets] = display_brightness(coma_mag, magnitude_limit) * activity
        tail_angles[coma_brightness <= 0.] = 0.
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
        brightness = np.maximum(display_brightness(magnitude, magnitude_limit), coma_brightness)
        if self.detailed_indices:
            brightness[list(self.detailed_indices)] = 0.
        self.visible_points[:] = np.any(self.point_colors*brightness[:, None]*255. >= 1., axis=1)
        coordinates = offsets/meters_per_unit
        coordinates *= np.minimum(1., 6000./np.maximum(distances/meters_per_unit, 1e-12))[:, None]
        coordinates += camera
        coordinates[~self.visible_points] = camera
        self.points.fill(coordinates, self.point_colors*brightness[:, None])
        for pool_mesh, tail, ion, coma, index in zip(self.meshes, self.tails, self.ion_tails, self.comae, close):
            index = int(index)
            mesh = self.named_meshes.get(index, pool_mesh)
            if mesh == pool_mesh:
                mesh.node().setGeom(0, self.variants[index % len(self.variants)])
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
            mesh.setShaderInput("illumination", float(solar_irradiance_relative(np.linalg.norm(heliocentric[index]))))
            comet = self.population.known.get(index)
            texture = self.named_textures.get(comet.key) if comet else None
            mesh.setTexture(texture or (self.rock_texture if self.population.group[index] == 0 else self.ice_texture))
            if angles[index] >= min_ratio:
                mesh.show()
            if self.population.spec(int(index)).key == "comets":
                activity = comet_activity(np.linalg.norm(heliocentric[index])/ASTRONOMICAL_UNIT_M)
                if activity > 0 and tail_angles[index] >= min_ratio*12 and coma_brightness[index] > 0.:
                    render_distance = np.linalg.norm(np.asarray(center)-camera)
                    factor = render_distance / max(1e-12, distances[index]/meters_per_unit)
                    length = max(0.0, 1.2e9*activity/meters_per_unit*factor)
                    tail.setPos(*map(float, center))
                    tail.lookAt(Point3(*(np.asarray(center)-toward_sun)))
                    tail.setScale(float(length))
                    opacity = float(min(.56, .65*coma_brightness[index]))
                    tail.setColorScale(1.,1.,1.,opacity)
                    tail.show()
                    ion.setPos(*map(float, center))
                    ion.lookAt(Point3(*(np.asarray(center)-toward_sun)))
                    ion.setScale(float(length*1.6))
                    ion.setColorScale(1.,1.,1.,opacity*.48)
                    ion.show()
                    coma.setPos(*map(float, center))
                    coma.setScale(float(7.e7*activity/meters_per_unit*factor))
                    coma.setColorScale(1.,1.,1.,opacity)
                    coma.show()


