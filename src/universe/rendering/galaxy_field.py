import numpy as np
from panda3d.core import (
    Geom, GeomNode, GeomPoints, GeomVertexData, GeomVertexFormat, Vec3,
)

from universe.astronomy.stellar_catalog import PARSEC_M, SOLAR_RADIUS_M
from universe.rendering.geometry import sphere_node

POINT_DTYPE = np.dtype([("position", np.float32, 3), ("color", np.uint8, 4)])


def stellar_brightness(absolute_mag, distance_m, minimum=.015):
    apparent = absolute_mag + 5*np.log10(np.maximum(distance_m/PARSEC_M, 1e-10)/10)
    return np.clip(10**(-.13*(apparent-2)), minimum, 1.)


def model_absolute_magnitude(radii_m, temperature_k):
    luminosity = (radii_m/SOLAR_RADIUS_M)**2 * (temperature_k/5772.)**4
    return 4.74 - 2.5*np.log10(np.maximum(luminosity, 1e-12))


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
        self.buffer = np.empty(count, dtype=POINT_DTYPE)
        self.buffer["color"][:, 3] = 255

    def fill(self, positions, color):
        self.buffer["position"] = positions
        self.buffer["color"][:, :3] = np.clip(color*255, 0, 255).astype(np.uint8)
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
        self.catalog_points = StarPoints(self.root, "catalogue-stars", len(catalog), 1.8)
        self.model_points = StarPoints(self.root, "illustrative-stars", len(model), 1.3)
        self.meshes = []
        self.textures = textures
        for i in range(6):
            mesh = self.root.attachNewNode(sphere_node(f"stellar-photosphere-{i}", 48, 24))
            mesh.setShader(shader)
            mesh.setShaderInput("atmosphere", Vec3(0, 0, 0))
            mesh.setShaderInput("emissive", 1.0)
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
               selected_kind=None, selected_index=None):
        camera = np.asarray(camera, dtype=float)
        eye_m = np.asarray(origin)+camera*scale_m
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
            indices = np.flatnonzero(ratios >= .0009)
            if len(indices):
                shortlist = indices[np.argsort(ratios[indices])[-6:]]
                for i in shortlist:
                    close.append((float(ratios[i]), kind, int(i), offsets[i]/scale_m+camera, data))
                coords[indices] = camera
            if kind == "catalog-star":
                brightness = stellar_brightness(data.absolute_mag, distances)
                color = data.colors*brightness[:, None]
            else:
                brightness = stellar_brightness(
                    model_absolute_magnitude(data.radii_m, data.temperature_k), distances, .035)
                color = data.colors * brightness[:, None]
            points.fill(coords, color)
        close.sort(key=lambda c: (c[1] == selected_kind and c[2] == selected_index, c[0]), reverse=True)
        for mesh, (_, kind, index, center, data) in zip(self.meshes, close):
            mesh.setPos(*map(float, center))
            mesh.setScale(float(data.radii_m[index]/scale_m))
            mesh.setTexture(self.mesh_texture(data.temperature_k[index]))
            mesh.show()
