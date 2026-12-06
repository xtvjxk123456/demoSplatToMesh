"""Mesh and UV/PBR helpers for the playroom detail pass."""
from math import cos, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

import materials
import scene_helpers
from _geom import mesh_from


TEXTURES = Path(__file__).resolve().parents[1] / "data" / "detail_pbr"
MAPS = {
    "wood": ("white_maple_veneer", "diff", "rough", "nor_gl", 2.5, (0.40, 0.60), 0.22),
    "cloth": ("bi_stretch", "diff", "rough", "nor_gl", 15.0, (0.70, 0.90), 0.42),
    "metal": ("Metal032_1K-JPG", "Color", "Roughness", "NormalGL", 12.0, (0.10, 0.20), 0.14),
}


def pbr(key, kind, blend=1.0, color=None):
    name = f"detail.{kind}.{key}"
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    params = dict(materials.MATERIALS[key])
    if color is not None:
        params["color"] = color
    if kind == "cloth":
        params["sheen"] = 0.24
    mat = scene_helpers.make_pbr_material(name, **params)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    asset, albedo, rough, normal, repeat, limits, strength = MAPS[kind]
    uv = nodes.new("ShaderNodeTexCoord")
    scale = nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    scale.inputs["Scale"].default_value = repeat
    links.new(uv.outputs["UV"], scale.inputs[0])

    def image(channel, data=False):
        node = nodes.new("ShaderNodeTexImage")
        suffix = "" if kind == "metal" else "_1k"
        path = TEXTURES / f"{asset}_{channel}{suffix}.jpg"
        if not path.is_file():
            raise FileNotFoundError(f"Restore PBR maps listed in work/assets.lock.json: {path}")
        node.image = bpy.data.images.load(str(path), check_existing=True)
        if data:
            node.image.colorspace_settings.name = "Non-Color"
        links.new(scale.outputs["Vector"], node.inputs["Vector"])
        return node.outputs["Color"]

    rgb = nodes.new("ShaderNodeMixRGB")
    rgb.inputs[0].default_value = blend
    rgb.inputs[1].default_value = (*params["color"], 1.0)
    if kind == "wood":
        links.new(image(albedo), rgb.inputs[2])
    else:
        rgb.blend_type = "MULTIPLY"
        links.new(image(albedo), rgb.inputs[2])
    links.new(rgb.outputs[0], bsdf.inputs["Base Color"])

    remap = nodes.new("ShaderNodeMapRange")
    remap.inputs["To Min"].default_value, remap.inputs["To Max"].default_value = limits
    links.new(image(rough, True), remap.inputs["Value"])
    links.new(remap.outputs[0], bsdf.inputs["Roughness"])
    n = nodes.new("ShaderNodeNormalMap")
    n.inputs["Strength"].default_value = strength * (blend if kind == "wood" else 1.0)
    links.new(image(normal, True), n.inputs["Color"])
    links.new(n.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def face_uv(obj, grain=None):
    """Project each face in local metres. Align V along the chosen wood grain axis."""
    mesh = obj.data
    # Ensure we have a proper mesh data block to work with
    if mesh.is_editmode:
        bpy.ops.object.mode_set(mode='OBJECT')
    uv = mesh.uv_layers.new(name="UVMap")
    mesh.update()
    for face in mesh.polygons:
        axis = max(range(3), key=lambda j: abs(face.normal[j]))
        u, v = ((1, 2), (0, 2), (0, 1))[axis]
        if grain == u:
            u, v = v, u
        sign = -1.0 if face.normal[axis] < 0.0 else 1.0
        if (u - v) % 3 == 1:
            sign = -sign
        for i in face.loop_indices:
            co = mesh.vertices[mesh.loops[i].vertex_index].co
            uv.data[i].uv = (sign * co[u], co[v])
    return obj


def subdiv(obj, levels=2):
    """Apply Catmull-Clark subdivision with smooth shading."""
    # Set smooth shading first using bmesh to avoid BMesh data removal issue
    import bmesh
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    for face in bm.faces:
        face.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mod = obj.modifiers.new("Catmull-Clark", "SUBSURF")
    mod.levels = mod.render_levels = levels
    return obj


def bevel(obj, width):
    mod = obj.modifiers.new("Edge radius", "BEVEL")
    mod.width = width
    mod.segments = 3
    return obj


def rounded_boxes(name, bounds, mat, col, parent, radius, grain=None):
    """Subdivide six faces into quads and move the new loops close to the edges."""
    verts, faces = [], []
    for lo, hi in bounds:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=2.0)
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=2, use_grid_fill=True)
        bm.verts.index_update()
        grid = []
        for a, b in zip(lo, hi):
            inset = min(radius, (b - a) * 0.26)
            grid.append((a, a + inset, b - inset, b))
        faces.extend(tuple(len(verts) + v.index for v in f.verts) for f in bm.faces)
        verts.extend(tuple(grid[j][round((co + 1.0) * 1.5)] for j, co in enumerate(v.co))
                     for v in bm.verts)
        bm.free()
    return subdiv(face_uv(mesh_from(name, verts, faces, mat, col, parent), grain))


def add_rings(verts, faces, rings, caps=True, loop=False):
    start, sides = len(verts), len(rings[0])
    verts.extend(v for ring in rings for v in ring)
    for j in range(len(rings) if loop else len(rings) - 1):
        a, b = start + j * sides, start + ((j + 1) % len(rings)) * sides
        faces.extend((a + i, a + (i + 1) % sides, b + (i + 1) % sides, b + i) for i in range(sides))
    if caps:
        faces.append(tuple(start + i for i in reversed(range(sides))))
        faces.append(tuple(len(verts) - sides + i for i in range(sides)))


def tube(verts, faces, path, radius, sides=10):
    points = list(map(Vector, path))
    rings, cross = [], None
    for i, point in enumerate(points):
        direction = (points[min(i + 1, len(points) - 1)] - points[max(0, i - 1)]).normalized()
        cross = (direction.orthogonal() if cross is None else cross - cross.dot(direction) * direction).normalized()
        normal = direction.cross(cross)
        rings.append([point + radius * (cos(tau * j / sides) * cross + sin(tau * j / sides) * normal)
                      for j in range(sides)])
    add_rings(verts, faces, rings)


def tubes(name, paths, mat, col, parent, sides=10):
    verts, faces = [], []
    for path, radius in paths:
        tube(verts, faces, path, radius, sides)
    obj = face_uv(mesh_from(name, verts, faces, mat, col, parent))
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return obj
