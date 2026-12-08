"""Measured desk monitor, handprint and layered desktop clutter."""
import json
from math import radians, sin, pi
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

import scene_helpers
from _detail import rounded_boxes, subdiv
from _geom import boxes, mesh_from


ROOT = Path(__file__).resolve().parents[1]


def _monitor(spec, surface, dark, col, zone):
    center = Vector(spec['front_center_m'])
    right = Vector(spec['frame_right'])
    up = Vector(spec['frame_up'])
    back = up.cross(right)
    rotation = Matrix((right, back, up)).transposed().to_4x4()
    pose = Matrix.Translation(center) @ rotation
    w, h = spec['width_m']/2, spec['height_m']/2
    panel = rounded_boxes('North_DeskDark', [((-w, 0, -h), (w, .029, h))],
                          dark, col, zone, .004)
    panel.matrix_basis = pose
    screen = scene_helpers.make_pbr_material('desk.screen.dark', (.022, .018, .013), .34,
                                             specular=.32)
    screen_obj = rounded_boxes('North_DeskScreen', [((-w+.008, -.0010, -h+.008),
                              (w-.008, -.0002, h-.008))], screen, col, zone, .001)
    screen_obj.matrix_basis = pose
    mount = center - up*(h-.016) + back*.026
    base = center - up*h
    holder = [((base.x-.097, 1.612, surface), (base.x+.096, 1.683, surface+.011)),
              ((mount.x-.023, mount.y-.010, surface+.011), (mount.x+.022, mount.y+.010, mount.z))]
    rounded_boxes('North_DeskStand', holder, dark, col, zone, .003)


def _card(corners, surface, col, zone):
    material = scene_helpers.make_pbr_material('desk.card.handprint', (.79, .42, .012), .74)
    tree = material.node_tree
    tex = tree.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(str(ROOT/'data/detail_decals/desk_handprint.png'), check_existing=True)
    tree.links.new(tex.outputs['Color'], tree.nodes['Principled BSDF'].inputs['Base Color'])
    points = [Vector(p) for p in corners]
    points += [p+Vector((0,.003,0)) for p in points]
    card = mesh_from('North_DeskHandprint', points, [(0,3,2,1), (4,5,6,7), (0,1,5,4),
                     (1,2,6,5), (2,3,7,6), (3,0,4,7)], material, col, zone)
    uvs = card.data.uv_layers.new(name='Printed face').data
    coordinates = ((0,1),(1,1),(1,0),(0,0))
    for loop in card.data.loops:
        uvs[loop.index].uv = coordinates[loop.vertex_index%4]
    west, east = corners[3][0], corners[2][0]
    rounded_boxes('North_DeskHandprintSupport', [((west+.012,1.682,surface),
                  (east-.012,1.715,surface+.004))], material, col, zone, .001)


def _papers(name, cx, cy, width, depth, base, height, angle, cover, col, zone):
    paper = scene_helpers.make_pbr_material('desk.paper.edges', (.63,.53,.38), .80)
    pose = Matrix.Translation((cx,cy,base)) @ Matrix.Rotation(radians(angle),4,'Z')
    layers = []
    for i in range(5):
        dx,dy = .0018*sin(i*2.3),.0021*sin(i*1.8)
        w,d = width/2,depth/2
        layers.append(((dx-w,dy-d,height*i/5),(dx+w,dy+d,height*(i+1)/5-.00035)))
    stack = boxes(name, layers, paper, col, zone)
    stack.matrix_basis = pose
    stack.data.materials.append(cover)
    for face in stack.data.polygons:
        if min(face.vertices) >= 32:
            face.material_index = 1


def build_desk_top(col, zone, surface, dark):
    data = json.loads((ROOT/'work/desk_top_refit.json').read_text(encoding='utf8'))
    _monitor(data['monitor'], surface, dark, col, zone)
    _card(data['card_front_corners_m'], surface, col, zone)
    green = scene_helpers.make_pbr_material('desk.paper.green_folder', (.44,.43,.24), .71)
    white = scene_helpers.make_pbr_material('desk.paper.package', (.85,.70,.51), .69)
    red = scene_helpers.make_pbr_material('desk.red.case', (.67,.034,.018), .47)
    _papers('North_DeskLeftPapers', -.184,1.316,.325,.222,surface,.051,2,green,col,zone)
    rounded_boxes('North_DeskWhiteBox', [((-.354,1.463,surface),(-.143,1.671,1.187))],
                  white,col,zone,.006)
    rounded_boxes('North_DeskWhiteBoxEnd', [((-.142,1.464,surface+.003),(-.122,1.665,1.183))],
                  red,col,zone,.005)
    rounded_boxes('North_DeskRightFolder', [((.494,1.514,surface),(.798,1.680,1.132))],
                  dark,col,zone,.007)
    _papers('North_DeskRightPapers', .646,1.590,.286,.153,1.132,.033,-2,green,col,zone)
    cloth = scene_helpers.make_pbr_material('desk.cloth.folded', (.13,.111,.094), .92, sheen=.16)
    patch = []
    for j in range(7):
        for i in range(13):
            x,y = i/12,j/6
            patch.append((.537+.186*x,1.542+.101*y,
                          1.169+.029*sin(pi*x)*sin(pi*y)+.0035*sin(13*x+4*y)*sin(pi*y)))
    faces = [(j*13+i,j*13+i+1,(j+1)*13+i+1,(j+1)*13+i) for j in range(6) for i in range(12)]
    soft = subdiv(mesh_from('North_DeskCloth', patch, faces, cloth, col, zone), 1)
    trim = soft.modifiers.new('Folded cloth edge', 'SOLIDIFY')
    trim.thickness = .003
    rounded_boxes('North_DeskRedCase', [((.675,1.359,surface),(.799,1.465,surface+.027))],
                  red,col,zone,.009)
