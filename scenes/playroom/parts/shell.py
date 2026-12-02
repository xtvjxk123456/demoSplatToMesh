"""shell：地板、天花（上层木地板底面，带楼梯口）、四面墙。

几何全部由 seams.py 的平面常量与 room 范围推导，避免和接缝各写一份。
四壁做成 0.06m 厚的盒体（而不是单面片）：BVH 审计与阴影需要实体厚度。

尺寸来源：
  x ∈ [-2.16, 1.76]、y ∈ [-1.70, 1.72]、z ∈ [0, 2.714]
  楼梯口默认 [-0.30, 0.90] × [0.85, 1.72]（按 ref_north_stairs 里楼梯没入天花的
  位置估的，P2-F 拼上 stairs 后用 seam s.stair_opening 复核并可调）
"""
import bmesh
import bpy

import materials
import scene_helpers
import seams

X0, X1 = -2.16, 1.76
Y0, Y1 = seams.SOUTH_WALL_Y, seams.NORTH_WALL_Y
Z0, Z1 = seams.FLOOR_Z, seams.CEILING_Z
WALL_T = 0.06

# 楼梯口（米制）：楼梯向西升高，顶端没入天花，因此洞口在西端
# 依据：点云北侧带 z p90 从 x=-1.7 的 2.60m 单调降到 x=+1.5 的 0.68m
STAIR_HOLE_X = (X0, -1.20)
STAIR_HOLE_Y = (0.75, Y1)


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
    """天花板带楼梯口：把整块板按洞口拆成 4 块（西 / 东 / 南，北侧无剩余）。"""
    hx0, hx1 = STAIR_HOLE_X
    hy0, hy1 = STAIR_HOLE_Y
    boxes = [
        ((X0, Y0, Z1), (hx0, Y1, Z1 + WALL_T)),          # 洞口以西整条
        ((hx1, Y0, Z1), (X1, Y1, Z1 + WALL_T)),          # 洞口以东整条
        ((hx0, Y0, Z1), (hx1, hy0, Z1 + WALL_T)),        # 洞口以南
    ]
    if hy1 < Y1:
        boxes.append(((hx0, hy1, Z1), (hx1, Y1, Z1 + WALL_T)))  # 洞口以北
    return boxes


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("shell")
    zone = scene_helpers.make_zone_root("shell", col, cfg, "shell", parent=root)

    mat_floor = materials.get("paint.floor_light")
    mat_ceil = materials.get("paint.ceiling_wood")
    mat_wall = materials.get("paint.wall_matte")

    # shell.floor：地板
    _mesh_box("Shell_Floor", [((X0, Y0, Z0 - WALL_T), (X1, Y1, Z0))], mat_floor, col, zone)

    # shell.ceiling_upper_floor：上层木地板底面，留楼梯口
    _mesh_box("Shell_Ceiling", _ceiling_boxes(), mat_ceil, col, zone)

    # shell.wall_*：四面墙（内表面落在 seams 的平面上，盒体向外加厚）
    _mesh_box("Shell_Wall_South", [((X0, Y0 - WALL_T, Z0), (X1, Y0, Z1))], mat_wall, col, zone)
    _mesh_box("Shell_Wall_North", [((X0, Y1, Z0), (X1, Y1 + WALL_T, Z1))], mat_wall, col, zone)
    _mesh_box("Shell_Wall_West", [((X0 - WALL_T, Y0, Z0), (X0, Y1, Z1))], mat_wall, col, zone)
    _mesh_box("Shell_Wall_East", [((X1, Y0, Z0), (X1 + WALL_T, Y1, Z1))], mat_wall, col, zone)

    return zone
