from math import cos, pi, sin

from panda3d.core import (
    Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter,
)


def sphere_node(name: str, segments: int = 64, rings: int = 32) -> GeomNode:
    if segments < 3 or rings < 2:
        raise ValueError("Sphere tessellation is too small")
    data = GeomVertexData(name, GeomVertexFormat.getV3n3t2(), Geom.UHStatic)
    data.setNumRows((segments + 1) * (rings + 1))
    vertices = GeomVertexWriter(data, "vertex")
    normals = GeomVertexWriter(data, "normal")
    texcoords = GeomVertexWriter(data, "texcoord")
    for row in range(rings + 1):
        lat = -pi / 2 + pi * row / rings
        for col in range(segments + 1):
            lon = -pi + 2 * pi * col / segments
            vector = (cos(lat) * cos(lon), cos(lat) * sin(lon), sin(lat))
            vertices.addData3f(*vector)
            normals.addData3f(*vector)
            texcoords.addData2f(col / segments, row / rings)

    triangles = GeomTriangles(Geom.UHStatic)
    stride = segments + 1
    for row in range(rings):
        for col in range(segments):
            a = row * stride + col
            b = a + 1
            c = a + stride
            d = c + 1
            if row:
                triangles.addVertices(a, b, c)
            if row != rings - 1:
                triangles.addVertices(b, d, c)
    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def ring_node(name: str, segments: int = 128) -> GeomNode:
    data = GeomVertexData(name, GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vertices = GeomVertexWriter(data, "vertex")
    colors = GeomVertexWriter(data, "color")
    triangles = GeomTriangles(Geom.UHStatic)
    bands = (
        (1.28, 1.51, (0.46, 0.41, 0.32, 0.40)),
        (1.51, 1.95, (0.79, 0.71, 0.57, 0.78)),
        (2.03, 2.34, (0.66, 0.60, 0.48, 0.53)),
    )
    index = 0
    for inner, outer, color in bands:
        for step in range(segments + 1):
            angle = 2 * pi * step / segments
            for radius in (inner, outer):
                vertices.addData3f(radius * cos(angle), radius * sin(angle), 0)
                colors.addData4f(*color)
        for step in range(segments):
            a = index + step * 2
            triangles.addVertices(a, a + 1, a + 2)
            triangles.addVertices(a + 1, a + 3, a + 2)
        index += 2 * (segments + 1)

    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def region_guide_node(name: str, color: tuple[float, float, float, float],
                      spherical: bool = False, segments: int = 128) -> GeomNode:
    from panda3d.core import LineSegs
    from universe.astronomy.pluto import ecliptic_to_equatorial

    lines = LineSegs(name)
    lines.setThickness(1)
    lines.setColor(*color)
    planes = ((0, 1), (0, 2), (1, 2)) if spherical else ((0, 1),)
    for first, second in planes:
        for i in range(segments + 1):
            angle = 2 * pi * i / segments
            vector = [0.0, 0.0, 0.0]
            vector[first], vector[second] = cos(angle), sin(angle)
            point = ecliptic_to_equatorial(tuple(vector))
            if i == 0:
                lines.moveTo(*point)
            else:
                lines.drawTo(*point)
    return lines.create()

