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

import json
from pathlib import Path

from mathutils import Vector

import scene_helpers
from _detail import add_rings, bevel, face_uv, pbr, rounded_boxes, subdiv, tube, tubes
from _geom import boxes, mesh_from
from _stroller_seat import build_stroller_seat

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
    # Rounded bend of the grip keeps the two measured strut joints fixed.
    direction = bend.normalized()
    corner = .066
    grip = [joint, grip_end - corner*direction]
    for i in range(1, 9):
        angle = (pi/2)*i/8
        grip.append(grip_end + corner*((sin(angle)-1)*direction + (1-cos(angle))*cross))
    grip.append(grip_end + width - corner*cross)
    for i in range(1, 9):
        angle = (pi/2)*i/8
        grip.append(grip_end + width + corner*((cos(angle)-1)*direction + (sin(angle)-1)*cross))
    grip.append(joint + width)
    for start, end in ((socket, joint), (socket + width, joint + width)):
        tube(verts, faces, (start, end), 0.016, 16)
    first_grip_face = len(faces)
    tube(verts, faces, grip, 0.019, 16)
    handle = face_uv(mesh_from("West_StrollerHandle", verts, faces, metal, col, zone))
    handle.data.materials.append(rubber)
    for face in handle.data.polygons:
        face.material_index = int(face.index >= first_grip_face)
        face.use_smooth = len(face.vertices) == 4


def _wardrobe_top(col, zone):
    """柜顶红色折叠物及浅色露面，见 work/wardrobe_top.json 的同名地标。"""
    spec = Path(__file__).resolve().parents[1] / "work/wardrobe_top.json"
    data = json.loads(spec.read_text(encoding="utf-8"))
    red = pbr("fabric.wardrobe_top_red", "cloth", 0.22)
    dark = scene_helpers.make_pbr_material("wardrobe_top.backing", (0.051, 0.013, 0.009), 0.66)
    cream = scene_helpers.make_pbr_material("wardrobe_top.cream", (0.69, 0.54, 0.32), 0.70)
    for name, key in (("Upper", "upper_sections"), ("Lower", "lower_sections")):
        rings = []
        for x, y, z, depth, half_height in data[key]:
            rings.append([(x - 0.5 * depth * (1 - cos(tau * i / 16)), y,
                           z + half_height * sin(tau * i / 16)) for i in range(16)])
        verts, faces = [], []
        add_rings(verts, faces, rings)
        fold = mesh_from("West_WardrobeTopFold" + name, verts, faces, red, col, zone)
        subdiv(face_uv(fold))

    # 奶白色的四角为同名像素的三角化结果，背后的深色承托深度为遮挡区近似。
    landmark = data["landmarks"]
    rim = [tuple(landmark[key]["room_m"]) for key in
           ("cream_bottom_left", "cream_bottom_right", "cream_top_right", "cream_top_left")]
    near, far = rim[0][1] - 0.028, rim[1][1] + 0.131
    z0, z1 = WARD_Z[1] + 0.0005, min(rim[2][2], rim[3][2]) - 0.001
    base = [(-1.781, near, z0), (rim[0][0] - .010, near, z0),
            (rim[1][0] - .008, far, z0), (-1.756, far, z0)]
    rings = [base, [(x, y, z1) for x, y, _ in base]]
    verts, faces = [], []
    add_rings(verts, faces, rings)
    backing = mesh_from("West_WardrobeTopBacking", verts, faces, dark, col, zone)
    bevel(face_uv(backing), 0.003)

    verts, faces = [], []
    add_rings(verts, faces, [[(x - offset, y, z) for x, y, z in rim] for offset in (0.030, 0)])
    insert = mesh_from("West_WardrobeTopCream", verts, faces, cream, col, zone)
    bevel(face_uv(insert), 0.0016)

    x, y, z = landmark["tab_center"]["room_m"]
    verts = [(x + dy * .72 - .002 + dx, y + dy, z + dz - .004)
             for dx in (0, .0028)
             for dy, dz in ((-.014, -.008), (.014, -.008), (.014, .008), (-.014, .008))]
    faces = []
    tag_verts = []
    add_rings(tag_verts, faces, [verts[:4], verts[4:]])
    tag = mesh_from("West_WardrobeTopTag", tag_verts, faces, cream, col, zone)
    bevel(face_uv(tag), 0.0012)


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


