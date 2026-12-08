"""stairs：实体踏步 + 楼梯侧板（白色裙板）+ 车木栏杆 + 斜扶手 + 端柱。

方向由点云实测确定（2026-12-03）：**朝 +X 升高**，数值一律取 `seams.STAIR_*`，
不在本文件重复写（曾因两处各写一份导致方向写反）。
坡度仍有不确定性：点云按踏面分层拟合的斜率在 0.4~1.0 之间摆动（残差 0.4m），
需要两个机位三角化才能定死，当前用 `seams` 的保守值。

数据源：seams.STAIR_*。
"""
import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

import materials
import scene_helpers
import seams
from _detail import add_rings, bevel, face_uv

X0, X1 = seams.STAIR_X0, seams.STAIR_X1
Y0, Y1 = seams.STAIR_Y0, seams.STAIR_Y1
TOP_Z = seams.STAIR_TOP_Z
N = seams.STAIR_RISERS
RISER_H = TOP_Z / N
RAIL_MAX_Z = seams.CEILING_Z - 0.02   # 扶手/栏杆不得穿过天花（旧版顶到 3.12，穿顶 0.4m）
POST = 0.038  # ref_south_desk / ref_overview_nw 侧立面投影的可见厚度约 4 cm。
SKIRT_T = 0.004  # Existing facing stock, inset at the room-side Y1 plane.

# ref_west_corner / ref_south_desk 可见方头、圆珠和细腰。截面细节为近似，
# 各段用柱高和柱宽的比例描述。第三个值表示保留方形截面。
SPINDLE_PROFILE = (
    (0.00, 1.00, True), (0.11, 1.00, True), (0.13, 0.88, True),
    (0.15, 0.78, False), (0.18, 0.87, False), (0.21, 1.02, False),
    (0.25, 0.94, False), (0.30, 0.66, False), (0.42, 0.49, False),
    (0.50, 0.53, False), (0.52, 0.72, False), (0.54, 0.86, False),
    (0.56, 0.81, False), (0.58, 0.94, False), (0.63, 0.91, False),
    (0.65, 0.75, False), (0.67, 0.77, False), (0.70, 0.60, False),
    (0.79, 0.50, False), (0.84, 0.58, False), (0.87, 0.80, False),
    (0.89, 0.91, False), (0.91, 0.95, True), (1.00, 0.95, True),
)
ANGLES = [math.tau * i / 16 for i in range(16)]


def _mesh_from(name, verts, faces, mat, col, parent):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.data.materials.append(mat)
    col.objects.link(ob)
    ob.parent = parent
    return ob


def _boxes(name, box_list, mat, col, parent):
    verts, faces = [], []
    for mn, mx in box_list:
        b = len(verts)
        verts += [(mn[0], mn[1], mn[2]), (mx[0], mn[1], mn[2]), (mx[0], mx[1], mn[2]), (mn[0], mx[1], mn[2]),
                  (mn[0], mn[1], mx[2]), (mx[0], mn[1], mx[2]), (mx[0], mx[1], mx[2]), (mn[0], mx[1], mx[2])]
        faces += [(b + i, b + (i + 1) % 4, b + 4 + (i + 1) % 4, b + 4 + i) for i in range(4)] + \
                 [(b + 0, b + 3, b + 2, b + 1), (b + 4, b + 5, b + 6, b + 7)]
    return _mesh_from(name, verts, faces, mat, col, parent)


def _facing(name, profiles, mat, col, parent, front_y=Y1, thickness=SKIRT_T):
    """Extrude room-side x-z profiles into the reserved facing thickness."""
    verts, faces = [], []
    for profile in profiles:
        start = len(verts)
        n = len(profile)
        verts += [(x, y, z) for y in (front_y - thickness, front_y) for x, z in profile]
        faces += [tuple(range(start, start + n)), tuple(reversed(range(start + n, start + 2*n)))]
        for i in range(n):
            j = (i + 1) % n
            faces.append((start + j, start + i, start + i + n, start + j + n))
    return _mesh_from(name, verts, faces, mat, col, parent)


def _moulding(name, strokes, width, projection, mat, col, zone):
    profiles = []
    for a, b in strokes:
        edge = Vector(b) - Vector(a)
        normal = Vector((-edge.y, edge.x)).normalized() * (width / 2)
        profiles.append([Vector(a) - normal, Vector(b) - normal,
                         Vector(b) + normal, Vector(a) + normal])
    return bevel(_facing(name, profiles, mat, col, zone,
                         front_y=Y1 + projection, thickness=projection), min(projection * .31, width / 5))


def _turned_ring(x, y, z, rx, ry, square, cut_slope=0.0, inside_edge=None):
    ring = []
    for angle in ANGLES:
        u, v = math.cos(angle), math.sin(angle)
        scale = 1 / max(abs(u), abs(v)) if square else 1
        dx = rx * scale * u
        if inside_edge is None:
            ring_y = y + ry * scale * v
        else:
            # Scribe the lower stock against the room-side edge of the treads.
            outside_edge = y + ry
            ring_y = (inside_edge + outside_edge + (outside_edge - inside_edge) * v * scale) / 2
        ring.append((x + dx, ring_y, z + cut_slope * dx))
    return ring


