"""south_wall：壁挂书桌（含显示器支臂）+ 儿童漂浮层板 + 开放书架。

贴墙面 y = seams.SOUTH_WALL_Y（-1.70），厚度向室内（+y）展开。
坐标区间取自 inventory：
  书桌 x[-0.30,1.10] z[0.95,1.50]
  儿童层板 x[0.75,1.25] z[1.25,2.45]
  开放书架 x[-1.35,-0.15] z[0.10,2.45]
surface decals 不建几何（贴图层面），见 inventory。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

Y = seams.SOUTH_WALL_Y


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("south_wall")
    zone = scene_helpers.make_zone_root("south_wall", col, cfg, "south_wall", parent=root)

    mat_desk = materials.get("wood.desk_top")
    mat_joinery = materials.get("paint.joinery_satin")
    mat_dark = materials.get("plastic.black_matte")

    # 1) 壁挂书桌：台面 + 显示器支臂 + 屏幕
    boxes("South_Desk", [
        ((-0.30, Y, 1.12), (1.10, Y + 0.50, 1.16)),          # 台面
        ((0.30, Y + 0.06, 1.16), (0.38, Y + 0.12, 1.58)),    # 支臂立柱
        ((0.16, Y + 0.10, 1.34), (0.52, Y + 0.16, 1.62)),    # 屏幕（简化）
    ], mat_desk, col, zone)
    boxes("South_DeskDark", [((0.16, Y + 0.10, 1.34), (0.52, Y + 0.16, 1.62))], mat_dark, col, zone)

    # 2) 儿童漂浮层板：5 层窄板（板 + 薄挡边）
    shelves = []
    z = 1.28
    for _ in range(5):
        shelves.append(((0.78, Y, z), (1.26, Y + 0.16, z + 0.022)))
        z += 0.28
    boxes("South_ShelvesKids", shelves, mat_joinery, col, zone)

    # 3) 开放书架：柜体 + 4 层隔板
    book = [((-1.35, Y, 0.0), (-1.35 + 0.04, Y + 0.34, 2.40)),      # 左侧板
            ((-0.19, Y, 0.0), (-0.15, Y + 0.34, 2.40)),             # 右侧板
            ((-1.35, Y, 2.36), (-0.15, Y + 0.34, 2.40))]            # 顶板
    for k in range(1, 5):
        zz = 0.10 + k * 0.56
        book.append(((-1.35, Y, zz), (-0.15, Y + 0.34, zz + 0.025)))
    boxes("South_Bookcase", book, mat_joinery, col, zone)

    return zone
