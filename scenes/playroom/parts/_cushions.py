"""Two round cushions fitted to the calibrated Playroom images."""
import json
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
from mathutils import Vector

import scene_helpers
from _detail import add_rings, subdiv
from _geom import mesh_from


SCENE = Path(__file__).resolve().parents[1]


def _materials(key, spec):
    fabric = scene_helpers.make_pbr_material(f'cushion.{key}.fabric', (.5,.25,.04), roughness=.84, sheen=.28)
    tree = fabric.node_tree
    tex = tree.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(str(SCENE / f'data/detail_decals/cushion_{key}.png'), check_existing=True)
    tree.links.new(tex.outputs['Color'], tree.nodes['Principled BSDF'].inputs['Base Color'])
    color = tuple((v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for v in spec['back_srgb'])
    back = scene_helpers.make_pbr_material(f'cushion.{key}.back', color, roughness=.84, sheen=.28)
    for mat in (fabric, back):
        scene_helpers.add_micro_imperfection(mat, noise_scale=130, bump_strength=.06, rough_delta=.05)
    return fabric, back


def build_cushions(col, zone):
    spec = json.loads((SCENE / 'work/cushions.json').read_text(encoding='utf8'))
    for key, part in spec['parts'].items():
        center = Vector(part['center_local_m'])
        width, height, thickness = part['radii_m']
        yaw, tilt = part['yaw_rad'], part['tilt_rad']
        right = Vector((sin(yaw), -cos(yaw), 0))
        forward = Vector((-cos(yaw) * cos(tilt), -sin(yaw) * cos(tilt), sin(tilt)))
        up = forward.cross(right)
        rings, uv = [], []
        for i in range(1, 24):
            latitude = pi * i / 24
            ring = []
            for j in range(48):
                angle = tau * j / 48
                r = sin(latitude) * (1 + .011 * cos(5 * angle + .3) + .008 * sin(9 * angle))
                u, v = r * cos(angle), r * sin(angle)
                depth = thickness * cos(latitude) * (1 + .030 * cos(8 * angle) * r*r)
                p = center + right * (width * u) + up * (height * v) + forward * depth
                p.z = max(.0125, p.z)
                p.x = min(part.get('back_limit_local_x_m',1.708), p.x)
                ring.append(p)
                uv.append(((u + 1) / 2, (v + 1) / 2))
            rings.append(ring)
        vertices, faces = [], []
        add_rings(vertices, faces, rings)
        fabric, back = _materials(key, part)
        obj = mesh_from(f'Floor_Cushion{key.title()}', vertices, faces, fabric, col, zone)
        obj.data.materials.append(back)
        layer = obj.data.uv_layers.new(name='CushionFront').data
        for face in obj.data.polygons:
            if sum((obj.data.vertices[v].co - center).dot(forward) for v in face.vertices) < 0:
                face.material_index = 1
            for loop in face.loop_indices:
                layer[loop].uv = uv[obj.data.loops[loop].vertex_index]
        subdiv(obj)