def _balustrade(col, zone, mat_post, mat_hand, risers):
    spec = Path(__file__).resolve().parents[1] / "work/stairs_rail.json"
    layout = json.loads(spec.read_text(encoding="utf-8"))
    rail = layout["rail_top_edge"]
    by = rail["room_y_m"] - .028
    x0 = rail["datum_x_m"]
    z0, slope = rail["room_z_at_datum_m"], rail["rise_per_run"]

    def top_z(x):
        return z0 + (x - x0) * slope

    post = layout["newel"]
    px, py = post["room_axis_xy_m"]
    first_x = px + .0612
    last_x = x0 + (RAIL_MAX_Z - z0) / slope
    # The stepped profile is cut vertically into the square newel shoulder.
    profile = ((-.021, 0), (.021, 0), (.028, -.008), (.028, -.022),
               (.024, -.031), (.024, -.040), (.016, -.055), (-.016, -.055),
               (-.024, -.040), (-.024, -.031), (-.028, -.022), (-.028, -.008))
    rail_verts, rail_faces = [], []
    add_rings(rail_verts, rail_faces,
              [[(x, by+y, top_z(x)+z) for y,z in profile] for x in (first_x, last_x)])
    face_uv(_mesh_from("Stairs_Handrail", rail_verts, rail_faces, mat_hand, col, zone), grain=0)

    newel_verts, newel_faces = [], []
    add_rings(newel_verts, newel_faces,
              [_turned_ring(px, py, z, rx, ry, square, inside_edge=Y1+.013 if z <= .4015 else None)
               for z,rx,ry,square in post["profile"]])
    newel = face_uv(_mesh_from("Stairs_Newel", newel_verts, newel_faces, mat_post, col, zone), grain=2)
    for face in newel.data.polygons:
        face.use_smooth = len(face.vertices) == 4

    verts, faces = [], []
    # Two spindles per measured tread. Keep the feet clear of the nosing radius.
    for (edge, base), next_edge in zip(risers, [edge for edge, _ in risers[1:]] + [X1]):
        for offset in (.026, .128):
            x = edge + offset
            if base == 9 * RISER_H and offset == .128:
                x = min(x, last_x - POST / 2 - .001)
            if not (x + POST / 2 < next_edge and first_x + POST / 2 < x < last_x - POST / 2):
                continue
            head = top_z(x) - .055
            add_rings(verts, faces, [_turned_ring(x, by, base+t*(head-base), POST*r/2,
                                                  min(POST*r/2, .016), square, t*slope)
                                     for t,r,square in SPINDLE_PROFILE])
    balustrade = face_uv(_mesh_from("Stairs_Balustrade", verts, faces, mat_post, col, zone), grain=2)
    for face in balustrade.data.polygons:
        face.use_smooth = len(face.vertices) == 4


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("stairs")
    zone = scene_helpers.make_zone_root("stairs", col, cfg, "stairs", parent=root)

    mat_tread = materials.get("wood.stair_tread")
    mat_rail = materials.get("wood.baluster")
    mat_hand = materials.get("wood.handrail")
    mat_step = materials.get("paint.joinery_satin")
    mat_skirt = materials.get("paint.joinery_eggshell")

    spec = Path(__file__).resolve().parents[1] / "work/stairs_treads.json"
    treads = json.loads(spec.read_text(encoding="utf-8"))
    nosings = treads["nosing_x_room_m"]
    board = treads["board_thickness_m"]
    projection = treads["nosing_projection_x_m"]
    edges = [x + projection for x in nosings] + [X1]
    risers = [(x, (i + 1) * RISER_H) for i, x in enumerate(edges[:-1])]

    def skirt_z(x):
        return max(0., (x - edges[0]) * RISER_H / treads["run_m"] - board)

    steps, caps, upper_faces = [], [], []
    skirt_start = edges[0] + board * treads["run_m"] / RISER_H
    for i, ((x_lo, top), x_hi) in enumerate(zip(risers, edges[1:])):
        paint_top = top - board
        room_edge = Y1 + .011 if i < 2 else treads["room_edge_y_m"]
        steps.append(((x_lo, Y0, seams.FLOOR_Z), (x_hi, Y1 - SKIRT_T, paint_top)))
        caps.append(((nosings[i], Y0, paint_top), (x_hi, room_edge, top)))
        underside = [(x_lo, skirt_z(x_lo))]
        if i == 0:
            underside.append((skirt_start, 0.))
        underside.append((x_hi, skirt_z(x_hi)))
        upper_faces.append([(x_lo, paint_top), *underside, (x_hi, paint_top)])
    _boxes("Stairs_Flight", steps, mat_step, col, zone)
    tread_mesh = face_uv(_boxes("Stairs_TreadCaps", caps, mat_tread, col, zone), grain=1)
    bevel(tread_mesh, .0035)

    _facing("Stairs_Skirt", [[(skirt_start, 0.), (X1, 0.), (X1, skirt_z(X1))]], mat_skirt, col, zone)
    _facing("Stairs_StepFascia", upper_faces, mat_step, col, zone)

    # 两张参考均将线脚投到楼梯侧面 y=-1.65；检修门下边被黄袋遮住，
    # 按旁边踢脚线高度近似。为可见外边线，不推定背面结构。
    _moulding("Stairs_StringerTrim", [((-1.45, .12), (.396, 1.95))],
              .030, .008, mat_skirt, col, zone)
    access = [(-.866, .187), (-.866, .563), (-.342, 1.062), (-.342, .187)]
    _moulding("Stairs_AccessPanelTrim", list(zip(access, access[1:] + access[:1])),
              .021, .006, mat_step, col, zone)
    _facing("Stairs_BaseTrim", [[(-1.53, .001), (.407, .001), (.407, .188), (-1.53, .188)]],
            mat_skirt, col, zone, front_y=Y1 + .012, thickness=.012)

    _balustrade(col, zone, mat_rail, mat_hand, risers)
    return zone
