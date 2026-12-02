"""north_wall：主门 + 门左侧护墙板。

坐标取自 seams.NORTH_WALL_Y（内表面 y=+1.72）与 inventory 的 bbox；
门在东端（参考图 ref_north_door 中门在画面右侧，门轴靠东）。
north.wall_panels_black 仍是 low confidence，这里**不建**。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

Y = seams.NORTH_WALL_Y
T = 0.045          # 门与护墙板厚度（向室内凸出）
DOOR_X = (0.80, 1.62)
DOOR_Z = (0.0, 2.02)
WAINSCOT_X = (-1.20, 0.70)
WAINSCOT_Z = (0.0, 1.00)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("north_wall")
    zone = scene_helpers.make_zone_root("north_wall", col, cfg, "north_wall", parent=root)

    mat_door = materials.get("paint.joinery_satin")
    mat_panel = materials.get("paint.joinery_eggshell")

    # 门：门板 + 门框（门框略宽于门板，贴墙）
    boxes("North_Door", [
        ((DOOR_X[0], Y - T, DOOR_Z[0]), (DOOR_X[1], Y, DOOR_Z[1])),
        ((DOOR_X[0] - 0.05, Y - T - 0.015, 0.0), (DOOR_X[1] + 0.05, Y - T, DOOR_Z[1] + 0.05)),
    ], mat_door, col, zone)

    # 护墙板：楼梯下方的门板式白色分隔
    boxes("North_Wainscot", [
        ((WAINSCOT_X[0], Y - 0.025, WAINSCOT_Z[0]), (WAINSCOT_X[1], Y, WAINSCOT_Z[1])),
    ], mat_panel, col, zone)

    return zone
