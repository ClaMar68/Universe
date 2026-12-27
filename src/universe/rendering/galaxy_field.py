import numpy as np
from panda3d.core import (
    Geom, GeomNode, GeomPoints, GeomVertexData, GeomVertexFormat, TransparencyAttrib, Vec3,
)

from universe.astronomy.nebulae import extinction_magnitudes
from universe.astronomy.stellar_catalog import PARSEC_M, SOLAR_RADIUS_M
from universe.rendering.geometry import sphere_node
from universe.rendering.scene_math import projected_sphere

from universe.rendering.optics import EYE_MAGNITUDE, adapted_star_colors, display_brightness

LIMITING_MAGNITUDE = EYE_MAGNITUDE


def apparent_magnitude(absolute_mag, distance_m):
    return np.asarray(absolute_mag) + 5*np.log10(np.maximum(np.asarray(distance_m)/PARSEC_M, 1e-15)/10)


def star_brightness(apparent_mag, magnitude_limit=LIMITING_MAGNITUDE):
    return display_brightness(apparent_mag, magnitude_limit)


def stellar_brightness(absolute_mag, distance_m, magnitude_limit=LIMITING_MAGNITUDE):
    return star_brightness(apparent_magnitude(absolute_mag, distance_m), magnitude_limit)


def model_absolute_magnitude(radii_m, temperature_k):
    luminosity = (np.asarray(radii_m)/SOLAR_RADIUS_M)**2 * (np.asarray(temperature_k)/5772.)**4
    return 4.74 - 2.5*np.log10(np.maximum(luminosity, 1e-12))


POINT_DTYPE = np.dtype([("position", np.float32, 3), ("color", np.uint8, 4)])


class StarPoints:
    def __init__(self, root, name, count, thickness):
        data = GeomVertexData(name, GeomVertexFormat.getV3c4(), Geom.UHDynamic)
        data.setNumRows(count)
        points = GeomPoints(Geom.UHStatic)
        points.addConsecutiveVertices(0, count)
        points.closePrimitive()
        geom = Geom(data)
        geom.addPrimitive(points)
        node = GeomNode(name)
        node.addGeom(geom)
        self.node = root.attachNewNode(node)
        self.node.setRenderModeThickness(thickness)
        self.node.setLightOff()
        self.node.setShaderOff()
        self.node.setTextureOff()
        self.node.setDepthWrite(False)
        self.node.setTransparency(TransparencyAttrib.MAlpha)
        self.buffer = np.empty(count, dtype=POINT_DTYPE)
        self.buffer["color"][:, 3] = 255

    def fill(self, positions, color):
        count = len(positions)
        if count == 0:
            self.node.hide()
            return
        if count != len(self.buffer):
            self.buffer = np.empty(count, dtype=POINT_DTYPE)
            geom = self.node.node().modifyGeom(0)
            geom.modifyVertexData().setNumRows(count)
            primitive = geom.modifyPrimitive(0)
            primitive.clearVertices()
            primitive.addConsecutiveVertices(0, count)
            primitive.closePrimitive()
        self.buffer["position"] = positions
        encoded = np.clip(color*255, 0, 255).astype(np.uint8)
        self.buffer["color"][:, :3] = encoded
        self.buffer["color"][:, 3] = np.where(np.any(encoded > 0, axis=1), 255, 0)
        geom = self.node.node().modifyGeom(0)
        data = geom.modifyVertexData()
        data.modifyArray(0).modifyHandle().setData(self.buffer.tobytes())
        geom.markBoundsStale()
        self.node.node().markBoundsStale()
        self.node.show()


