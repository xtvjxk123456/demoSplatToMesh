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
SKIRT_T = 0.004  # Existing facing stock, inset at the room-side Y1 plane.
TREAD_CAP = 0.010  # Design thickness within the requested 12 mm, ref_south_desk wood/paint split.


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


def _facing(name, profiles, mat, col, parent):
    """Extrude room-side x-z profiles into the reserved facing thickness."""
    verts, faces = [], []
    for profile in profiles:
        start = len(verts)
        n = len(profile)
        verts += [(x, y, z) for y in (Y1 - SKIRT_T, Y1) for x, z in profile]
        faces += [tuple(range(start, start + n)), tuple(reversed(range(start + n, start + 2*n)))]
        for i in range(n):
            j = (i + 1) % n
            faces.append((start + j, start + i, start + i + n, start + j + n))
    return _mesh_from(name, verts, faces, mat, col, parent)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("stairs")
    zone = scene_helpers.make_zone_root("stairs", col, cfg, "stairs", parent=root)

    mat_tread = materials.get("wood.stair_tread")
    mat_rail = materials.get("wood.baluster")
    mat_hand = materials.get("wood.handrail")
    mat_step = materials.get("paint.joinery_satin")
    mat_skirt = materials.get("paint.joinery_eggshell")

    # Reserve room for the wood and the facing inside the original step envelope.
    steps, caps, upper_faces = [], [], []
    skirt_start = X0 + TREAD * TREAD_CAP / RISER_H
    for i in range(N):
        x_lo = X0 + i * TREAD
        x_hi = x_lo + TREAD
        top = (i + 1) * RISER_H
        paint_top = top - TREAD_CAP
        steps.append(((x_lo, Y0, seams.FLOOR_Z), (x_hi, Y1 - SKIRT_T, paint_top)))
        caps.append(((x_lo, Y0, paint_top), (x_hi, Y1, top)))
        profile = [(x_lo, max(seams.FLOOR_Z, i * RISER_H - TREAD_CAP)),
                   (x_lo, paint_top), (x_hi, paint_top)]
        if i == 0:
            profile.append((skirt_start, seams.FLOOR_Z))
        upper_faces.append(profile)
    _boxes("Stairs_Flight", steps, mat_step, col, zone)
    _boxes("Stairs_TreadCaps", caps, mat_tread, col, zone)

    # Room-side wainscot below the diagonal with white step fascia above it.
    _facing("Stairs_Skirt", [[(skirt_start, seams.FLOOR_Z), (X1, seams.FLOOR_Z),
                             (X1, TOP_Z - TREAD_CAP)]], mat_skirt, col, zone)
    _facing("Stairs_StepFascia", upper_faces, mat_step, col, zone)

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
