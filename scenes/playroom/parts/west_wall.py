"""west_wall：封闭双门衣柜 + 婴儿车。

2026-12-03 A1 实测：衣柜在 **-X 墙北段** y[0.35,1.60]（原 bbox 的 y 是反的）。
2026-12-04 婴儿车重测（`tools/fit_object.py` + `segment_objects.py`，Splat 深度点云，
`ref_west_corner` 与 `ref_overview_se` 两机位 3D 盒差 ≈5cm，见 `work/measure_stroller.json`）：

  世界 AABB  x[-2.073,-1.484] y[-0.765,+0.039] z[0.058,0.997]
  本地 AABB  x[-2.073,-1.468] y[-0.808,+0.008]（世界 → 本地 = Rz(+1.2°)）

旧的「贴墙灰盒」只有 0.31m 进深，实测是 **0.59m 深**的童车——`structure_check` 里它的剪影
落在空墙上（参考图该处梯度 3–5），就是进深错的表现。深度有 ±7cm 系统偏差，别追 2cm 级。

贴墙面 x = seams.WEST_WALL_X（-2.177），厚度向室内（+x）展开。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

X = seams.WEST_WALL_X

WARD_Y = (0.35, 1.70)   # 与北墙之间不留缝（衣柜填满西北角）
WARD_Z = (0.0, 2.45)
WARD_D = 0.757         # 进深（贴墙 → 室内）。墙位改到 -2.177 后，前脸仍落在实测的 -1.42

# 婴儿车（本地系，实测 0.59 x 0.81 x 0.94 m）
STROLLER_X = (-2.073, -1.468)
STROLLER_Y = (-0.808, 0.008)
STROLLER_Z = (0.0, 1.00)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("west_wall")
    zone = scene_helpers.make_zone_root("west_wall", col, cfg, "west_wall", parent=root)

    mat_joinery = materials.get("paint.joinery_satin")
    mat_metal = materials.get("metal.hardware_satin")
    mat_navy = materials.get("fabric.stroller_navy")
    mat_blue = materials.get("fabric.stroller_blue")
    mat_canopy = materials.get("fabric.stroller_canopy")
    mat_rubber = materials.get("plastic.black_matte")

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

    # 2) 婴儿车：四个轮 + 底架 + 车身 + 遮阳篷 + 推把
    # 朝向按 ref_west_corner：推把在南端（-y），篷在北端，车身朝房间。
    x0, x1 = STROLLER_X
    y0, y1 = STROLLER_Y
    _, ztop = STROLLER_Z

    wheels = [
        ((x0, y0 + 0.03, 0.00), (x0 + 0.07, y0 + 0.15, 0.22)),      # 后左
        ((x1 - 0.07, y0 + 0.03, 0.00), (x1, y0 + 0.15, 0.22)),      # 后右
        ((x0 + 0.01, y1 - 0.14, 0.00), (x0 + 0.07, y1 - 0.04, 0.18)),  # 前左
        ((x1 - 0.07, y1 - 0.14, 0.00), (x1, y1 - 0.04, 0.18)),      # 前右
    ]
    boxes("West_StrollerWheels", wheels, mat_rubber, col, zone)

    chassis = [
        ((x0 + 0.02, y0 + 0.10, 0.18), (x0 + 0.09, y1 - 0.05, 0.26)),   # 左侧架
        ((x1 - 0.09, y0 + 0.10, 0.18), (x1 - 0.02, y1 - 0.05, 0.26)),   # 右侧架
    ]
    boxes("West_StrollerChassis", chassis, mat_metal, col, zone)

    body = [
        ((x0 + 0.05, y0 + 0.14, 0.26), (x1 - 0.05, y1 - 0.03, 0.60)),   # 座椅主体（navy）
        ((x0 + 0.09, y0 + 0.16, 0.60), (x1 - 0.09, y0 + 0.26, 0.78)),   # 靠背（靠近推把一端）
    ]
    boxes("West_StrollerBody", body, mat_navy, col, zone)
    boxes("West_StrollerLiner", [
        ((x0 + 0.07, y1 - 0.20, 0.46), (x1 - 0.07, y1 - 0.05, 0.62)),   # 浅蓝内衬（朝前）
    ], mat_blue, col, zone)

    canopy = [
        ((x0 + 0.07, y1 - 0.34, 0.62), (x1 - 0.07, y1 - 0.02, 0.94)),   # 篷（北端）
        ((x0 + 0.10, y1 - 0.40, 0.80), (x1 - 0.10, y1 - 0.02, 1.00)),   # 篷顶弧
    ]
    boxes("West_StrollerCanopy", canopy, mat_canopy, col, zone)

    handle = [
        ((x0 + 0.08, y0 + 0.02, 0.55), (x0 + 0.12, y0 + 0.08, 0.94)),   # 左立柱
        ((x1 - 0.12, y0 + 0.02, 0.55), (x1 - 0.08, y0 + 0.08, 0.94)),   # 右立柱
        ((x0 + 0.06, y0 + 0.00, 0.92), (x1 - 0.06, y0 + 0.07, ztop)),   # 推把横杆
    ]
    boxes("West_StrollerHandle", handle, mat_rubber, col, zone)

    return zone
