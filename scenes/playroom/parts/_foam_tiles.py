"""按量测排布建儿童游戏垫的独立泡沫拼块。"""
import json
from math import atan2, cos, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Vector

import scene_helpers
from _geom import mesh_from


LAYOUT = Path(__file__).resolve().parents[1] / 'work/foam_tile_layout.json'
PALETTE = {
    'green': (.13, .48, .21), 'yellow': (.92, .68, .028),
    'orange': (.95, .37, .027), 'navy': (.049, .069, .31),
    'slate': (.17, .24, .38), 'red': (.58, .031, .025),
    'pink': (.80, .23, .25), 'mauve': (.43, .23, .35),
}


def _plate(name, outline, z0, z1, mat, col, zone):
    n = len(outline)
    verts = [(x, y, z) for z in (z0, z1) for x, y in outline]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2*n))]
    faces.extend((i, (i+1) % n, (i+1) % n+n, i+n) for i in range(n))
    return mesh_from(name, verts, faces, mat, col, zone)


def _toothed_edge(a, b, normal, direction):
    # 所有顶点沿同一条接缝坐标生成，相邻块分别向内让 0.35 mm。
    result = [a]
    delta = b - a
    for i in range(4):
        center = (i + .5) / 4
        for offset, height in ((-.074, 0), (-.056, direction), (.056, direction), (.074, 0)):
            result.append(a + delta * (center + offset) + normal * (.009 * height))
    return result + [b]


def _glyph(name, char, center, scale, angle, z, mat, col, zone):
    if char in ('triangle', 'square', 'disc'):
        n = {'triangle': 3, 'square': 4, 'disc': 40}[char]
        start = angle + (pi / 4 if char == 'square' else 0)
        radius = scale * (.49 if char == 'disc' else .60)
        shape = [center + radius * Vector((cos(start + i * tau / n), sin(start + i * tau / n))) for i in range(n)]
        _plate(name, shape, z, z + .00024, mat, col, zone)
        return
    glyph = bpy.data.curves.new(name, 'FONT')
    glyph.body = char
    glyph.align_x, glyph.align_y = 'CENTER', 'CENTER'
    glyph.size = scale * 1.44
    glyph.offset = .006
    glyph.extrude = .00012
    glyph.resolution_u = 6
    glyph.materials.append(mat)
    obj = bpy.data.objects.new(name, glyph)
    col.objects.link(obj)
    obj.parent = zone
    obj.location = (*center, z + .00012)
    obj.rotation_euler.z = angle


def build_foam_tiles(col, zone):
    data = json.loads(LAYOUT.read_text(encoding='utf8'))
    nw, ne, se, sw = map(Vector, data['quad_nw_ne_se_sw_local_m'])
    shades = {key: scene_helpers.make_pbr_material('foam.tile.' + key, rgb, roughness=.82)
              for key, rgb in PALETTE.items()}
    for mat in shades.values():
        scene_helpers.add_micro_imperfection(mat, noise_scale=110.0, bump_strength=.04, rough_delta=.04)
    rows = data['rows']
    cols = len(rows[0])

    def at(row, column):
        return nw.lerp(ne, column / cols).lerp(sw.lerp(se, column / cols), row / len(rows))

    z = data['plane_m']
    for r, row in enumerate(rows):
        for c, (base, char, insert) in enumerate(row):
            corners = [at(r,c), at(r,c+1), at(r+1,c+1), at(r+1,c)]
            center = sum(corners, Vector((0,0))) / 4
            corners = [p + (center-p).normalized() * .00050 for p in corners]
            outline = []
            for edge, (a,b) in enumerate(zip(corners,corners[1:] + corners[:1])):
                outward = Vector((a.y-b.y, b.x-a.x)).normalized()
                # 北东边凸齿与南西边的凹口互补。贴墙北边只切凹口。
                sign = 1 if edge in (0,1) else -1
                if edge == 0 and r == 0:
                    sign = -1
                outline.extend(_toothed_edge(a, b, outward, sign)[:-1])
            name = 'Floor_FoamMatBase' if (r,c) == (0,0) else f'Floor_FoamMat_{r}_{c}'
            _plate(name, outline, 0.0, z, shades[base], col, zone)
            if char:
                fwd = corners[3] - corners[0]
                heading = atan2(fwd.y, fwd.x)
                angle = heading + pi / 2 if char in ('triangle','square') else heading
                _glyph(f'Floor_FoamLetter_{r}_{c}',char,center,.198,angle,z+.00004,shades[insert],col,zone)

    detail = data['loose_tile']
    center = Vector(detail['center_local_xy_m'])
    angle = radians(detail['angle_deg'])
    u, v = Vector((cos(angle), sin(angle))), Vector((-sin(angle), cos(angle)))
    corners = [center + .15 * (x*u + y*v) for x,y in ((-1,1),(1,1),(1,-1),(-1,-1))]
    outline = []
    for edge,(a,b) in enumerate(zip(corners,corners[1:] + corners[:1])):
        normal = Vector((a.y-b.y,b.x-a.x)).normalized()
        outline.extend(_toothed_edge(a,b,normal,1 if edge % 2 == 0 else -1)[:-1])
    _plate('Floor_FoamMat_Loose',outline,z+.0004,2*z,shades[detail['base']],col,zone)
    _glyph('Floor_FoamMat_LooseInsert','disc',center,.172,angle,2*z+.00004,shades[detail['insert']],col,zone)
