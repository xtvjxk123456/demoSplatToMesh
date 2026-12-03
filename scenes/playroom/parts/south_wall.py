"""south_wall：主门 + 护墙板。

2026-12-03 A1 实测：门在 **-Y 墙** 的东段（x 0.47..1.20），原来错放在 +Y。
贴墙面 y = seams.SOUTH_WALL_Y（-1.70），厚度向室内（+y）展开。

  south.door_main          x[0.47,1.20] z[0,2.02]
  south.wainscot_panels    x[1.25,1.45] z[0,1.05]（门东侧的白色护墙板）
  south.wall_panels_black  估算值、low confidence → **不建**

注意：南墙只存在于 x≥0.40（x<0.40 是楼梯与楼梯间）。门西侧只剩 0.40..0.42，
宽度不足 5cm，不建板 —— 之前从 0.20 起建，结果穿进楼梯（bvh_audit 报 12 对面相交）。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

Y = seams.SOUTH_WALL_Y
T = 0.045

DOOR_X = (0.47, 1.20)
DOOR_Z = (0.0, 2.02)
WAINSCOT_X = (0.40, 1.45)
WAINSCOT_Z = (0.0, 1.05)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("south_wall")
    zone = scene_helpers.make_zone_root("south_wall", col, cfg, "south_wall", parent=root)

    mat_door = materials.get("paint.joinery_satin")
    mat_panel = materials.get("paint.joinery_eggshell")

    # 门：贴脸（architrave，凸出墙面）+ 内凹门板 + 线脚 + 把手
    # 2026-12-03 对照参考图：门洞 x 0.47..1.20、顶 2.02；贴脸宽 ~5.5cm、凸出 ~4.5cm；
    # 门口里是内凹门板，门板上有中横档/下横档/竖梃三道线脚，右侧有把手
    ax0, ax1, az1 = DOOR_X[0], DOOR_X[1], DOOR_Z[1]
    AW, AD, LEAF_T = 0.055, 0.045, 0.020
    ax0 = max(ax0 - AW, seams.STAIR_X1 + seams.WALL_T)   # 西侧贴脸不越过南墙垛
    boxes("South_DoorArchitrave", [
        ((ax0, Y, 0.0), (DOOR_X[0], Y + AD, az1 + AW)),          # 左贴脸
        ((DOOR_X[1], Y, 0.0), (DOOR_X[1] + AW, Y + AD, az1 + AW)),  # 右贴脸
        ((ax0, Y, az1), (DOOR_X[1] + AW, Y + AD, az1 + AW)),     # 上贴脸
    ], mat_door, col, zone)

    boxes("South_Door", [((DOOR_X[0], Y, 0.0), (DOOR_X[1], Y + LEAF_T, az1))], mat_door, col, zone)

    my = Y + LEAF_T
    boxes("South_DoorMoulding", [
        ((DOOR_X[0] + 0.06, my, 0.95), (DOOR_X[1] - 0.06, my + 0.008, 1.06)),
        ((DOOR_X[0] + 0.06, my, 0.18), (DOOR_X[1] - 0.06, my + 0.008, 0.22)),
        ((0.83, my, 0.22), (0.845, my + 0.008, 0.95)),
    ], mat_door, col, zone)

    mat_metal = materials.get("metal.hardware_satin")
    # 把手在 −X 侧（参考图：铰链在 +X，把手在 −X），杠杆朝 +X 伸
    boxes("South_DoorHandle", [
        ((DOOR_X[0] + 0.02, my, 0.865), (DOOR_X[0] + 0.13, my + 0.055, 0.895)),
        ((DOOR_X[0] + 0.02, my, 0.845), (DOOR_X[0] + 0.04, my + 0.015, 0.915)),
    ], mat_metal, col, zone)

    # 护墙板：门两侧的白色门板式分隔（厚度 0.025）；不足 5cm 的一侧不建
    panels = []
    for lo, hi in ((WAINSCOT_X[0], DOOR_X[0] - 0.05), (DOOR_X[1] + 0.05, WAINSCOT_X[1])):
        if hi - lo >= 0.05:
            panels.append(((lo, Y, WAINSCOT_Z[0]), (hi, Y + 0.025, WAINSCOT_Z[1])))
    boxes("South_Wainscot", panels, mat_panel, col, zone)

    return zone