def _wall_controls(col, zone):
    path = Path(__file__).resolve().parents[1] / "work/west_controls.json"
    controls = json.loads(path.read_text(encoding="utf8"))["objects"]
    metal = scene_helpers.make_pbr_material("west.controls.brushed_metal", (.29, .265, .222),
                                              .43, metallic=.61)
    plastic = scene_helpers.make_pbr_material("west.controls.cream", (.75, .69, .58), .59)
    screen = scene_helpers.make_pbr_material("west.controls.lcd", (.065, .081, .042), .40)
    x, y0, y1, z0, z1 = controls["switch"]["front_bounds_local_m"]
    bevel(boxes("West_SwitchPlate", [((X + .0005, y0, z0), (x, y1, z1))],
                metal, col, zone), .0012)
    z_mid = (z0 + z1) / 2
    levers = []
    for fraction in (.31, .70):
        y = y0 + fraction * (y1 - y0)
        levers.append(([(x, y, z_mid), (x + .0075, y, z_mid - .004)], .0055))
    tubes("West_SwitchLevers", levers, metal, col, zone, sides=16)

    x, y0, y1, z0, z1 = controls["thermostat"]["front_bounds_local_m"]
    bezel = .003
    sy0, sy1 = y0 + .013, y1 - .014
    sz0, sz1 = z1 - .053, z1 - .013
    # A recessed display sits within the light-colored housing.
    bounds = [((X + .0005, y0, z0), (x - bezel, y1, z1)),
              ((x - bezel, y0, z0), (x, sy0, z1)),
              ((x - bezel, sy1, z0), (x, y1, z1)),
              ((x - bezel, sy0, z0), (x, sy1, sz0)),
              ((x - bezel, sy0, sz1), (x, sy1, z1))]
    bevel(boxes("West_ThermostatHousing", bounds, plastic, col, zone), .0016)
    boxes("West_ThermostatScreen", [((x - .0029, sy0 + .0005, sz0 + .0005),
                                     (x - .0014, sy1 - .0005, sz1 - .0005))],
          screen, col, zone)
    center_y, center_z = (y0 + y1) / 2, z0 + .030
    dial = tubes("West_ThermostatDial", [([(x, center_y, center_z),
                                        (x + .006, center_y, center_z)], .016)],
                 plastic, col, zone, sides=32)
    bevel(dial, .0013)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("west_wall")
    zone = scene_helpers.make_zone_root("west_wall", col, cfg, "west_wall", parent=root)
    _wardrobe(col, zone)
    _wardrobe_top(col, zone)
    _wall_controls(col, zone)

    metal = scene_helpers.make_pbr_material("stroller.aluminium", (.68, .63, .52), .34, metallic=.72)
    navy = pbr("fabric.stroller_navy", "cloth", .33, color=(.023,.025,.034))
    blue = pbr("fabric.stroller_blue", "cloth", .31, color=(.22,.37,.41))
    canopy = pbr("fabric.stroller_canopy", "cloth", .25, color=(.68,.57,.39))
    rubber = materials.get("plastic.black_matte")
    wheels = scene_helpers.make_pbr_material("stroller.wheel.spokes", (.021,.020,.017), .47, metallic=.12)
    _stroller_wheels(rubber, wheels, col, zone)

    spec = Path(__file__).resolve().parents[1] / "work/stroller_body_refit.json"
    layout = json.loads(spec.read_text(encoding="utf8"))
    marks = layout['landmarks']
    near_pivot = Vector(marks['axle_link_pivot']['point_room_local_m'])
    seat_pivot = Vector(marks['seat_pivot']['point_room_local_m'])
    front_link = Vector(marks['front_link']['point_room_local_m'])
    offset = Vector(STROLLER_HANDLE_WIDTH)
    paths, forks, pivots = [], [], []
    for side in (Vector((0,0,0)), offset):
        k = near_pivot + side
        f = front_link + side
        h = seat_pivot + side
        socket = Vector(STROLLER_HANDLE_SOCKET) + side
        rear = Vector((-1.609,-.630,.15)) + side
        front = Vector((-1.671,-.046,.09)) + side
        paths.extend([([rear, k], .019), ([k, f], .019), ([socket, k], .014),
                      ([f, (front.x,front.y-.016,.181), front], .011)])
        forks.extend([([rear+Vector((-.022,0,0)),rear+Vector((.045,0,0))],.021),
                      ([front, (front.x,front.y-.015,.179),f],.013), ([k, h],.021)])
        outward = .012 if side.length == 0 else -.012
        pivots.extend([([h + Vector((-outward,0,0)), h + Vector((outward,0,0))], .031),
                       ([k + Vector((-outward,0,0)), k + Vector((outward,0,0))], .029)])
    forks.extend([([(-2.021,-.651,.155),(-1.615,-.636,.155)],.019),
                  ([(-2.016,-.10,.233),(-1.670,-.077,.233)], .016)])
    tubes("West_StrollerChassis", paths, metal, col, zone, sides=16)
    tubes("West_StrollerForks", forks, rubber, col, zone, sides=12)
    tubes("West_StrollerSeatPivots", pivots, rubber, col, zone, sides=20)
    center = seat_pivot + Vector((.013,0,0))
    tubes("West_StrollerPivotCap", [([center, center + Vector((.005,0,0))], .024)],
          metal, col, zone, sides=24)
    _stroller_handle(metal, rubber, col, zone)
    build_stroller_seat(layout, navy, blue, canopy, col, zone)
    return zone
