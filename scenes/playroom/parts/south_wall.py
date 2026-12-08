"""south_wall：主门 + 护墙板。

2026-12-04 ref_south_desk 像素射线与 y=-1.67 求交，**并转到部件本地系**
（装配时 SCENE_ROOT 绕 Z 转 room_yaw_deg=-1.2°，世界系到本地系要反向转 +1.2°；
早期直接把世界系读数写进本地系，导致整套南门偏 -0.036m ≈ 12px，已修正）。
本地系实测：门扇 x 0.481..1.161、顶 1.981、斜切角 (0.586,1.981)->(0.487,1.879)，
底边 z=0.020。贴墙面 y = seams.SOUTH_WALL_Y（-1.69），门扇前脸 y=-1.67。
线脚上沿 z=0.775..0.785、下沿 z=0.224..0.234，锁档 z=0.907..0.937。

参考图里这扇门**没有凸出的门套**：门扇边缘直接贴墙面，门外侧没有可见的贴脸竖边。
2026-12-04 曾按「门套宽 0.067」建了 45mm 凸出的 +X 竖贴脸 + 上贴脸 + 斜切三角，
结果那条外缘在参考图里检测不到，单条边就贡献了 22~25px 误差，成为 south_wall 闸门
不过的主因（门扇本体的中位误差只有 1px）。现已删除，门扇直接落在墙上。

  south.wainscot_panels    x[1.25,1.45] z[0,1.05]（门东侧的白色护墙板）
  south.wall_panels_black  估算值、low confidence → **不建**

注意：南墙只存在于 x≥0.40（x<0.40 是楼梯与楼梯间）。门西侧只剩 0.40..0.445，
宽度不足 5cm，不建板 —— 之前从 0.20 起建，结果穿进楼梯（bvh_audit 报 12 对面相交）。
"""
import scene_helpers
from _detail import bevel, tubes
from _geom import boxes, mesh_from

import materials
import seams

Y = seams.SOUTH_WALL_Y
# 2026-12-04 ref_south_desk 像素射线与 y=-1.67 求交、转到本地系所得的门扇 x-z 轮廓。
DOOR_PROFILE = (
    (0.482, 0.020), (1.159, 0.020), (1.159, 1.981),
    (0.586, 1.981), (0.488, 1.879), (0.482, 1.872),
)
WAINSCOT_X = (0.40, 1.45)
WAINSCOT_Z = (0.0, 1.05)


def _prism(name, profile, front_y, mat, col, parent):
    verts = [(x, y, z) for y in (Y, front_y) for x, z in profile]
    count = len(profile)
    faces = [tuple(range(count)), tuple(reversed(range(count, 2 * count)))]
    for i in range(count):
        j = (i + 1) % count
        faces.append((j, i, i + count, j + count))
    return mesh_from(name, verts, faces, mat, col, parent)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("south_wall")
    zone = scene_helpers.make_zone_root("south_wall", col, cfg, "south_wall", parent=root)

    mat_door = materials.get("paint.joinery_satin")

    # 门扇厚 20 mm，从南墙面向室内凸出。
    my = -1.670
    _prism("South_Door", DOOR_PROFILE, my, mat_door, col, zone)

    # ref_south_desk 门扇外有浅边带。宽度来自局部 y=-1.67 的像素射线，
    # 与 2026-12-04 被撤掉的 45 mm 深凸套不同，边带只比墙面高 2 mm。
    casing_profile = ((0.416, 0.002), (1.201, 0.002), (1.201, 2.050),
                      (0.555, 2.050), (0.416, 1.907))
    inner_profile = ((0.482, 0.002), (1.159, 0.002), (1.159, 1.981),
                     (0.586, 1.981), (0.482, 1.872))
    verts, faces = [], []
    for i, j in ((1, 2), (2, 3), (3, 4), (4, 0)):
        strip = (casing_profile[i], casing_profile[j], inner_profile[j], inner_profile[i])
        start = len(verts)
        verts.extend((x, y, z) for y in (Y, Y + 0.002) for x, z in strip)
        faces.extend(tuple(start + v for v in face) for face in ((0, 3, 2, 1), (4, 5, 6, 7),
                     (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)))
    trim = mesh_from("South_DoorEdgeTrim", verts, faces, mat_door, col, zone)
    bevel(trim, 0.0008)

    # 同组实测线脚，框宽 10 mm，凸出门扇前脸 8 mm。
    moulding_y = -1.662
    moulding = boxes("South_DoorMoulding", [
        ((0.592, my, 0.775), (1.147, moulding_y, 0.785)),
        ((0.592, my, 0.224), (1.147, moulding_y, 0.234)),
        ((0.592, my, 0.234), (0.602, moulding_y, 0.775)),
        ((0.863, my, 0.234), (0.873, moulding_y, 0.775)),
        ((1.137, my, 0.234), (1.147, moulding_y, 0.775)),
    ], mat_door, col, zone)

    bevel(moulding, 0.0018)

    # z≈0.92 的横向高光对应锁档，凸出门扇前脸 3 mm。
    boxes("South_DoorLockRail", [
        ((0.495, my, 0.907), (1.159, -1.667, 0.937)),
    ], mat_door, col, zone)

    mat_metal = materials.get("metal.hardware_satin")
    # ref_south_desk：杠杆、底座与独立锁芯。前后尺寸按可见轮廓近似。
    hx, hz = 0.540, 0.920
    tubes("South_DoorHandle", [
        ([(hx, my, hz), (hx, my + .011, hz)], .023),
        ([(hx, my + .010, hz), (hx, my + .039, hz), (hx + .015, my + .050, hz - .004),
          (hx + .075, my + .052, hz - .008), (hx + .107, my + .045, hz - .013)], .009),
        ([(hx, my, .861), (hx, my + .009, .861)], .020),
    ], mat_metal, col, zone, sides=16)
    # 上、下两枚铰链由原图可见，中心 z=1.811 / 0.261。
    tubes("South_DoorHinges", [
        ([(1.162, my, z - .035), (1.162, my, z + .035)], .0065)
        for z in (0.261, 1.811)
    ], mat_metal, col, zone, sides=12)

    # 护墙板：**不建**。参考图门两侧是黄墙（门东侧 1.25..1.45 也是墙），
    # 白色护墙板只在楼梯下方，那是 stairs 的裙板。之前在这里建了一块 0.2m 宽的白板，
    # 叠图上看起来像「门左下方多出一个矩形」。
    _ = (WAINSCOT_X, WAINSCOT_Z)

    return zone
