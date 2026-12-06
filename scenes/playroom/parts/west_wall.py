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
from math import cos, pi, sin, tau

import bpy
from mathutils import Vector

import scene_helpers
from _detail import add_rings, bevel, face_uv, pbr, rounded_boxes, subdiv, tube, tubes
from _geom import boxes, mesh_from

import materials
import seams
from shell import SKIRT_T, SKIRT_TOP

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
STROLLER_HANDLE_WIDTH = (-0.39, -0.027, 0.0)  # far-side spacing approximated from silhouette

# 近侧轮毂来自两张补拍参考图的三角化；半径按轮毂离地高度。
# 远侧轮沿原轮距近似放置，胎宽根据参考轮廓估计。
STROLLER_WHEELS = (
    (-1.571, -0.630, 0.150, 0.067),
    (-1.637, -0.046, 0.090, 0.052),
    (-2.006, -0.662, 0.150, 0.067),
    (-2.006, -0.079, 0.090, 0.052),
)


def _axle_ring(x, y, z, radius, sides=24):
    return [(x, y + radius * cos(tau * i / sides), z + radius * sin(tau * i / sides))
            for i in range(sides)]


def _stroller_wheels(rubber, metal, col, zone):
    verts, faces, hub_verts, hub_faces = [], [], [], []
    spokes = []
    for outer_x, y, r, width in STROLLER_WHEELS:
        def ring(x, radius):
            return _axle_ring(outer_x - x * width, y, r, radius)

        add_rings(verts, faces, [ring(x, r * s) for x, s in (
            (0.0, 0.75), (0.04, 0.85), (0.22, 1.0), (0.78, 1.0),
            (0.96, 0.85), (1.0, 0.75), (0.78, 0.71), (0.22, 0.71),
        )], caps=False, loop=True)
        add_rings(hub_verts, hub_faces, [ring(x, r * s) for x, s in (
            (0.10, 0.20), (0.18, 0.26), (0.81, 0.26), (0.90, 0.20),
        )])
        add_rings(hub_verts, hub_faces, [ring(x, r * s) for x, s in (
            (0.19, 0.66), (0.19, 0.73), (0.81, 0.73), (0.81, 0.66),
        )], caps=False, loop=True)
        for i in range(5):
            a = tau * i / 5
            spokes.append(([(outer_x - width * 0.36, y + f * r * cos(a), r + f * r * sin(a))
                            for f in (0.19, 0.47, 0.69)], r * 0.063))
    for name, v, f, mat in (("West_StrollerWheels", verts, faces, rubber),
                           ("West_StrollerHubs", hub_verts, hub_faces, metal)):
        obj = face_uv(mesh_from(name, v, f, mat, col, zone))
        for face in obj.data.polygons:
            face.use_smooth = len(face.vertices) == 4
    tubes("West_StrollerSpokes", spokes, metal, col, zone, sides=8)


def _stroller_handle(metal, rubber, col, zone):
    socket = Vector(STROLLER_HANDLE_SOCKET)
    joint = Vector(STROLLER_HANDLE_JOINT)
    # Far-side spacing and the bend of the grip are approximate.
    width = Vector(STROLLER_HANDLE_WIDTH)
    grip_end = joint + (joint - socket) * 0.36
    bend = (grip_end - joint).normalized() * 0.027
    cross = width.normalized()
    verts, faces = [], []
    grip = [joint, grip_end - bend, grip_end - 0.30 * bend + 0.006 * cross,
            grip_end + 0.027 * cross, grip_end + width - 0.027 * cross,
            grip_end + width - 0.30 * bend - 0.006 * cross,
            grip_end + width - bend, joint + width]
    for start, end in ((socket, joint), (socket + width, joint + width)):
        tube(verts, faces, (start, end), 0.016, 16)
    first_grip_face = len(faces)
    tube(verts, faces, grip, 0.019, 16)
    handle = face_uv(mesh_from("West_StrollerHandle", verts, faces, metal, col, zone))
    handle.data.materials.append(rubber)
    for face in handle.data.polygons:
        face.material_index = int(face.index >= first_grip_face)
        face.use_smooth = len(face.vertices) == 4


