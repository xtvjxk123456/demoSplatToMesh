"""south_wall：主门 + 护墙板。

2026-12-03 A1 实测：门在 **-Y 墙** 的东段（x 0.75..1.50），原来错放在 +Y。
贴墙面 y = seams.SOUTH_WALL_Y（-1.70），厚度向室内（+y）展开。

  south.door_main          x[0.75,1.50] z[0,2.05]
  south.wainscot_panels    x[0.45,1.70] z[0,1.05]（门两侧的白色护墙板）
  south.wall_panels_black  估算值、low confidence → **不建**

注意：x<0.45 段没有南墙（那里是楼梯与楼梯间），所以护墙板从 x=0.45 起。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

Y = seams.SOUTH_WALL_Y
T = 0.045

DOOR_X = (0.47, 1.20)
DOOR_Z = (0.0, 2.02)
WAINSCOT_X = (0.20, 1.45)
WAINSCOT_Z = (0.0, 1.05)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("south_wall")
    zone = scene_helpers.make_zone_root("south_wall", col, cfg, "south_wall", parent=root)

    mat_door = materials.get("paint.joinery_satin")
    mat_panel = materials.get("paint.joinery_eggshell")

    # 门：门板 + 门框（门框略宽于门板，贴墙向室内凸出）
    boxes("South_Door", [
        ((DOOR_X[0], Y, DOOR_Z[0]), (DOOR_X[1], Y + T, DOOR_Z[1])),
        ((DOOR_X[0] - 0.05, Y + T, 0.0), (DOOR_X[1] + 0.05, Y + T + 0.015, DOOR_Z[1] + 0.05)),
    ], mat_door, col, zone)

    # 护墙板：门两侧的白色门板式分隔（厚度 0.025）
    panels = [
        ((WAINSCOT_X[0], Y, WAINSCOT_Z[0]), (DOOR_X[0] - 0.05, Y + 0.025, WAINSCOT_Z[1])),  # 门西侧
        ((DOOR_X[1] + 0.05, Y, WAINSCOT_Z[0]), (WAINSCOT_X[1], Y + 0.025, WAINSCOT_Z[1])),  # 门东侧
    ]
    boxes("South_Wainscot", panels, mat_panel, col, zone)

    return zone
