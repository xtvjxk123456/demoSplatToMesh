"""west_wall：封闭双门衣柜 + 婴儿车。

2026-12-03 A1 实测：衣柜在 **-X 墙北段** y[0.35,1.60]（原 bbox 的 y 是反的），
婴儿车在 y[-0.95,-0.10]（原值基本正确，仅微调）。
贴墙面 x = seams.WEST_WALL_X（-2.10），厚度向室内（+x）展开。

  west.wardrobe_closed  x[-2.10,-1.42] y[0.35,1.60] z[0,2.45]
  west.stroller         x[-2.10,-1.55] y[-0.95,-0.10] z[0.10,1.05]

西墙南段 y[-1.70,-1.30] 是通走廊的门洞，由 shell 开洞，本 part 不建。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

X = seams.WEST_WALL_X

WARD_Y = (0.35, 1.70)   # 与北墙之间不留缝（衣柜填满西北角）
WARD_Z = (0.0, 2.45)
WARD_D = 0.757         # 进深（贴墙 → 室内）。墙位改到 -2.177 后，前脸仍落在实测的 -1.42

STROLLER_Y = (-0.95, -0.10)
STROLLER_Z = (0.10, 1.05)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("west_wall")
    zone = scene_helpers.make_zone_root("west_wall", col, cfg, "west_wall", parent=root)

    mat_joinery = materials.get("paint.joinery_satin")
    mat_metal = materials.get("metal.hardware_satin")
    mat_fabric = materials.get("fabric.stroller_grey")

    # 1) 衣柜：柜体 + 两扇门（薄板表达门缝）+ 竖向把手
    y0, y1 = WARD_Y
    z0, z1 = WARD_Z
    xf = X + WARD_D
    mid = (y0 + y1) / 2.0
    boxes("West_Wardrobe", [
        ((X, y0, z0), (xf - 0.02, y1, z1)),              # 柜体
        ((xf - 0.02, y0, z0), (xf, mid - 0.005, z1)),    # 左门
        ((xf - 0.02, mid + 0.005, z0), (xf, y1, z1)),    # 右门
    ], mat_joinery, col, zone)
    boxes("West_WardrobeHandles", [
        ((xf, mid - 0.05, 1.05), (xf + 0.02, mid - 0.02, 1.45)),
        ((xf, mid + 0.02, 1.05), (xf + 0.02, mid + 0.05, 1.45)),
    ], mat_metal, col, zone)

    # 2) 婴儿车（挂墙，简化体块 + 轮子）
    sy0, sy1 = STROLLER_Y
    sz0, sz1 = STROLLER_Z
    boxes("West_Stroller", [
        ((X, sy0 + 0.10, sz0 + 0.45), (X + 0.30, sy1 - 0.05, sz1)),        # 车体
        ((X + 0.02, sy0 + 0.15, sz0 + 0.70), (X + 0.28, sy0 + 0.45, sz1)),  # 车篷
        ((X + 0.04, sy0 + 0.12, sz0), (X + 0.22, sy0 + 0.22, sz0 + 0.16)),  # 后轮
        ((X + 0.04, sy1 - 0.22, sz0), (X + 0.22, sy1 - 0.12, sz0 + 0.16)),  # 前轮
    ], mat_fabric, col, zone)

    return zone
