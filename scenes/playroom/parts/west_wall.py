"""west_wall：封闭双门衣柜 + 悬挂婴儿车。

贴墙面 x = seams.WEST_WALL_X（-2.10），厚度向室内（+x）展开。
衣柜 y[-1.90,-0.35] z[0,2.40]；婴儿车 y[-1.21,0.19] z[0.35,1.01]（挂墙、离地）。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

X = seams.WEST_WALL_X


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("west_wall")
    zone = scene_helpers.make_zone_root("west_wall", col, cfg, "west_wall", parent=root)

    mat_joinery = materials.get("paint.joinery_satin")
    mat_metal = materials.get("metal.hardware_satin")
    mat_fabric = materials.get("fabric.stroller_grey")

    # 1) 衣柜：柜体 + 两扇门缝（用薄板表达门缝）
    boxes("West_Wardrobe", [
        ((X, -1.90, 0.0), (X + 0.60, -0.35, 2.40)),                 # 柜体
        ((X + 0.60, -1.90, 0.0), (X + 0.62, -1.13, 2.40)),           # 左门
        ((X + 0.60, -1.12, 0.0), (X + 0.62, -0.35, 2.40)),           # 右门
    ], mat_joinery, col, zone)
    # 竖向把手
    boxes("West_WardrobeHandles", [
        ((X + 0.62, -1.20, 1.05), (X + 0.645, -1.17, 1.45)),
        ((X + 0.62, -1.08, 1.05), (X + 0.645, -1.05, 1.45)),
    ], mat_metal, col, zone)

    # 2) 婴儿车（挂墙，简化体块 + 轮子）
    # 位置：衣柜南端 y=-0.35 以北，避免与柜体互相穿插（点云聚类把柜内也并进来过，bbox 已修正）
    boxes("West_Stroller", [
        ((X, -0.30, 0.55), (X + 0.26, 0.50, 0.95)),                  # 车体
        ((X + 0.02, -0.24, 0.78), (X + 0.24, -0.09, 0.95)),          # 车篷
        ((X + 0.04, -0.26, 0.35), (X + 0.20, -0.16, 0.45)),          # 后轮
        ((X + 0.04, 0.40, 0.35), (X + 0.20, 0.50, 0.45)),            # 前轮
    ], mat_fabric, col, zone)

    return zone
