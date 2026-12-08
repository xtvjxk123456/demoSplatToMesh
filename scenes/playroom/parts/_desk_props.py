"""测量后建模的书桌下散件。"""
import json
from math import cos, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

import scene_helpers
from _detail import add_rings, bevel, rounded_boxes, subdiv
from _geom import mesh_from


SCENE = Path(__file__).resolve().parents[1]


def _cloud(spec, cameras, col, zone, yaw):
    center = Vector(spec['origin_m'])
    normal = Vector(spec['normal']).normalized()
    right = Vector(spec['right']).normalized()
    up = normal.cross(right).normalized()
    right = up.cross(normal).normalized()
    rings = []
    for scale, depth in ((.14, -1), (.45, -.96), (.80, -.73), (.985, -.29),
                         (1.0, 0), (.985, .42), (.84, .80), (.57, 1), (.26, 1.13), (.10, 1.14)):
        puff = spec['back_puff_m'] if depth < 0 else spec['front_puff_m']
        ring = []
        for x, y in spec['outline']:
            p = center + scale * (x*right + y*up) + depth * puff * normal
            p.z = max(.026, p.z)
            ring.append(p)
        rings.append(ring)
    verts, faces = [], []
    add_rings(verts, faces, rings)
    cloth = scene_helpers.make_pbr_material('cushion.cloud', (.62,.58,.48), roughness=.86, sheen=.24)
    front = cloth.copy()
    front.name = 'cushion.cloud.face'
    tree = front.node_tree
    tex = tree.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(str(SCENE / 'data/detail_decals/cushion_cloud.png'),check_existing=True)
    tex.extension = 'EXTEND'
    tree.links.new(tex.outputs['Color'],tree.nodes['Principled BSDF'].inputs['Base Color'])
    for material in (cloth,front):
        scene_helpers.add_micro_imperfection(material,noise_scale=105,bump_strength=.06,rough_delta=.045)
    obj = mesh_from('Floor_CushionCloud',verts,faces,cloth,col,zone)
    obj.data.materials.append(front)
    cam = next(c for c in cameras if c['id'] == spec['texture_view'])
    transform = Matrix(cam['c2w']).inverted() @ Matrix.Rotation(radians(yaw),4,'Z')
    uvs = obj.data.uv_layers.new(name='CloudFront').data
    for face in obj.data.polygons:
        if min(face.vertices) >= 4*len(spec['outline']):
            face.material_index = 1
        for i in face.loop_indices:
            x,y,z = transform @ obj.data.vertices[obj.data.loops[i].vertex_index].co
            u = cam['cx'] - cam['fx']*x/z
            v = cam['cy'] + cam['fy']*y/z
            uvs[i].uv = ((u - 318)/301,(843 - v)/158)
    subdiv(obj)


def _roll(spec, col, zone):
    start, end = map(Vector,spec['endpoints_local_m'])
    axis = (end-start).normalized()
    right = axis.cross(Vector((0,0,1))).normalized()
    up = right.cross(axis).normalized()
    outer, inner = spec['radius_m'], spec['radius_m'] - spec['thickness_m']
    rings = []
    for center, radius in ((start,outer),(end,outer),(end,inner),(start,inner)):
        rings.append([center + radius*(cos(tau*i/56)*right + sin(tau*i/56)*up) for i in range(56)])
    vertices, faces = [], []
    add_rings(vertices,faces,rings,caps=False,loop=True)
    paper = scene_helpers.make_pbr_material('paper.playroom.roll', (.83,.72,.52), roughness=.81)
    roll = mesh_from('Floor_PaperRoll',vertices,faces,paper,col,zone)
    for i,p in enumerate(roll.data.polygons):
        p.use_smooth = (i//56)%2 == 0
    bevel(roll,.0007)


def _tissue(spec, col, zone):
    w,d = (v/2 for v in spec['extent_xy_m'])
    h = spec['height_m']
    pose = Matrix.Translation((*spec['center_local_xy_m'],0)) @ Matrix.Rotation(spec['yaw_rad'],4,'Z')
    box_mat = scene_helpers.make_pbr_material('paper.playroom.tissue_box', (.38,.47,.042), roughness=.53)
    paper = scene_helpers.make_pbr_material('paper.playroom.tissue', (.86,.79,.68), roughness=.88)
    bounds = [((-w,-d,0),(w,d,h - .006)),((-w,-d,h - .006),(-.027,d,h)),
              ((.027,-d,h-.006),(w,d,h)),((-.027,-d,h-.006),(.027,-.017,h)),
              ((-.027,.017,h-.006),(.027,d,h))]
    box = rounded_boxes('Floor_TissueBox',bounds,box_mat,col,zone,.004)
    box.matrix_basis = pose
    vertices, faces = [], []
    for i in range(7):
        t = i/6
        for j in range(7):
            u = j/3-1
            x = (.018 + .027*t)*u + .034*t*t
            y = -.015*t + .008*sin(5*u + 2*t)*t
            z = h-.004 + .070*t - (.015 + .005*cos(7*u))*u*u*t
            vertices.append((x,y,z))
            if i and j:
                n = i*7+j
                faces.append((n-8,n-7,n,n-1))
    tissue = mesh_from('Floor_Tissue',vertices,faces,paper,col,zone)
    tissue.matrix_basis = pose
    subdiv(tissue,1)
    tissue.modifiers.new('Paper thickness','SOLIDIFY').thickness = .00065


def build_desk_props(col, zone, cfg):
    spec = json.loads((SCENE / 'work/desk_floor_props.json').read_text(encoding='utf8'))
    cameras = json.loads((SCENE / spec['pose_file']).read_text(encoding='utf8'))['cameras']
    _cloud(spec['cloud'],cameras,col,zone,cfg['coordinate_system']['room_yaw_deg'])
    _roll(spec['paper_roll'],col,zone)
    _tissue(spec['tissue'],col,zone)
