"""east_wall：窗（含米色卷帘）+ 窗下低矮带。

贴墙面 x = seams.EAST_WALL_X（+1.72），厚度向室内（-x）展开。
窗洞位置由参考图 ref_east_window 反推：y≈-0.9..0.15、z≈1.15..2.30。
east.sill_low_band 仍为 low confidence，这里只建窗台（不建暖气罩）。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

X = seams.EAST_WALL_X
WIN_Y = (-0.90, 0.15)
WIN_Z = (1.15, 2.30)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("east_wall")
    zone = scene_helpers.make_zone_root("east_wall", col, cfg, "east_wall", parent=root)

    mat_joinery = materials.get("paint.joinery_satin")
    mat_fabric = materials.get("fabric.curtain_beige")

    # 1) 窗：窗框（四周） + 卷帘（半掩，遮住上部 2/3）
    fy0, fy1 = WIN_Y
    fz0, fz1 = WIN_Z
    boxes("East_Window", [
        ((X - 0.05, fy0, fz0), (X, fy0 + 0.07, fz1)),                # 左框
        ((X - 0.05, fy1 - 0.07, fz0), (X, fy1, fz1)),                # 右框
        ((X - 0.05, fy0, fz1 - 0.07), (X, fy1, fz1)),                # 上框
        ((X - 0.05, fy0, fz0), (X, fy1, fz0 + 0.07)),                # 下框
    ], mat_joinery, col, zone)
    boxes("East_Blind", [
        ((X - 0.03, fy0 + 0.06, fz0 + 0.30), (X - 0.015, fy1 - 0.06, fz1 - 0.06)),
    ], mat_fabric, col, zone)

    # 2) 窗台：一条低矮横板（不建暖气罩，low confidence）
    boxes("East_SillBand", [
        ((X - 0.10, -0.70, 0.62), (X, 1.60, 0.70)),
    ], mat_joinery, col, zone)

    return zone