class GalaxyField:
    def __init__(self, root, catalog, model, shader, textures):
        self.catalog = catalog
        self.model = model
        self.root = root.attachNewNode("milky-way-star-field")
        self.catalog_points = StarPoints(self.root, "catalogue-stars", len(catalog), 1.0)
        self.model_points = StarPoints(self.root, "illustrative-stars", len(model), 1.0)
        self.sun_point = StarPoints(self.root, "unresolved-sun", 1, 1.0)
        self.sun_point.node.hide()
        self.visible_catalog = np.zeros(len(catalog), dtype=bool)
        self.visible_model = np.zeros(len(model), dtype=bool)
        self.meshes = []
        self.textures = textures
        for i in range(6):
            mesh = self.root.attachNewNode(sphere_node(f"stellar-photosphere-{i}", 48, 24))
            mesh.setShader(shader)
            mesh.setShaderInput("atmosphere", Vec3(0, 0, 0))
            mesh.setShaderInput("emissive", 1.0)
            mesh.setShaderInput("illumination", 1.0)
            mesh.setShaderInput("sunlight", Vec3(1, 0, 0))
            mesh.setShaderInput("longitude_offset", 0.0)
            mesh.hide()
            self.meshes.append(mesh)

    def mesh_texture(self, temperature):
        return self.textures[0 if temperature < 4000 else 1 if temperature < 6500
                             else 2 if temperature < 9000 else 3]

    @staticmethod
    def _project(positions_m, eye_m, camera, scale_m):
        offsets = positions_m-eye_m
        distance = np.linalg.norm(offsets, axis=1)
        coords = offsets / scale_m
        factor = np.minimum(1., 8000./np.maximum(distance/scale_m, 1e-12))
        return coords*factor[:, None]+camera, offsets, distance

    def update(self, catalog_m, model_m, origin, scale_m, camera, overview, model_visible,
               selected_kind=None, selected_index=None, min_ratio=.0009, magnitude_limit=LIMITING_MAGNITUDE):
        camera = np.asarray(camera, dtype=float)
        eye_m = np.asarray(origin)+camera*scale_m
        self.sun_point.node.hide()
        self.visible_catalog[:] = False
        self.visible_model[:] = False
        for mesh in self.meshes:
            mesh.hide()
        if overview:
            self.catalog_points.node.hide()
            coords, _, _ = self._project(model_m, eye_m, camera, scale_m)
            if model_visible:
                col = self.model.colors * self.model.luminance[:, None]
                self.model_points.fill(coords, col)
            else:
                self.model_points.node.hide()
            return
        close = []
        datasets = (
            ("catalog-star", self.catalog, catalog_m, self.catalog_points, True),
            ("model-star", self.model, model_m, self.model_points, model_visible),
        )
        for kind, data, positions, points, enabled in datasets:
            if not enabled:
                points.node.hide()
                continue
            coords, offsets, distances = self._project(positions, eye_m, camera, scale_m)
            ratios = data.radii_m/np.maximum(distances, 1.)
            indices = np.flatnonzero(ratios >= min_ratio)
            if len(indices):
                shortlist = indices[np.argsort(ratios[indices])[-6:]]
                for i in shortlist:
                    close.append((float(ratios[i]), kind, int(i), offsets[i]/scale_m+camera, data))
                coords[indices] = camera
            if kind == "catalog-star":
                absolute = data.absolute_mag
            else:
                absolute = model_absolute_magnitude(data.radii_m, data.temperature_k)
            brightness = star_brightness(apparent_magnitude(absolute, distances) + extinction_magnitudes(eye_m, offsets), magnitude_limit)
            if kind == "catalog-star":
                self.visible_catalog[:] = (brightness > 0) | (ratios >= min_ratio)
            else:
                self.visible_model[:] = (brightness > 0) | (ratios >= min_ratio)
            coords[brightness <= 0] = camera
            color = adapted_star_colors(data.colors, magnitude_limit)*brightness[:, None]
            points.fill(coords, color)
        close.sort(key=lambda c: (c[1] == selected_kind and c[2] == selected_index, c[0]), reverse=True)
        for mesh, (_, kind, index, center, data) in zip(self.meshes, close):
            projected, radius, _ = projected_sphere(center, camera, float(data.radii_m[index]/scale_m))
            mesh.setPos(*map(float, projected))
            mesh.setScale(radius)
            mesh.setTexture(self.mesh_texture(data.temperature_k[index]))
            mesh.show()


    def show_unresolved_sun(self, center, camera, distance_m, magnitude_limit=LIMITING_MAGNITUDE):
        brightness = float(star_brightness(apparent_magnitude(4.83, distance_m), magnitude_limit))
        if brightness <= 0:
            return False
        projected, _, _ = projected_sphere(center, camera, 1., max_distance=8000.)
        self.sun_point.fill(np.array([projected]), np.array([[brightness, brightness*.94, brightness*.77]]))
        return True

