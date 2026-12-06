"""west_wall：封闭衣柜 + 婴儿车。

2026-12-03 A1 实测：衣柜在 **-X 墙北段** y[0.35,1.60]（原 bbox 的 y 是反的）。
2026-12-04 婴儿车重测（`tools/fit_object.py` + `segment_objects.py`，Splat 深度点云，
`ref_west_corner` 与 `ref_overview_se` 两机位 3D 盒差 ≈5cm，见 `work/measure_stroller.json`）：

  世界 AABB  x[-2.073,-1.484] y[-0.765,+0.039] z[0.058,0.997]
  本地 AABB  x[-2.073,-1.468] y[-0.808,+0.008]（世界 → 本地 = Rz(+1.2°)）

2026-12-06 重测（`tools/footprint_z0.py` + `tools/fit_object.py`，3 视图对齐）：
  衣柜 bbox_m: [-2.172, 0.253, 0.0, -1.545, 1.745, 2.47]
  婴儿车 size_xyz_m: [0.589, 0.804, 0.939]

旧的「贴墙灰盒」只有 0.31m 进深，实测是 **0.59m 深**的童车——`structure_check` 里它的剪影
落在空墙上（参考图该处梯度 3–5），就是进深错的表现。深度有 ±7cm 系统偏差，别追 2cm 级。

贴墙面 x = seams.WEST_WALL_X（-2.177），厚度向室内（+x）展开。
"""
from math import cos, sin, tau

from mathutils import Vector

import scene_helpers
from _geom import boxes, mesh_from

import materials
import seams

X = seams.WEST_WALL_X

# 2026-12-06 重测：衣柜 bbox_m [-2.172, 0.253, 0.0, -1.545, 1.745, 2.47]
# 本地系转换：世界 → 本地 = Rz(+1.2°)，墙位 x = -2.177
# 注意：测量值 y1=1.745 超出房间边界 Y1=1.72，实际衣柜北侧应与北墙齐平
WARD_Y = (0.253, 1.72)
WARD_Z = (0.0, 2.47)
WARD_FRONT_X = -1.545
WARD_DOOR_SPLIT_Y = (0.709, 1.198)
WARD_DOOR_SPLIT_Z = 0.867

# 2026-12-06 重测：婴儿车 size_xyz_m [0.589, 0.804, 0.939]
# 世界 AABB: x[-2.073,-1.484] y[-0.765,+0.039] z[0.058,0.997]
# 本地系转换后（Rz+1.2°）
STROLLER_X = (-2.073, -1.468)
STROLLER_Y = (-0.808, 0.008)

# stroller_a / stroller_b 原图同名接头三角化，转换到房间本地系。
STROLLER_HANDLE_SOCKET = (-1.589, -0.431, 0.468)
STROLLER_HANDLE_JOINT = (-1.580, -0.702, 0.836)

# 近侧轮毂来自两张补拍参考图的三角化；半径按轮毂离地高度。
# 远侧轮沿原轮距近似放置，胎宽根据参考轮廓估计。
STROLLER_WHEELS = (
    (-1.571, -0.630, 0.150, 0.067),
    (-1.637, -0.046, 0.090, 0.052),
    (-2.006, -0.662, 0.150, 0.067),
    (-2.006, -0.079, 0.090, 0.052),
)


def _stroller_wheels(mat, col, zone):
    verts, faces = [], []
    sides = 24
    for outer_x, y, radius, width in STROLLER_WHEELS:
        start = len(verts)
        for x, r in ((outer_x, radius * 0.8), (outer_x - width * 0.22, radius),
                     (outer_x - width * 0.78, radius), (outer_x - width, radius * 0.8)):
            verts.extend((x, y + r * cos(tau * i / sides), radius + r * sin(tau * i / sides))
                         for i in range(sides))
        for ring in range(3):
            a = start + ring * sides
            faces.extend((a + i, a + (i + 1) % sides, a + sides + (i + 1) % sides, a + sides + i)
                         for i in range(sides))
        faces.extend((tuple(range(start, start + sides)),
                      tuple(range(start + 3 * sides, start + 4 * sides))))
    wheels = mesh_from("West_StrollerWheels", verts, faces, mat, col, zone)
    for face in wheels.data.polygons:
        face.use_smooth = len(face.vertices) == 4


