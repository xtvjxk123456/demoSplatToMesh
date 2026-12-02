"""stairs：踏步（实体斜梯）+ 车木栏杆 + 斜扶手 + 端柱。

方向由点云实测确定：北侧带 z p90 从 x=-1.7 的 2.60m 降到 x=+1.5 的 0.68m，
即**楼梯向西升高**，底端在东（靠门），顶端在西并没入天花洞口
（洞口见 shell.STAIR_HOLE_X / seam s.stair_opening）。
"""
import math

import bmesh
import bpy
from mathutils import Matrix

import materials
import scene_helpers
import seams

Y_IN, Y_OUT = 0.86, 1.70      # 楼梯宽度（贴北墙）
X_BOTTOM = -0.10              # 最下一级的踏面前缘（参考图里底端在中偏左）
N_RISERS = 13
RISER_H = seams.CEILING_Z / N_RISERS      # ≈0.2088
TREAD = 0.155                             # 踏面进深（受限于西墙；空间受限楼梯，约 53°）
RAIL_H = 0.92                             # 扶手相对踏面高度
POST = 0.026                              # 栏杆截面
POSTS_PER_STEP = 2                        # 每级两根，接近参考图的密排车木栏杆


def _mesh_from(name, verts, faces, mat, col, parent):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.data.materials.append(mat)
    col.objects.link(ob)
    ob.parent = parent
    return ob


def _box(name, mn, mx, mat, col, parent):
    v = [(mn[0], mn[1], mn[2]), (mx[0], mn[1], mn[2]), (mx[0], mx[1], mn[2]), (mn[0], mx[1], mn[2]),
         (mn[0], mn[1], mx[2]), (mx[0], mn[1], mx[2]), (mx[0], mx[1], mx[2]), (mn[0], mx[1], mx[2])]
    f = [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)] + [(0, 3, 2, 1), (4, 5, 6, 7)]
    return _mesh_from(name, v, f, mat, col, parent)


def _boxes(name, boxes, mat, col, parent):
    verts, faces = [], []
    for mn, mx in boxes:
        b = len(verts)
        verts += [(mn[0], mn[1], mn[2]), (mx[0], mn[1], mn[2]), (mx[0], mx[1], mn[2]), (mn[0], mx[1], mn[2]),
                  (mn[0], mn[1], mx[2]), (mx[0], mn[1], mx[2]), (mx[0], mx[1], mx[2]), (mn[0], mx[1], mx[2])]
        faces += [(b + i, b + (i + 1) % 4, b + 4 + (i + 1) % 4, b + 4 + i) for i in range(4)] + \
                 [(b + 0, b + 3, b + 2, b + 1), (b + 4, b + 5, b + 6, b + 7)]
    return _mesh_from(name, verts, faces, mat, col, parent)


def _sloped_bar(name, a, b, width, thick, mat, col, parent):
    """从 a 到 b（xz 平面内的直线）建一根方形截面的斜杆。"""
    ax, ay, az = a
    bx, by, bz = b
    length = math.hypot(bx - ax, bz - az)
    verts = [(-length / 2, -width / 2, -thick / 2), (length / 2, -width / 2, -thick / 2),
             (length / 2, width / 2, -thick / 2), (-length / 2, width / 2, -thick / 2),
             (-length / 2, -width / 2, thick / 2), (length / 2, -width / 2, thick / 2),
             (length / 2, width / 2, thick / 2), (-length / 2, width / 2, thick / 2)]
    faces = [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)] + [(0, 3, 2, 1), (4, 5, 6, 7)]
    ob = _mesh_from(name, verts, faces, mat, col, parent)
    theta = math.atan2(-(bz - az), bx - ax)
    ob.matrix_basis = (Matrix.Translation(((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2))
                       @ Matrix.Rotation(theta, 4, "Y"))
    return ob


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("stairs")
    zone = scene_helpers.make_zone_root("stairs", col, cfg, "stairs", parent=root)

    mat_tread = materials.get("wood.stair_tread")
    mat_rail = materials.get("wood.baluster")
    mat_hand = materials.get("wood.handrail")

    # 1) 实体踏步：每级是从地面到该级台面的实心块（闭合斜梯）
    steps = []
    for i in range(N_RISERS):
        x_hi = X_BOTTOM - i * TREAD
        x_lo = x_hi - TREAD
        steps.append(((x_lo, Y_IN, seams.FLOOR_Z), (x_hi, Y_OUT, (i + 1) * RISER_H)))
    _boxes("Stairs_Flight", steps, mat_tread, col, zone)

    # 2) 栏杆柱（每级两根，从踏面到扶手）
    by = Y_IN + 0.03
    posts = []
    for i in range(N_RISERS):
        z_top = (i + 1) * RISER_H
        for k in range(POSTS_PER_STEP):
            x_c = X_BOTTOM - i * TREAD - TREAD * (k + 0.5) / POSTS_PER_STEP
            posts.append(((x_c - POST / 2, by - POST / 2, z_top),
                          (x_c + POST / 2, by + POST / 2, z_top + RAIL_H)))
    # 端柱
    posts.append(((X_BOTTOM - 0.05, by - 0.06, seams.FLOOR_Z),
                  (X_BOTTOM + 0.05, by + 0.06, RISER_H + RAIL_H + 0.10)))
    _boxes("Stairs_Balustrade", posts, mat_rail, col, zone)

    # 3) 斜扶手：一根，从底端第一级踏面到顶端最后一级
    a = (X_BOTTOM + 0.06, by, RISER_H + RAIL_H)
    x_top = X_BOTTOM - N_RISERS * TREAD
    b = (x_top, by, N_RISERS * RISER_H + RAIL_H)
    _sloped_bar("Stairs_Handrail", a, b, 0.055, 0.045, mat_hand, col, zone)

    return zone
