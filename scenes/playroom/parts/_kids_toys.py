"""儿童桌上的红色带提手玩具、转块活动板和圆片。"""
from math import cos, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix

import materials
import scene_helpers
from _detail import add_rings, bevel, face_uv, pbr, rounded_boxes, subdiv, tubes
from _geom import boxes, mesh_from


def _ovals(name, ellipsoids, mat, col, zone, pose, axis=2):
    verts, faces = [], []
    for center, radii in ellipsoids:
        rings = []
        for k in range(1, 12):
            lat = radians(15 * k - 90)
            ring = []
            for i in range(24):
                a = tau * i / 24
                v = (cos(lat) * cos(a), cos(lat) * sin(a), sin(lat))
                if axis == 1:
                    v = (v[0], v[2], v[1])
                ring.append(tuple(c + q * r for c, r, q in zip(center, radii, v)))
            rings.append(ring)
        add_rings(verts, faces, rings)
    obj = mesh_from(name, verts, faces, mat, col, zone)
    obj.matrix_basis = pose
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return obj


def build_toys(col, zone, base):
    # 多机位三角化的提手顶部、旋钮、两侧金属帽，见 work/kids_table_landmarks.json。
    pose = Matrix.Translation((1.273, .020, base)) @ Matrix.Rotation(radians(-118), 4, 'Z')
    red = scene_helpers.make_pbr_material('toy.kids_red_gloss', (.61, .022, .013), roughness=.27, coat=.27)
    teal = scene_helpers.make_pbr_material('toy.kids_teal', (.08, .47, .54), roughness=.36)
    black = materials.get('plastic.black_matte')
    cream = materials.get('mat.cream')
    metal = materials.get('metal.hardware_satin')
    wood = pbr('wood.kids_table', 'wood', .24)
    # 沿高度收拢的圆壳将底座与提手根部连成一个网格。
    sections = ((.000, .057, .047, .009), (.009, .070, .051, .008),
                (.030, .078, .053, .007), (.070, .082, .056, .007),
                (.111, .075, .054, .009), (.150, .061, .046, .010),
                (.174, .039, .029, .011), (.178, .025, .019, .011))
    rings = [[(rx * cos(a), y + ry * sin(a), z) for a in (tau * i / 32 for i in range(32))]
             for z, rx, ry, y in sections]
    verts, faces = [], []
    add_rings(verts, faces, rings)
    obj = subdiv(mesh_from('Floor_KidsRedToyBody', verts, faces, red, col, zone))
    obj.matrix_basis = pose
    handle = [(-.052, .012, .133), (-.050, .011, .186), (-.047, .010, .214), (-.038, .010, .229),
              (-.022, .010, .241), (0, .010, .245), (.020, .010, .241), (.036, .010, .232),
              (.046, .011, .215), (.050, .012, .188), (.051, .013, .144)]
    handle = [(x, y - .026 * max(0.0, (z - .15) / .095), z) for x, y, z in handle]
    tubes('Floor_KidsRedToyHandle', [(handle, .013)], red, col, zone, sides=14).matrix_basis = pose
    _ovals('Floor_KidsToyDial', [((0, -.044, .085), (.070, .012, .074)),
                                ((.024, -.070, .094), (.021, .016, .022))], cream, col, zone, pose, axis=1)
    dial = scene_helpers.make_pbr_material('toy.kids_dial_red', (.25, .026, .017), roughness=.26)
    _ovals('Floor_KidsToyDialInset', [((0, -.055, .092), (.052, .007, .052))], dial, col, zone, pose, axis=1)
    buttons = [((.080 * cos(a), -.049, .072 + .095 * sin(a)), (.009, .006, .009))
               for a in map(radians, (35, 53, 72, 90, 108, 127, 145))]
    buttons.extend([((x, -.045, .026), (.012, .007, .013)) for x in (-.061, .061)])
    _ovals('Floor_KidsToyButtons', buttons, teal, col, zone, pose, axis=1)
    cords = []
    for s in (-1, 1):
        cords.append(([(s*x, y, z) for x, y, z in ((.118, .006, .130), (.113, .001, .076),
                       (.104, -.004, .035), (.121, -.020, .011), (.152, -.032, .009),
                       (.163, -.012, .009), (.143, .008, .010), (.116, .010, .016))], .008))
    tubes('Floor_KidsToySideLoops', cords, black, col, zone, sides=12).matrix_basis = pose
    _ovals('Floor_KidsToyCaps', [((x, .006, .137), (.018, .018, .015)) for x in (-.118, .118)],
           metal, col, zone, pose)

    # 横向与倾角由活动板上沿和支脚定位。图案可见，逐个字形与背面结构按近似表达。
    panel = Matrix.Translation((1.338, -.248, base)) @ Matrix.Rotation(radians(-127), 4, 'Z')
    panel_face = panel @ Matrix.Rotation(radians(-17), 4, 'X')
    # 侧视图可见一体式厚木侧板，上端收窄，向桌面形成三角支撑。
    side = ((-.006, 0.0), (.082, 0.0), (.092, .082), (.097, .175),
            (.094, .218), (.080, .237), (.075, .244), (.063, .229))
    verts, faces = [], []
    for x in (-.121, .121):
        rings = [[(x + off, y, z) for y, z in side] for off in (-.010, .010)]
        add_rings(verts, faces, rings)
    obj = mesh_from('Floor_KidsActivityFeet', verts, faces, wood, col, zone)
    face_uv(obj, grain=2)
    bevel(obj, .005)
    obj.matrix_basis = panel
    frame = [((x - .010, -.006, 0), (x + .010, .019, .244)) for x in (-.118, .118)]
    frame.extend([((-.111, -.005, z), (.111, .012, z + .009)) for z in (0.012, .224)])
    rounded_boxes('Floor_KidsActivityFrame', frame, wood, col, zone, .005).matrix_basis = panel_face
    path = Path(__file__).resolve().parents[1] / 'data/detail_decals/kids_activity.png'
    if not path.is_file():
        raise FileNotFoundError(f'Run tools/extract_playroom_decals.py using s2m310: {path}')
    mat = scene_helpers.make_pbr_material('print.kids_activity', (.67, .39, .11), roughness=.59)
    tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    mat.node_tree.links.new(tex.outputs['Color'], mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
    tiles = []
    for row in range(5):
        for col_id in range(6):
            x, z = -.110 + col_id * .037, .023 + row * .0404
            tiles.append(((x, -.006, z), (x + .0345, .017, z + .0378)))
    tiles = boxes('Floor_KidsActivityTiles', tiles, mat, col, zone)
    uv = tiles.data.uv_layers.new(name='UVMap').data
    for loop in tiles.data.loops:
        co = tiles.data.vertices[loop.vertex_index].co
        uv[loop.index].uv = ((co.x + .110) / .222, (co.z - .023) / .202)
    tiles.matrix_basis = panel_face

    disc_pose = Matrix.Translation((1.175, -.292, base))
    _ovals('Floor_KidsRedDisc', [((0, 0, .004), (.042, .042, .0042))], red, col, zone, disc_pose)
    spots = [((0, 0, .008), (.007, .007, .0005))]
    spots.extend([((.028 * cos(a), .028 * sin(a), .007), (.005, .005, .0005))
                  for a in (0.5 + i * tau / 7 for i in range(7))])
    _ovals('Floor_KidsRedDiscSpots', spots, cream, col, zone, disc_pose)