def _wardrobe(col, zone):
    paint = pbr("paint.joinery_satin", "wood", 0.045)
    inside = pbr("wood.desk_top", "wood", 0.78)
    hardware = pbr("metal.hardware_satin", "metal", 0.50)
    dark = materials.get("plastic.black_matte")
    y0, y1 = WARD_Y
    z0, z1 = WARD_Z
    front = WARD_FRONT_X
    mid, side = WARD_DOOR_SPLIT_Y
    split = WARD_DOOR_SPLIT_Z
    gap, panel = 0.003, 0.021
    clear = SKIRT_T + 0.002
    back, face = X + panel, front - 0.02
    # Scribe the blind back and north side at skirting height.
    base_north = y1 - clear
    skirt_top = SKIRT_TOP + 0.002
    carcass = [
        ((X, y0, skirt_top), (back, y1, z1)),
        ((X + clear, y0, z0), (back, base_north, skirt_top)),
        ((back, y0, z0), (face, y0 + panel, z1)),
        ((back, y1 - panel, skirt_top), (face, y1, z1)),
        ((back, base_north - panel, z0), (face, base_north, skirt_top)),
        ((back, y0 + panel, z1 - panel), (face, y1 - panel, z1)),
        ((back, y0 + panel, z0), (face, base_north - panel, 0.06)),
    ]
    rounded_boxes("West_Wardrobe", carcass, paint, col, zone, 0.0025, grain=2)
    shelves = [((back, lo, z), (face - 0.015, hi, z + panel))
               for lo, hi in ((y0 + panel, side - panel / 2), (side + panel / 2, y1 - panel))
               for z in (0.44, split - panel / 2, 1.60, 2.06)]
    rounded_boxes("West_WardrobeShelves", shelves, inside, col, zone, 0.003, grain=1)
    rounded_boxes("West_WardrobeDivider", [((back, side - panel / 2, 0.06),
                                           (face, side + panel / 2, z1 - panel))],
                  inside, col, zone, 0.003, grain=2)

    # Four main leaves and the narrow full-height leaf visible beside the shelving.
    doors = [
        ("UpperSouth", y0 + gap, mid - gap, split + gap, z1 - gap, True, (0.656, 0.686, 0.994, 1.206, -1.522)),
        ("UpperNorth", mid + gap, side - gap, split + gap, z1 - gap, False, (0.743, 0.773, 0.996, 1.204, -1.522)),
        ("LowerSouth", y0 + gap, mid - gap, 0.06 + gap, split - gap, True, (0.652, 0.682, 0.511, 0.720, -1.522)),
        ("LowerNorth", mid + gap, side - gap, 0.06 + gap, split - gap, False, (0.735, 0.765, 0.518, 0.728, -1.517)),
        ("Narrow", side + gap, y1, 0.06, z1 - gap, False, (1.389, 1.419, 0.994, 1.202, -1.484)),
    ]
    for label, ya, yb, za, zb, hinge_at_start, handle in doors:
        door_name = "West_WardrobeDoor" + label
        clears_skirt = za >= skirt_top or yb <= base_north
        pieces = [((face, ya, za), (front, yb if clears_skirt else base_north, zb))]
        if not clears_skirt:
            pieces.append(((face, base_north, skirt_top), (front, yb, zb)))
        door = rounded_boxes(door_name, pieces, paint, col, zone, 0.0032, grain=2)
        hya, hyb, hza, hzb, x = handle
        cy = (hya + hyb) / 2
        radius = (hyb - hya) * 0.27
        # Bridge profile leaves a true grip recess between the two posts and the front.
        tubes("West_WardrobeHandle" + label, [(
            [(front, cy, hza + radius), (x - radius - 0.006, cy, hza + radius),
             (x - radius, cy, hza + 2 * radius), (x - radius, cy, hzb - 2 * radius),
             (x - radius - 0.006, cy, hzb - radius), (front, cy, hzb - radius)], radius,
        )], hardware, col, door, sides=14)
        pivot_y = ya if hinge_at_start else min(yb, base_north)
        hinge_y = pivot_y + (0.023 if hinge_at_start else -0.023)
        hinge_z = (za + 0.11, zb - 0.11)
        plates = [((face - 0.003, hinge_y - 0.011, z - 0.028),
                   (face, hinge_y + 0.011, z + 0.028)) for z in hinge_z]
        bevel(face_uv(boxes("West_WardrobeHingePlate" + label, plates, hardware, col, door)), 0.0012)
        barrels = [([(face - 0.006, pivot_y + (0.007 if hinge_at_start else -0.007), z - 0.024),
                     (face - 0.006, pivot_y + (0.007 if hinge_at_start else -0.007), z + 0.024)], 0.0045)
                   for z in hinge_z]
        tubes("West_WardrobeHinges" + label, barrels, hardware, col, door)
        recess_v, recess_f, screws_v, screws_f = [], [], [], []
        for z in hinge_z:
            for dz in (-0.016, 0.016):
                add_rings(screws_v, screws_f, [
                    _axle_ring(face - 0.0045, hinge_y, z + dz, 0.0037, 12),
                    _axle_ring(face - 0.0030, hinge_y, z + dz, 0.0037, 12),
                    _axle_ring(face - 0.0030, hinge_y, z + dz, 0.00125, 12),
                    _axle_ring(face - 0.0045, hinge_y, z + dz, 0.00125, 12),
                ], caps=False, loop=True)
                add_rings(recess_v, recess_f, [_axle_ring(face - offset, hinge_y, z + dz, 0.00125, 12)
                                               for offset in (0.0037, 0.0031)])
        for suffix, verts, faces, mat in (("Screws", screws_v, screws_f, hardware),
                                         ("ScrewRecesses", recess_v, recess_f, dark)):
            face_uv(mesh_from("West_Wardrobe" + suffix + label, verts, faces, mat, col, door))
        # Move the object origin to the hinge axis while keeping the closed model fixed.
        pivot = Vector((face - 0.006, pivot_y, za))
        for v in door.data.vertices:
            v.co -= pivot
        for child in door.children:
            child.location -= pivot
        door.location = pivot


