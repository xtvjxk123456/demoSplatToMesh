"""shell：地板、天花（上层木地板底面，带楼梯口）、四面墙、南半边跌级吊顶、楼梯间。

2026-12-03 按 A1 实测重排：
- 房间地板 x[-2.177,1.71] y[-1.69,1.72]；-Y 侧 x[-1.05,0.40] 段是楼梯间凹位（延伸到 y=-2.46）
- 天花在楼梯上方开口 x[-0.20,0.45] y[-1.69,-1.45]
- 南墙只存在于 x≥0.40（x<0.40 是楼梯与楼梯间），西墙在 y[-1.70,-1.30] 有通走廊的门洞
- 南半边有跌级吊顶：z=2.45，前缘 y=-0.76（参考图门上方那条白带）

墙位一律取 seams.*，这里不再写死数值（曾因写死 -2.16/1.76/-1.76/1.78 与 seams 差 4~8cm，
导致每个贴墙件都浮空）。
"""
import bmesh
import bpy
from _geom import mesh_from

import materials
import scene_helpers
import seams
from south_wall import DOOR_PROFILE

X0, X1 = seams.WEST_WALL_X, seams.EAST_WALL_X
Y0, Y1 = seams.SOUTH_WALL_Y, seams.NORTH_WALL_Y
Z0, Z1 = seams.FLOOR_Z, seams.CEILING_Z
T = seams.WALL_T

# 楼梯间凹位（-Y 侧）
RX0, RX1 = seams.STAIR_X0, seams.STAIR_X1
RY0, RY1 = seams.STAIR_Y0 - T, Y0

# 天花洞口
HX0, HX1 = seams.STAIR_HOLE_X
HY0, HY1 = seams.STAIR_HOLE_Y

# 西墙门洞
WY0, WY1 = seams.WEST_OPENING_Y
WZ0, WZ1 = seams.WEST_OPENING_Z

# work/spec_trim.json: south_desk + overview_nw, upper-edge rays and bead relief.
SKIRT_TOP, SKIRT_T = 0.188, 0.015
# work/spec_trim.json: north_stairs + overview_se, lower lip and z=2.714 ceiling rays.
CORNICE_BOTTOM, CORNICE_T = 2.625, 0.132


def _mesh_box(name, boxes, mat, col, parent):
    """把一组 (mn, mx) 盒体合成一个网格对象（box 之间不共享面）。"""
    verts, faces = [], []
    for mn, mx in boxes:
        b = len(verts)
        verts += [(mn[0], mn[1], mn[2]), (mx[0], mn[1], mn[2]),
                  (mx[0], mx[1], mn[2]), (mn[0], mx[1], mn[2]),
                  (mn[0], mn[1], mx[2]), (mx[0], mn[1], mx[2]),
                  (mx[0], mx[1], mx[2]), (mn[0], mx[1], mx[2])]
        faces += [(b + i, b + (i + 1) % 4, b + 4 + (i + 1) % 4, b + 4 + i) for i in range(4)]
        faces += [(b + 0, b + 3, b + 2, b + 1), (b + 4, b + 5, b + 6, b + 7)]

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    obj.parent = parent
    return obj


def _ceiling_boxes():
    """天花减楼梯口：按洞口把整块板拆成 3 块（西 / 东 / 洞南侧）。"""
    return [
        ((X0, Y0, Z1), (HX0, Y1, Z1 + T)),           # 洞口以西整条
        ((HX1, Y0, Z1), (X1, Y1, Z1 + T)),           # 洞口以东整条
        ((HX0, HY1, Z1), (HX1, Y1, Z1 + T)),         # 洞口南侧（往房间内侧）
    ]


def _west_wall_boxes():
    """西墙：门洞两侧 + 门洞上方过梁。墙在房间外侧（X0-T..X0），
    和北/东墙一致；之前写成 X0..X0+T 会吃掉贴墙的衣柜和婴儿车。"""
    return [
        ((X0 - T, Y0, Z0), (X0, WY0, Z1)),                    # 洞口以南的窄条
        ((X0 - T, WY1, Z0), (X0, Y1, Z1)),                    # 洞口以北整段
        ((X0 - T, WY0, WZ1), (X0, WY1, Z1)),                  # 门洞上方过梁
    ]


