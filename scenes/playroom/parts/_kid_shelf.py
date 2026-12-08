"""Wall-mounted children's display shelf with individual editable book volumes."""
import json
from math import radians
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

import scene_helpers
from _detail import bevel, tubes
from _geom import boxes, mesh_from


SCENE = Path(__file__).resolve().parents[1]


def build_kid_shelf(col, zone, cfg, white):
    layout = json.loads((SCENE / 'work/kid_shelf.json').read_text(encoding='utf8'))
    left, right = layout['x_bounds']
    bottom, top = layout['sides_z_bounds']
    front = layout['front_y']
    rear = 1.703
    board = .016
    shelves = [((left, front, bottom), (left + board, rear, top)),
               ((right - board, layout['right_y'], bottom), (right, rear, top))]
    for z in layout['shelf_top_z_m']:
        shelves.append(((left + board, front, z - .024), (right - board, rear, z)))
    bevel(boxes('North_ShelvesKids', shelves, white, col, zone), .006)

    rail_y = layout['rails_depth_local_y_m']
    paths = [([(left + board, rail_y, z), (right - board, rail_y - .026, z)], .009)
             for z in layout['rail_z_m']]
    tubes('North_ShelvesKidsRails', paths, white, col, zone, sides=16)

    cameras = json.loads((SCENE / layout['pose_file']).read_text(encoding='utf8'))['cameras']
    view = next(cam for cam in cameras if cam['id'] == layout['source_view'])
    world_to_room = Matrix.Rotation(-radians(cfg['coordinate_system']['room_yaw_deg']), 4, 'Z')
    camera = world_to_room @ Matrix(view['c2w'])
    origin = camera.translation

    def cover_corner(u, v, depth, z_bottom):
        ray = camera.to_3x3() @ Vector(((u-view['cx']) / view['fx'], -(v-view['cy']) / view['fy'], -1))
        # Book fronts lean toward the wall. The lower edge is constrained by the supporting shelf.
        tilt = .10
        distance = (depth - origin.y + tilt*(origin.z-z_bottom)) / (ray.y-tilt*ray.z)
        p = origin + distance * ray
        p.x = min(right - board, max(left + board, p.x))
        p.z = max(z_bottom, p.z)
        return p

    vertices, faces, cover_uvs = [], [], {}
    for n,(row,(u0,v0,u1,v1),depth) in enumerate(layout['books']):
        z = layout['shelf_top_z_m'][row]
        corners = [cover_corner(u,v,depth,z) for u,v in ((u0,v1),(u1,v1),(u1,v0),(u0,v0))]
        for p in corners[:2]:
            p.z = z + .0005
        first = len(vertices)
        vertices.extend(corners + [p + Vector((0,.010 + .002*(n % 4),0)) for p in corners])
        faces.extend(tuple(first + i for i in f) for f in ((0,1,2,3),(7,6,5,4),
                     (0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)))
        x0, y0 = n % 6 * 128 + 3.5, 768 - (n // 6 * 192 + 188.5)
        x1, y1 = x0 + 121, y0 + 185
        cover_uvs[first] = tuple((u/768,v/768) for u,v in ((x0,y0),(x1,y0),(x1,y1),(x0,y1)))

    edges = scene_helpers.make_pbr_material('paper.kids_shelf.leaves', (.59,.47,.29), roughness=.82)
    printed = scene_helpers.make_pbr_material('paper.kids_shelf.covers', (.55,.39,.2), roughness=.66)
    tree = printed.node_tree
    tex = tree.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(str(SCENE / 'data/detail_decals/kid_shelf_books.png'), check_existing=True)
    tree.links.new(tex.outputs['Color'], tree.nodes['Principled BSDF'].inputs['Base Color'])
    obj = mesh_from('North_ShelvesKidsBooks', vertices, faces, edges, col, zone)
    obj.data.materials.append(printed)
    layer = obj.data.uv_layers.new(name='CoverAtlas').data
    for face in obj.data.polygons:
        if face.normal.y > -.65:
            continue
        first = min(face.vertices)
        if first not in cover_uvs or max(face.vertices) != first + 3:
            continue
        face.material_index = 1
        for i in face.loop_indices:
            layer[i].uv = cover_uvs[first][obj.data.loops[i].vertex_index-first]
