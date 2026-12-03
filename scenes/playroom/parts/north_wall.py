"""north_wall：开放式书架 + 壁挂书桌（含显示器）+ 儿童多层架。

2026-12-03 A1 实测：这三件都在 **+Y 墙**（原来错放在 -Y）。
贴墙面 y = seams.NORTH_WALL_Y（+1.72），厚度向室内（-y）展开；bbox 取自
inventory 的 measured 值：

  开放书架  x[-1.50,-0.55] y[1.35,1.70] z[0.05,2.42]
  书桌      x[ 0.00, 1.10] y[1.10,1.70] z[0.72,0.76]（桌面）+ 显示器到 1.30
  儿童层架  x[ 1.15, 1.55] y[1.40,1.70] z[0.90,1.80]

贴纸（north.wall_decals）不建几何：属于贴图层面。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

Y = seams.NORTH_WALL_Y

BOOK_X = (-1.40, -0.55)   # 左端让开衣柜门面（衣柜进深到 x=-1.42），避免角部互相穿插
BOOK_Y = (1.35, 1.70)
BOOK_Z = (0.05, 2.42)

DESK_X = (0.00, 1.10)
DESK_Y = (1.10, 1.70)
DESK_TOP = 0.75

KID_X = (1.15, 1.55)
KID_Y = (1.40, 1.70)
KID_Z = (0.90, 1.80)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("north_wall")
    zone = scene_helpers.make_zone_root("north_wall", col, cfg, "north_wall", parent=root)

    mat_joinery = materials.get("paint.joinery_satin")
    mat_desk = materials.get("wood.desk_top")
    mat_dark = materials.get("plastic.black_matte")

    # 1) 开放书架：两侧板 + 顶板 + 背板 + 4 层隔板
    x0, x1 = BOOK_X
    y0, y1 = BOOK_Y
    z0, z1 = BOOK_Z
    book = [
        ((x0, y0, z0), (x0 + 0.04, y1, z1)),                 # 左侧板
        ((x1 - 0.04, y0, z0), (x1, y1, z1)),                 # 右侧板
        ((x0, y0, z1 - 0.04), (x1, y1, z1)),                 # 顶板
        ((x0, y1 - 0.02, z0), (x1, y1, z1)),                 # 背板
        ((x0, y0, z0), (x1, y1, z0 + 0.04)),                 # 底板
    ]
    for k in range(1, 5):
        zz = z0 + 0.04 + k * (z1 - z0 - 0.08) / 5.0
        book.append(((x0 + 0.04, y0, zz), (x1 - 0.04, y1 - 0.02, zz + 0.025)))
    boxes("North_Bookcase", book, mat_joinery, col, zone)

    # 2) 壁挂书桌：台面 + 前挡板 + 显示器（支架 + 屏）
    dx0, dx1 = DESK_X
    dy0, dy1 = DESK_Y
    desk = [
        ((dx0, dy0, DESK_TOP), (dx1, dy1, DESK_TOP + 0.04)),          # 台面
        ((dx0, dy0, 0.62), (dx1, dy0 + 0.02, DESK_TOP)),              # 前挡板
        ((0.36, dy0 + 0.16, DESK_TOP + 0.04), (0.44, dy0 + 0.24, 0.98)),   # 支臂
    ]
    boxes("North_Desk", desk, mat_desk, col, zone)
    boxes("North_DeskDark", [
        ((0.30, dy0 + 0.20, 1.02), (0.86, dy0 + 0.26, 1.42)),         # 屏幕
    ], mat_dark, col, zone)

    # 3) 儿童多层架：4 层窄板 + 两侧板
    kx0, kx1 = KID_X
    ky0, ky1 = KID_Y
    kz0, kz1 = KID_Z
    kid = [
        ((kx0, ky0, kz0), (kx0 + 0.02, ky1, kz1)),
        ((kx1 - 0.02, ky0, kz0), (kx1, ky1, kz1)),
    ]
    for k in range(4):
        zz = kz0 + k * (kz1 - kz0) / 4.0
        kid.append(((kx0, ky0, zz), (kx1, ky1, zz + 0.022)))
    boxes("North_ShelvesKids", kid, mat_joinery, col, zone)

    return zone