def _stroller_handle(metal, rubber, col, zone):
    socket = Vector(STROLLER_HANDLE_SOCKET)
    joint = Vector(STROLLER_HANDLE_JOINT)
    # 远侧杆间距和握把弯头按可见轮廓近似。
    width = Vector((-0.39, -0.027, 0.0))
    grip_end = joint + (joint - socket) * 0.36
    segments = [
        (socket, joint, 0.016),
        (socket + width, joint + width, 0.016),
        (joint, grip_end, 0.019),
        (joint + width, grip_end + width, 0.019),
        (grip_end, grip_end + width, 0.020),
    ]
    verts, faces = [], []
    sides = 12
    for start, end, radius in segments:
        direction = (end - start).normalized()
        cross = direction.orthogonal().normalized()
        normal = direction.cross(cross)
        offset = len(verts)
        for center in (start, end):
            verts.extend(center + radius * (cos(tau * i / sides) * cross + sin(tau * i / sides) * normal)
                         for i in range(sides))
        faces.extend((offset + i, offset + (i + 1) % sides,
                      offset + sides + (i + 1) % sides, offset + sides + i)
                     for i in range(sides))
        faces.extend((tuple(range(offset, offset + sides)),
                      tuple(range(offset + sides, offset + 2 * sides))))

    handle = mesh_from("West_StrollerHandle", verts, faces, metal, col, zone)
    handle.data.materials.append(rubber)
    for face in handle.data.polygons:
        face.material_index = int(face.index >= 2 * (sides + 2))
        face.use_smooth = len(face.vertices) == 4


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("west_wall")
    zone = scene_helpers.make_zone_root("west_wall", col, cfg, "west_wall", parent=root)

    mat_joinery = materials.get("paint.joinery_satin")
    mat_metal = materials.get("metal.hardware_satin")
    mat_navy = materials.get("fabric.stroller_navy")
    mat_blue = materials.get("fabric.stroller_blue")
    mat_canopy = materials.get("fabric.stroller_canopy")
    mat_rubber = materials.get("plastic.black_matte")

    # 1) 衣柜：两列上下门板，靠书架侧有一扇窄高门。
    y0, y1 = WARD_Y
    z0, z1 = WARD_Z
    front = WARD_FRONT_X
    mid, side = WARD_DOOR_SPLIT_Y
    split = WARD_DOOR_SPLIT_Z
    gap = 0.003
    cabinet = [((X, y0, z0), (front - 0.02, y1, z1))]
    for low_y, high_y in ((y0, mid), (mid, side)):
        for low_z, high_z in ((0.06, split), (split, z1)):
            cabinet.append(((front - 0.02, low_y + gap, low_z + gap),
                            (front, high_y - gap, high_z - gap)))
    cabinet.append(((front - 0.02, side + gap, 0.06), (front, y1, z1 - gap)))
    boxes("West_Wardrobe", cabinet, mat_joinery, col, zone)
    boxes("West_WardrobeHandles", [
        ((front, 0.656, 0.994), (-1.522, 0.686, 1.206)),
        ((front, 0.743, 0.996), (-1.522, 0.773, 1.204)),
        ((front, 0.652, 0.511), (-1.522, 0.682, 0.720)),
        ((front, 0.735, 0.518), (-1.517, 0.765, 0.728)),
        ((front, 1.389, 0.994), (-1.484, 1.419, 1.202)),
    ], mat_metal, col, zone)

    # 2) 婴儿车：四个轮 + 底架 + 车身 + 遮阳篷 + 推把
    # 朝向按 ref_west_corner：推把在南端（-y），篷在北端，车身朝房间。
    x0, x1 = STROLLER_X
    y0, y1 = STROLLER_Y

    _stroller_wheels(mat_rubber, col, zone)

    chassis = [
        ((x0 + 0.02, y0 + 0.10, 0.18), (x0 + 0.09, y1 - 0.05, 0.26)),   # 左侧架
        ((-1.663, -0.663, 0.18), (-1.592, -0.046, 0.26)),             # 近侧架
        ((-2.045, -0.094, 0.09), (-2.022, -0.064, 0.20)),              # 远侧前轮叉
        ((-1.674, -0.062, 0.09), (-1.650, -0.030, 0.20)),              # 近侧前轮叉
        ((-1.621, -0.645, 0.15), (-1.596, -0.615, 0.22)),              # 近侧后轮连接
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

    _stroller_handle(mat_metal, mat_rubber, col, zone)

    return zone