def _cornice(col, zone, mat):
    """Sweep a splayed profile with mitered ends at the closed corners."""
    t = CORNICE_T
    runs = [
        ((X0, Y1), (X1, Y1), (X0 + t, Y1 - t), (X1 - t, Y1 - t)),
        ((X0, Y0), (X0, Y1), (X0 + t, Y0), (X0 + t, Y1 - t)),
        ((X1, Y0), (X1, Y1), (X1 - t, Y0 + t), (X1 - t, Y1 - t)),
        # HY0=Y0; start at HX1 to leave the ceiling opening clear.
        ((HX1, Y0), (X1, Y0), (HX1, Y0 + t), (X1 - t, Y0 + t)),
    ]
    verts, faces = [], []
    for a, b, front_a, front_b in runs:
        i = len(verts)
        verts += [(*a, CORNICE_BOTTOM), (*a, Z1), (*front_a, Z1),
                  (*b, CORNICE_BOTTOM), (*b, Z1), (*front_b, Z1)]
        faces += [tuple(i + n for n in f) for f in
                  ((0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5))]
    return mesh_from("Shell_Cornice", verts, faces, mat, col, zone)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("shell")
    zone = scene_helpers.make_zone_root("shell", col, cfg, "shell", parent=root)

    mat_floor = materials.get("paint.floor_light")
    mat_ceil = materials.get("paint.ceiling_white")
    mat_wall = materials.get("paint.wall_matte")

    # 地板：主房间 + 楼梯间凹位
    _mesh_box("Shell_Floor", [
        ((X0, Y0, Z0 - T), (X1, Y1, Z0)),
        ((RX0, RY0, Z0 - T), (RX1, RY1, Z0)),
    ], mat_floor, col, zone)

    # 天花（= 上层木地板底面），带楼梯口
    _mesh_box("Shell_Ceiling", _ceiling_boxes(), mat_ceil, col, zone)

    # 南半边跌级吊顶：板（z 2.45）+ 前缘竖面（到主天花）。参考图门上方那条白带即前缘。
    sy0, sy1 = seams.SOFFIT_Y
    _mesh_box("Shell_Soffit", [
        ((X0, sy0, seams.SOFFIT_Z), (X1, sy1, seams.SOFFIT_Z + T)),
        ((X0, sy1, seams.SOFFIT_Z), (X1, sy1 + 0.02, Z1)),
    ], mat_ceil, col, zone)

    # 北墙（+Y，书桌/书架那面）
    _mesh_box("Shell_Wall_North", [((X0, Y1, Z0), (X1, Y1 + T, Z1))], mat_wall, col, zone)
    # 南墙（-Y，只有 x≥0.40；x<0.40 是楼梯间）。墙在房间外侧（Y0-T..Y0）
    _mesh_box("Shell_Wall_South", [((RX1, Y0 - T, Z0), (X1, Y0, Z1))], mat_wall, col, zone)
    # 西墙（-X，带通走廊门洞）
    _mesh_box("Shell_Wall_West", _west_wall_boxes(), mat_wall, col, zone)
    # 东墙（+X）：南端到墙角的储物间门洞 + 北段通门厅的门洞。
    storage_y0, storage_y1 = seams.EAST_STORAGE_DOOR_Y
    storage_top = seams.EAST_STORAGE_DOOR_TOP_Z
    ey0, ey1 = seams.EAST_DOOR_Y
    ez1 = seams.EAST_DOOR_Z[1]
    _mesh_box("Shell_Wall_East", [
        ((X1, storage_y0, storage_top), (X1 + T, storage_y1, Z1)), # 储物间门洞上方过梁
        ((X1, storage_y1, Z0), (X1 + T, ey0, Z1)),                 # 两个洞口之间
        ((X1, ey0, ez1), (X1 + T, ey1, Z1)),               # 门厅门洞上方过梁
        ((X1, ey1, Z0), (X1 + T, Y1, Z1)),                 # 门厅洞口以北
    ], mat_wall, col, zone)

    mat_trim = materials.get("paint.joinery_eggshell")
    t, z = SKIRT_T, SKIRT_TOP
    south_door_x0 = min(x for x, _ in DOOR_PROFILE)
    south_door_x1 = max(x for x, _ in DOOR_PROFILE)
    east_casing = 0.06  # East_DoorArchitrave side casing in east_wall.py.
    storage_casing_end = storage_y1 + 0.045  # North edge of East_StorageDoorArchitrave.
    _mesh_box("Shell_Skirting", [
        ((X0, Y1 - t, Z0), (X1, Y1, z)),
        ((X0, WY1, Z0), (X0 + t, Y1 - t, z)),
        ((X1 - t, storage_casing_end, Z0), (X1, ey0 - east_casing, z)),
        ((X1 - t, ey1 + east_casing, Z0), (X1, Y1 - t, z)),
        ((RX1, Y0, Z0), (south_door_x0, Y0 + t, z)),
        ((south_door_x1, Y0, Z0), (X1, Y0 + t, z)),
    ], mat_trim, col, zone)
    _cornice(col, zone, mat_trim)

    # 楼梯间：后墙 + 东侧壁（洞口的另外两面）
    _mesh_box("Shell_StairBack", [((RX0, RY0, Z0), (RX1, RY0 + T, Z1))], mat_wall, col, zone)
    _mesh_box("Shell_StairSide", [((RX1, RY0, Z0), (RX1 + T, Y0, Z1))], mat_wall, col, zone)

    # 西墙走廊：开口后面不能是空洞（渲成纯黑会让边界变成参考图里没有的强边），
    # 补 1.2m 深的走廊短段：地面 + 两侧壁 + 尽头墙 + 顶
    oy0, oy1 = seams.WEST_OPENING_Y
    oz1 = seams.WEST_OPENING_Z[1]
    cx0 = X0 - 1.20
    _mesh_box("Shell_Corridor", [
        ((cx0, oy0, oz1), (X0, oy1, oz1 + T)),               # 顶
        ((cx0, oy0, Z0), (cx0 + T, oy1, oz1)),               # 尽头墙
        ((cx0, oy0, Z0), (X0, oy0 + T, oz1)),                # 南侧壁
        ((cx0, oy1 - T, Z0), (X0, oy1, oz1)),                # 北侧壁
    ], mat_wall, col, zone)
    _mesh_box("Shell_CorridorFloor", [((cx0, oy0, Z0 - T), (X0, oy1, Z0))], mat_floor, col, zone)

    return zone