def _stroller_canopy(mat, piping, metal, col, zone):
    x0, x1 = STROLLER_X
    _, y1 = STROLLER_Y
    cx = (x0 + x1) / 2
    # Profile at the crown with a transverse fabric arch and a free front opening.
    profile = [(y1 - 0.399, 0.84, 0.192, 0.165), (y1 - 0.383, 0.884, 0.20, 0.190),
               (y1 - 0.326, 0.969, 0.212, 0.235), (y1 - 0.258, 0.999, 0.219, 0.264),
               (y1 - 0.154, 0.966, 0.222, 0.275), (y1 - 0.064, 0.850, 0.224, 0.211),
               (y1 - 0.024, 0.715, 0.208, 0.090)]
    rows = []
    for y, z, half, depth in profile:
        rows.append([(cx + half * sin(a), y, z - depth * (1 - cos(a)))
                     for a in (pi * (i / 16 - 0.5) for i in range(17))])
    verts = [v for row in rows for v in row]
    faces = [(i * 17 + j, i * 17 + j + 1, (i + 1) * 17 + j + 1, (i + 1) * 17 + j)
             for i in range(len(rows) - 1) for j in range(16)]
    canopy = subdiv(face_uv(mesh_from("West_StrollerCanopy", verts, faces, mat, col, zone)))
    solid = canopy.modifiers.new("Fabric thickness", "SOLIDIFY")
    solid.thickness = 0.0022
    # Place the hems on the subdivided surface instead of on the wider cage.
    evaluated = canopy.evaluated_get(bpy.context.evaluated_depsgraph_get())
    boundary = [tuple(evaluated.closest_point_on_mesh(Vector(v))[1]) for v in rows[0]]
    seams = [(boundary, 0.0028)]
    for row in (rows[2], rows[4]):
        aligned = [tuple(evaluated.closest_point_on_mesh(Vector(v))[1]) for v in row]
        seams.append((aligned, 0.0014))
    tubes("West_StrollerCanopyWelt", seams, piping, col, zone, sides=8)
    pivots = []
    for sign, point in zip((-1, 1), (rows[4][0], rows[4][-1])):
        x, y, z = evaluated.closest_point_on_mesh(Vector(point))[1]
        pivots.append(([(x + 0.008 * sign, y, 0.53), (x + 0.008 * sign, y, z - 0.01),
                        (x - 0.004 * sign, y, z)], 0.008))
        pivots.append(([(x - 0.003 * sign, y, 0.537), (x + 0.014 * sign, y, 0.537)], 0.015))
    tubes("West_StrollerCanopyPivots", pivots, metal, col, zone, sides=12)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("west_wall")
    zone = scene_helpers.make_zone_root("west_wall", col, cfg, "west_wall", parent=root)
    _wardrobe(col, zone)

    metal = pbr("metal.hardware_satin", "metal", 0.50)
    navy = pbr("fabric.stroller_navy", "cloth", 0.33)
    blue = pbr("fabric.stroller_blue", "cloth", 0.31)
    canopy = pbr("fabric.stroller_canopy", "cloth", 0.25)
    rim = pbr("paint.joinery_eggshell", "cloth", 0.25)
    rubber = materials.get("plastic.black_matte")
    _stroller_wheels(rubber, metal, col, zone)

    x0, x1 = STROLLER_X
    y0, y1 = STROLLER_Y
    paths = [
        ([(x0 + 0.055, y0 + 0.10, 0.22), (x0 + 0.048, y1 - 0.05, 0.22)], 0.021),
        ([(-1.627, -0.663, 0.22), (-1.628, -0.046, 0.22)], 0.021),
        ([(-2.033, -0.079, 0.09), (-2.033, -0.079, 0.20)], 0.013),
        ([(-1.662, -0.046, 0.09), (-1.662, -0.046, 0.22)], 0.013),
        ([(-1.608, -0.630, 0.15), (-1.608, -0.630, 0.22)], 0.013),
        ([(-2.041, -0.662, 0.15), (-2.025, -0.662, 0.22)], 0.013),
        ([(-2.025, -0.593, 0.22), (-1.627, -0.593, 0.22)], 0.014),
        ([(-2.025, -0.14, 0.22), (-1.627, -0.14, 0.22)], 0.014),
    ]
    for x in (-2.015, -1.636):
        for y in (-0.593, -0.14):
            paths.append(([(x, y, 0.22), (x, y, 0.274)], 0.015))
    socket = Vector(STROLLER_HANDLE_SOCKET)
    width = Vector(STROLLER_HANDLE_WIDTH)
    for s, chassis_x in ((socket, -1.628), (socket + width, -2.02)):
        paths.append(([(chassis_x, s.y - 0.075, 0.22), s], 0.011))
    tubes("West_StrollerChassis", paths, metal, col, zone, sides=14)
    xa, xb, ya, yb = x0 + 0.05, x1 - 0.05, y0 + 0.14, y1 - 0.03
    body = [((xa, ya, 0.26), (xb, yb, 0.385)),
            ((xa, ya + 0.09, 0.385), (xa + 0.046, yb, 0.575)),
            ((xb - 0.046, ya + 0.09, 0.385), (xb, yb, 0.575)),
            ((x0 + 0.09, ya + 0.02, 0.385), (x1 - 0.09, y0 + 0.26, 0.78))]
    rounded_boxes("West_StrollerBody", body, navy, col, zone, 0.038)
    rounded_boxes("West_StrollerLiner", [((xa + 0.033, y1 - 0.20, 0.385),
                                          (xb - 0.033, y1 - 0.05, 0.62))],
                  blue, col, zone, 0.056)
    seam_paths = []
    stitches = []
    for x, inward in ((xa + 0.011, 1), (xb - 0.011, -1)):
        path = [Vector((x, ya + 0.115, 0.566)), Vector((x, yb - 0.031, 0.566)),
                Vector((x + inward * 0.017, yb - 0.012, 0.551))]
        seam_paths.append((path, 0.0021))
        for j in range(30):
            a = path[0].lerp(path[1], j / 30)
            b = path[0].lerp(path[1], (j + 0.56) / 30)
            stitches.append(([a + Vector((0, 0, 0.0019)), b + Vector((0, 0, 0.0019))], 0.00042))
    tubes("West_StrollerPiping", seam_paths, navy, col, zone, sides=8)
    tubes("West_StrollerStitches", stitches, rim, col, zone, sides=6)
    _stroller_canopy(canopy, rim, metal, col, zone)
    _stroller_handle(metal, rubber, col, zone)
    return zone
