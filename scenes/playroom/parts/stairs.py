"""stairs：实体踏步 + 楼梯侧板（白色裙板）+ 车木栏杆 + 斜扶手 + 端柱。

方向由点云实测确定（2026-12-03）：**朝 +X 升高**，数值一律取 `seams.STAIR_*`，
不在本文件重复写（曾因两处各写一份导致方向写反）。
坡度仍有不确定性：点云按踏面分层拟合的斜率在 0.4~1.0 之间摆动（残差 0.4m），
需要两个机位三角化才能定死，当前用 `seams` 的保守值。

数据源：seams.STAIR_*。
"""
import math

import bmesh
import bpy
from mathutils import Matrix

import materials
import scene_helpers
import seams

X0, X1 = seams.STAIR_X0, seams.STAIR_X1
Y0, Y1 = seams.STAIR_Y0, seams.STAIR_Y1
TOP_Z = seams.STAIR_TOP_Z
N = seams.STAIR_RISERS
RISER_H = TOP_Z / N
TREAD = (X1 - X0) / N
RAIL_H = 0.92
RAIL_MAX_Z = seams.CEILING_Z - 0.02   # 扶手/栏杆不得穿过天花（旧版顶到 3.12，穿顶 0.4m）
POST = 0.026
POSTS_PER_STEP = 2
SKIRT_Y = (Y1 - 0.039, Y1 - 0.035)   # 白色裙板贴墙：厚 4mm、凸出墙面约 5mm
# 2026-12-04：原来 (Y1-0.035, Y1) 凸出墙面 3.5cm，+X 端面在 ref_south_shelves 里形成一条
# 整高硬边（模型 ~913 像素 vs 参考 ~51 像素弱边），把 stairs 的中位误差抬到 14.14px。
# 收成贴墙薄板后深度边消失，只剩白漆对暖墙的低对比色边，与参考图一致。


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


def _boxes(name, box_list, mat, col, parent):
    verts, faces = [], []
    for mn, mx in box_list:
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


def _skirt(name, mat, col, parent):
    """楼梯侧板：三角形竖板，把阶梯包成参考图里的白色平板侧面。"""
    ya, yb = SKIRT_Y
    verts = [(X0, ya, 0.0), (X1, ya, 0.0), (X1, ya, TOP_Z),
             (X0, yb, 0.0), (X1, yb, 0.0), (X1, yb, TOP_Z)]
    faces = [(0, 1, 2), (5, 4, 3),
             (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)]
    return _mesh_from(name, verts, faces, mat, col, parent)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("stairs")
    zone = scene_helpers.make_zone_root("stairs", col, cfg, "stairs", parent=root)

    mat_tread = materials.get("wood.stair_tread")
    mat_rail = materials.get("wood.baluster")
    mat_hand = materials.get("wood.handrail")
    mat_skirt = materials.get("paint.joinery_satin")

    # 1) 实体踏步：每级从地面到该级台面的实心块（朝 +X 升）
    steps = []
    for i in range(N):
        x_lo = X0 + i * TREAD
        x_hi = x_lo + TREAD
        steps.append(((x_lo, Y0, seams.FLOOR_Z), (x_hi, Y1, (i + 1) * RISER_H)))
    _boxes("Stairs_Flight", steps, mat_tread, col, zone)

    # 2) 侧板：房间一侧的白色三角板
    _skirt("Stairs_Skirt", mat_skirt, col, zone)

    # 3) 栏杆柱（每级两根，从踏面到扶手），贴在侧板内侧
    by = Y1 - 0.075
    posts = []
    for i in range(N):
        z_base = (i + 1) * RISER_H
        z_top = min(z_base + RAIL_H, RAIL_MAX_Z)
        if z_top - z_base < 0.10:
            continue                      # 已贴天花，再放柱只会穿顶
        for k in range(POSTS_PER_STEP):
            x_c = X0 + i * TREAD + TREAD * (k + 0.5) / POSTS_PER_STEP
            posts.append(((x_c - POST / 2, by - POST / 2, z_base),
                          (x_c + POST / 2, by + POST / 2, z_top)))
    # 端柱（底端）
    posts.append(((X0 + 0.01, by - 0.06, seams.FLOOR_Z),
                  (X0 + 0.07, by + 0.06, RISER_H + RAIL_H + 0.10)))
    _boxes("Stairs_Balustrade", posts, mat_rail, col, zone)

    # 4) 斜扶手：从底端到顶端
    a = (X0 + 0.05, by, RISER_H + RAIL_H)
    b = (X1 - 0.03, by, TOP_Z + RAIL_H)
    if b[2] > RAIL_MAX_Z:                 # 截到天花高度，保持同一斜率
        t = (RAIL_MAX_Z - a[2]) / (b[2] - a[2])
        b = (a[0] + t * (b[0] - a[0]), by, RAIL_MAX_Z)
    _sloped_bar("Stairs_Handrail", a, b, 0.055, 0.045, mat_hand, col, zone)

    return zone
