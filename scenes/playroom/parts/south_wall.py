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

    # 门：门板 + 门框（门框略宽于门板，贴墙向室内凸出）。门框西边不能越过南墙的墙垛
    fx0 = max(DOOR_X[0] - 0.05, seams.STAIR_X1 + seams.WALL_T)
    boxes("South_Door", [
        ((DOOR_X[0], Y, DOOR_Z[0]), (DOOR_X[1], Y + T, DOOR_Z[1])),
        ((fx0, Y + T, 0.0), (DOOR_X[1] + 0.05, Y + T + 0.015, DOOR_Z[1] + 0.05)),
    ], mat_door, col, zone)

    # 护墙板：门两侧的白色门板式分隔（厚度 0.025）；不足 5cm 的一侧不建
    panels = []
    for lo, hi in ((WAINSCOT_X[0], DOOR_X[0] - 0.05), (DOOR_X[1] + 0.05, WAINSCOT_X[1])):
        if hi - lo >= 0.05:
            panels.append(((lo, Y, WAINSCOT_Z[0]), (hi, Y + 0.025, WAINSCOT_Z[1])))
    boxes("South_Wainscot", panels, mat_panel, col, zone)

    return zone
