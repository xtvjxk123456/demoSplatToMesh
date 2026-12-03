"""north_wall：开放式书架 + 壁挂书桌（含显示器）+ 儿童多层架。

2026-12-03 A1 实测：这三件都在 **+Y 墙**（原来错放在 -Y）。
2026-12-03 二次实测修正（点云 0.1m 分桶 + 投影网格）：
  开放书架  x[-1.42, 0.00] y[1.35,1.70] z[0.05,2.42]   ← 原来裁到 -0.55，偏窄一半
  书桌      x[ 0.00, 1.12] y[1.15,1.70] 台面 z≈1.05      ← 原来按 0.75 建，偏低
  儿童层架  x[ 1.15, 1.60] y[1.45,1.70] z[0.25,1.20]     ← 原来是矮架不是高层板

贴纸（north.wall_decals）不建几何：属于贴图层面。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

Y = seams.NORTH_WALL_Y

BOOK_X = (-1.42, -0.45)    # 刻度图实测：宽 0.97m（之前误取到 0.00，宽了 45%）
BOOK_Y = (1.35, 1.70)
BOOK_Z = (0.05, 2.45)
# 2026-12-03 反投影实测（栈面 y=1.35，地面读数 z=-0.01 校验通过）：
#   下柜顶（门板上沿）z=0.79；上部隔板 z=1.13 / 1.56 / 1.91 / 2.28
# 参考图里下半部是带两扇门和竖向把手的封闭柜体，不是开放隔板
BOOK_CAB_Z = 0.79
BOOK_SHELF_Z = (1.13, 1.56, 1.91, 2.28)

DESK_X = (-0.40, 0.82)     # 刻度图实测：桌面从书架右边缘外侧开始
DESK_Y = (1.15, 1.70)
DESK_TOP = 0.94            # 2026-12-03 反投影实测台面前缘 0.90–0.95（旧值 0.99 偏高 5cm）
DESK_LEG_X = (-0.22, 0.53) # 两条前腿中心（反投影）
MON_X = (-0.20, 0.18)      # 显示器屏幕 x 范围

KID_X = (0.85, 1.27)       # 刻度图实测
KID_Y = (1.45, 1.70)
KID_Z = (0.50, 1.38)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("north_wall")
    zone = scene_helpers.make_zone_root("north_wall", col, cfg, "north_wall", parent=root)

    mat_joinery = materials.get("paint.joinery_satin")
    mat_desk = materials.get("wood.desk_top")
    mat_dark = materials.get("plastic.black_matte")
    mat_metal = materials.get("metal.hardware_satin")

    # 1) 书架：下柜（两扇门 + 竖向把手）+ 上部开放隔板
    x0, x1 = BOOK_X
    y0, y1 = BOOK_Y
    z0, z1 = BOOK_Z
    book = [
        ((x0, y0, z0), (x0 + 0.04, y1, z1)),                 # 左侧板
        ((x1 - 0.04, y0, z0), (x1, y1, z1)),                 # 右侧板
        ((x0, y0, z1 - 0.04), (x1, y1, z1)),                 # 顶板
        ((x0, y1 - 0.02, z0), (x1, y1, z1)),                 # 背板
        ((x0, y0, z0), (x1, y1, BOOK_CAB_Z)),                # 下柜柜体
    ]
    for zz in BOOK_SHELF_Z:
        book.append(((x0 + 0.04, y0, zz), (x1 - 0.04, y1 - 0.02, zz + 0.025)))
    boxes("North_Bookcase", book, mat_joinery, col, zone)

    # 下柜两扇门（向室内凸 2cm，中间留门缝）+ 竖向把手
    mid = (x0 + x1) / 2.0
    boxes("North_BookcaseDoors", [
        ((x0 + 0.02, y0 - 0.02, z0 + 0.03), (mid - 0.005, y0, BOOK_CAB_Z - 0.03)),
        ((mid + 0.005, y0 - 0.02, z0 + 0.03), (x1 - 0.02, y0, BOOK_CAB_Z - 0.03)),
    ], mat_joinery, col, zone)
    boxes("North_BookcaseHandles", [
        ((mid - 0.045, y0 - 0.05, 0.60), (mid - 0.025, y0 - 0.02, 0.72)),
        ((mid + 0.025, y0 - 0.05, 0.60), (mid + 0.045, y0 - 0.02, 0.72)),
    ], mat_metal, col, zone)

    # 2) 书桌：木台面 + 金属框（两条前腿 + 下部横杆）+ 显示器
    dx0, dx1 = DESK_X
    dy0, dy1 = DESK_Y
    LEG = 0.05
    boxes("North_Desk", [((dx0, dy0, DESK_TOP), (dx1, dy1, DESK_TOP + 0.04))], mat_desk, col, zone)

    legs = []
    for lx in DESK_LEG_X:
        legs.append(((lx - LEG / 2, dy0 + 0.03, 0.0), (lx + LEG / 2, dy0 + 0.03 + LEG, DESK_TOP)))
    legs.append(((DESK_LEG_X[0], dy0 + 0.04, 0.47), (DESK_LEG_X[1], dy0 + 0.06, 0.51)))
    boxes("North_DeskFrame", legs, mat_metal, col, zone)

    boxes("North_DeskDark", [
        ((MON_X[0], dy0 + 0.22, 1.10), (MON_X[1], dy0 + 0.30, 1.55)),     # 屏
    ], mat_dark, col, zone)
    boxes("North_DeskStand", [
        ((-0.012, dy0 + 0.25, DESK_TOP + 0.04), (0.012, dy0 + 0.29, 1.10)),
        ((-0.11, dy0 + 0.22, DESK_TOP + 0.04), (0.11, dy0 + 0.31, DESK_TOP + 0.07)),
    ], mat_dark, col, zone)

    # 3) 儿童多层架：5 层窄板 + 两侧板（矮架，顶到书桌高度）
    kx0, kx1 = KID_X
    ky0, ky1 = KID_Y
    kz0, kz1 = KID_Z
    kid = [
        ((kx0, ky0, kz0), (kx0 + 0.02, ky1, kz1)),
        ((kx1 - 0.02, ky0, kz0), (kx1, ky1, kz1)),
    ]
    for k in range(5):
        zz = kz0 + k * (kz1 - kz0) / 4.0
        kid.append(((kx0, ky0, min(zz, kz1 - 0.022)), (kx1, ky1, min(zz, kz1 - 0.022) + 0.022)))
    boxes("North_ShelvesKids", kid, mat_joinery, col, zone)

    return zone
