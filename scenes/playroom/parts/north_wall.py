"""north_wall：开放式书架 + 壁挂书桌（含显示器）+ 儿童多层架。

2026-12-03 A1 实测：这三件都在 **+Y 墙**（原来错放在 -Y）。
2026-12-03 二次实测修正（点云 0.1m 分桶 + 投影网格）：
  开放书架  x[-1.42, 0.00] y[1.35,1.70] z[0.05,2.42]   ← 原来裁到 -0.55，偏窄一半
  书桌      x[ 0.00, 1.12] y[1.15,1.70] 台面 z≈1.05      ← 原来按 0.75 建，偏低
  儿童层架  x[ 1.15, 1.60] y[1.45,1.70] z[0.25,1.20]     ← 原来是矮架不是高层板

贴纸（north.wall_decals）不建几何：属于贴图层面。
"""
import json
from pathlib import Path

from mathutils import Matrix

import scene_helpers
from _detail import bevel, pbr, rounded_boxes
from _geom import boxes
from _kid_shelf import build_kid_shelf
from _main_bookcase import build_main_books
from _desk_cables import build_desk_cables
from _desk_top import build_desk_top

import materials
import seams

Y = seams.NORTH_WALL_Y

BOOK_Z = (0.00, 2.45)      # 2026-12-03: 柜体落在地板上（旧值 0.05 让整个书架悬空 5cm，底部透出墙裙）
# 下柜顶取前次反投影。四块中间层板分出五个开放格。
BOOK_CAB_Z = 0.87
# 层板前缘下沿的房间局部 (y, z)，拟合 ref_overview_se / wardrobe_oblique 同名边，
# 取毫米精度。原图采样点与残差见 work/north_bookcase_courses.json。
BOOK_SHELF_NOSES = ((1.443, 1.174), (1.447, 1.482), (1.439, 1.792), (1.454, 2.106))

DESK_X = (-0.37, 0.82)     # 左端顶住书架右边缘（实测 -0.367）
DESK_Y = (1.202, 1.70)     # 右前角双视图三角化，见 work/desk_detail_landmarks.json。
DESK_TOP = 1.064          # 正面下缘三视图复核；圆角台面顶 1.091 m，与键盘前沿一致。
DESK_THICKNESS = 0.027
# 横梁端点三角化与立柱深度样本，见 work/desk_support_landmarks.json。
DESK_LEG_X = (-0.172, 0.581)
DESK_LEG_Y = (1.574, 1.651)

def build(root, cfg):
    col = scene_helpers.get_or_create_collection("north_wall")
    zone = scene_helpers.make_zone_root("north_wall", col, cfg, "north_wall", parent=root)

    mat_joinery = materials.get("paint.joinery_satin")
    mat_desk = pbr("wood.north_desk", "wood", 0.10)
    mat_dark = materials.get("plastic.black_matte")
    mat_metal = materials.get("metal.hardware_satin")

    # 1) 书架：下柜（两扇门 + 竖向把手）+ 上部开放隔板
    layout_path = Path(__file__).resolve().parents[1] / "work/main_bookcase.json"
    layout = json.loads(layout_path.read_text(encoding="utf8"))
    x0, x1 = layout["x_bounds"]
    y0, y1 = layout["front_y"], 1.70
    left_thickness, right_thickness = layout["side_thickness_m"]
    z0, z1 = BOOK_Z
    book = [
        ((x0, y0, z0), (x0 + left_thickness, y1, z1)),                 # 左侧板
        ((x1 - right_thickness, y0, z0), (x1, y1, z1)),                 # 右侧板
        ((x0, y0, z1 - 0.04), (x1, y1, z1)),                 # 顶板
        ((x0, y1 - 0.02, z0), (x1, y1, z1)),                 # 背板
        ((x0, y0 + 0.02, z0), (x1, y1, 0.03)),               # 内凹底座（2cm，产生参考图里那道软阴影）
        ((x0, y0, 0.03), (x1, y1, BOOK_CAB_Z)),              # 下柜柜体
    ]
    for front_y, zz in BOOK_SHELF_NOSES:
        book.append(((x0 + left_thickness, front_y, zz), (x1 - right_thickness, y1 - 0.02, zz + 0.025)))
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

    build_main_books(col, zone, layout)

    # 2) 书桌：木台面 + 金属框（两条前腿 + 下部横杆）+ 显示器
    dx0, dx1 = DESK_X
    dy0, dy1 = DESK_Y
    top_surface = DESK_TOP + DESK_THICKNESS
    # 参考图可见圆边。保留台面外接尺寸和原落点。
    rounded_boxes("North_Desk", [((dx0, dy0, DESK_TOP), (dx1, dy1, top_surface))],
                  mat_desk, col, zone, 0.008, grain=0)

    # 立柱靠墙，脚沿进深伸向房间。横梁的前上缘约 y=1.614, z=.472 m。
    near, far = DESK_LEG_Y
    frame = []
    for lx, foot_front in zip(DESK_LEG_X, (1.219, 1.247)):
        frame.extend([
            ((lx - .034, foot_front, 0.0), (lx + .034, 1.675, .026)),
            ((lx - .028, near, .026), (lx + .028, far, .710)),
            ((lx - .023, near + .004, .710), (lx + .023, far - .004, DESK_TOP)),
        ])
    steel = scene_helpers.make_pbr_material("desk.frame.gray", (.20, .19, .17),
                                            roughness=.39, metallic=.66)
    bevel(boxes("North_DeskFrame", frame, steel, col, zone), .004)
    beam = boxes("North_DeskCrossbar", [((-0.144, 1.614, .435), (.553, 1.665, .472))],
                 mat_metal, col, zone)
    bevel(beam, .003)
    # 三个近景都能看见横梁后方的深棕板。背面和遮挡部分用薄软边板近似。
    panel_mat = scene_helpers.make_pbr_material("desk.panel.brown", (.14, .061, .031), roughness=.75)
    rounded_boxes("North_DeskBackPanel", [((-.258, 1.669, .021), (.620, 1.698, .614))],
                  panel_mat, col, zone, .012)

    build_desk_top(col, zone, top_surface, mat_dark)

    # 键盘前沿中点和宽度来自三个同机位地标；键盘后缘有遮挡，进深取近似。
    keyboard_pose = Matrix.Translation((0.278, 1.482, top_surface)) @ Matrix.Rotation(0.087, 4, "Z")
    keyboard = rounded_boxes("North_DeskKeyboard",
                             [((-0.209, 0.0, 0.0), (0.209, 0.112, 0.012))],
                             mat_dark, col, zone, 0.006)
    keyboard.matrix_basis = keyboard_pose
    keycaps = []
    for row in range(5):
        for column in range(17):
            x = -0.185 + 0.022 * column
            y = 0.020 + 0.016 * row
            keycaps.append(((x, y, 0.012), (x + 0.016, y + 0.013, 0.015)))
    keys = boxes("North_DeskKeycaps", keycaps, materials.get("toy.grey"), col, zone)
    keys.matrix_basis = keyboard_pose
    rounded_boxes("North_DeskMouse", [((0.299, 1.431, top_surface), (0.389, 1.482, top_surface + 0.023))],
                  mat_dark, col, zone, 0.021)

    build_desk_cables(col, zone)

    build_kid_shelf(col, zone, cfg, mat_joinery)

    return zone
