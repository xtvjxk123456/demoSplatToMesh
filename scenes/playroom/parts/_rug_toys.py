"""The nesting cups and red-blue vehicle near the north edge of the rug."""
import json
from math import cos, sin, tau
from pathlib import Path

from mathutils import Matrix

import scene_helpers
from _detail import add_rings, rounded_boxes
from _geom import mesh_from


SPEC = Path(__file__).resolve().parents[1] / 'work/rug_toys.json'


def build_rug_toys(col, zone):
    spec = json.loads(SPEC.read_text(encoding='utf8'))['objects']
    cream, red, yellow, green, blue = [scene_helpers.make_pbr_material('rug_toy.' + name, rgb,.41)
        for name,rgb in (('cream',(.86,.79,.64)),('red',(.65,.033,.025)),('yellow',(.81,.56,.040)),
                         ('green',(.19,.44,.100)),('blue',(.033,.24,.53)))]
    x, y, rx, ry, h, _, z = spec['cups']['fit_local_m_rad']
    vertices, faces, bands = [], [], []
    for i,(r, bottom, top) in enumerate(((1,0,.68),(.889,.55,.755),(.792,.63,.823),(.713,.71,.909),(.606,.77,1))):
        start = len(faces)
        rings = [[(x + rx*f*cos(tau*j/56), y + ry*f*sin(tau*j/56), z + h*k)
                    for j in range(56)] for f,k in ((r*.81,bottom),(r,top-.018),(r*.987,top),
                                                   (r-.065,top),(r*.74,bottom+.06))]
        add_rings(vertices, faces, rings)
        bands.extend([i]*(len(faces)-start))
    cups = mesh_from('Floor_NestingCups',vertices,faces,cream,col,zone)
    for material in (red,yellow,green,blue):
        cups.data.materials.append(material)
    for p, idx in zip(cups.data.polygons,bands):
        p.material_index = idx
        p.use_smooth = len(p.vertices) == 4

    _, _, wide, width, h, _, _ = spec['vehicle']['fit_local_m_rad']
    refit = spec['vehicle']['mesh_refit']
    x, y = refit['position_xy_m']
    # ??????????????????? z=.0125 m?
    pose = (Matrix.Translation((x, y, .0125 + refit['base_offset_m']))
            @ Matrix.Rotation(refit['yaw_rad'], 4, 'Z')
            @ Matrix.Rotation(refit['pitch_rad'], 4, 'Y')
            @ Matrix.Rotation(refit['roll_rad'], 4, 'X')
            @ Matrix.Diagonal((*refit['scale'], 1.0)))
    chassis = rounded_boxes('Floor_RugToyChassis', [((-wide,-width*.83,.009),(wide,width*.83,h*.63))],
                            red,col,zone,.008)
    chassis.matrix_basis = pose
    cabin = rounded_boxes('Floor_RugToyCabin', [((-wide*.78,-width*.60,h*.45),(wide*.87,width*.60,h)),
                          ((-wide*.96,-width*.54,.016),(-wide*.58,width*.54,h*.85))], blue,col,zone,.008)
    cabin.matrix_basis = pose
    vertices, faces = [], []
    for a in (-.60,0,.62):
        for side in (-1,1):
            add_rings(vertices,faces,[[(wide*a+.011*cos(tau*i/24),side*w,.011+.011*sin(tau*i/24))
                       for i in range(24)] for w in (width*.69,width*.98,width)])
    wheels = mesh_from('Floor_RugToyWheels',vertices,faces,blue,col,zone)
    wheels.matrix_basis = pose
    for face in wheels.data.polygons:
        face.use_smooth = len(face.vertices)==4
    vertices, faces = [], []
    add_rings(vertices,faces,[[(-wide*d,.010*cos(tau*i/28),h*.56+.010*sin(tau*i/28))
              for i in range(28)] for d in (.95,1.011)])
    lamp = mesh_from('Floor_RugToyHeadlight',vertices,faces,cream,col,zone)
    lamp.matrix_basis = pose
