"""north_wall：开放式书架 + 壁挂书桌（含显示器）+ 儿童多层架。

2026-12-03 A1 实测：这三件都在 **+Y 墙**（原来错放在 -Y）。
2026-12-03 二次实测修正（点云 0.1m 分桶 + 投影网格）：
  开放书架  x[-1.42, 0.00] y[1.35,1.70] z[0.05,2.42]   ← 原来裁到 -0.55，偏窄一半
  书桌      x[ 0.00, 1.12] y[1.15,1.70] 台面 z≈1.05      ← 原来按 0.75 建，偏低
  儿童层架  x[ 1.15, 1.60] y[1.45,1.70] z[0.25,1.20]     ← 原来是矮架不是高层板

贴纸（north.wall_decals）不建几何：属于贴图层面。
"""
import math

from mathutils import Matrix

import scene_helpers
from _geom import boxes

import materials
import seams

Y = seams.NORTH_WALL_Y

BOOK_X = (-1.41, -0.37)    # 2026-12-03 梯度检测实测：左 -1.406 / 右 -0.367（旧右边界 -0.45 窄了 8.3cm）
BOOK_Y = (1.48, 1.70)      # 2026-12-03: 前脸实测 y=1.48（旧 1.35 深了 13cm，导致投影位移和底部对不上）
BOOK_Z = (0.00, 2.45)      # 2026-12-03: 柜体落在地板上（旧值 0.05 让整个书架悬空 5cm，底部透出墙裙）
# 下柜顶取前次反投影。四块中间层板分出五个开放格。
BOOK_CAB_Z = 0.87
# 层板前缘下沿的房间局部 (y, z)，拟合 ref_overview_se / wardrobe_oblique 同名边，
# 取毫米精度。原图采样点与残差见 work/north_bookcase_courses.json。
BOOK_SHELF_NOSES = ((1.443, 1.174), (1.447, 1.482), (1.439, 1.792), (1.454, 2.106))

DESK_X = (-0.37, 0.82)     # 左端顶住书架右边缘（实测 -0.367）
DESK_Y = (1.15, 1.70)
DESK_TOP = 1.12            # 4x local overlay: reference top edge py~517 -> z~1.16 (standing desk); slab 1.12..1.16
DESK_LEG_X = (-0.22, 0.53) # 两条前腿中心（反投影）

KID_X = (0.88, 1.60)       # 2026-12-03 深度实测：前脸 y=1.57，右边界约 x=1.60（旧 0.85..1.27 窄且深了 12cm）
KID_Y = (1.57, 1.70)
KID_Z = (0.31, 1.24)       # 2026-12-03 边缘检测：顶板 py469 -> z=1.24，底边 py~672 -> z=0.31（上面那 16cm 是竖着的书，不是柜体）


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
        ((x0, y0 + 0.02, z0), (x1, y1, 0.03)),               # 内凹底座（2cm，产生参考图里那道软阴影）
        ((x0, y0, 0.03), (x1, y1, BOOK_CAB_Z)),              # 下柜柜体
    ]
    for front_y, zz in BOOK_SHELF_NOSES:
        book.append(((x0 + 0.04, front_y, zz), (x1 - 0.04, y1 - 0.02, zz + 0.025)))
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

    # 书：每层一排（按颜色分组，一组一个对象）。固定种子，重跑结果一致。
    import random
    rng = random.Random(7)
    palette = ["toy.red", "toy.blue", "toy.green", "toy.yellow", "toy.orange", "toy.purple", "toy.pink"]
    by_color = {}
    for _, zz in BOOK_SHELF_NOSES:
        bx = x0 + 0.05
        while bx < x1 - 0.07:
            w = rng.uniform(0.02, 0.045)
            h = rng.uniform(0.14, 0.23)
            nm = rng.choice(palette)
            by_color.setdefault(nm, []).append(
                ((bx, y0 + 0.02, zz + 0.025), (bx + w, y0 + 0.20, zz + 0.025 + h)))
            bx += w + 0.004
    for nm, bl in by_color.items():
        boxes("North_BookcaseBooks", bl, materials.get(nm), col, zone)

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

    # 显示器：屏幕斜对房间（参考图能看到它的左侧面），绕 Z 转 −25°；
    # 直对墙时投影出来是方脸，而照片里又窄又高
    mw, mh, mt = 0.42, 0.55, 0.028
    mon = boxes("North_DeskDark", [((-mw / 2, -mt / 2, -mh / 2), (mw / 2, mt / 2, mh / 2))],
                mat_dark, col, zone)
    mon.matrix_basis = (Matrix.Translation((0.0, dy0 + 0.30, 1.36))
                        @ Matrix.Rotation(math.radians(-25.0), 4, "Z"))
    boxes("North_DeskStand", [
        ((-0.015, dy0 + 0.26, DESK_TOP + 0.04), (0.015, dy0 + 0.29, 1.09)),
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

    # 层架上的书（和书架同一套写法，单独种子）
    rng2 = random.Random(11)
    by_color2 = {}
    for k in range(4):
        zz = kz0 + k * (kz1 - kz0) / 4.0 + 0.022
        bx = kx0 + 0.03
        while bx < kx1 - 0.05:
            w = rng2.uniform(0.015, 0.030)
            h = rng2.uniform(0.12, 0.18)
            nm = rng2.choice(palette)
            by_color2.setdefault(nm, []).append(
                ((bx, ky0 + 0.02, zz), (bx + w, ky0 + 0.10, zz + h)))
            bx += w + 0.003
    for nm, bl in by_color2.items():
        boxes("North_ShelvesKidsBooks", bl, materials.get(nm), col, zone)

    return zone
