"""floor_items：地面与软装——条纹地毯、字母泡沫垫、儿童桌、两把椅子、两个豆袋、五盏吊灯。

2026-12-03 旧测量（与 work/detected_boxes.json 同源）：
  儿童桌   x[ 0.97, 1.52] y[-0.30, 0.15] 台面 z 0.50..0.54
  椅子     x[ 1.05, 1.35] y[-0.65,-0.35] / y[ 0.22, 0.52]

2026-12-06 重测（`tools/footprint_z0.py`，meas_floor_wide + meas_mats 两视图）：
  地毯     1.358 × 1.738 m, angle 86.2°, center (-0.389, 0.524)
  泡沫垫   2.609 × 1.083 m, angle 87.8°, center (1.127, 0.627)
  字母垫   可见轮廓复测
  积木盒   可见轮廓复测

下面 QUAD 常量已经换成**部件本地系**（世界 → 本地 = Rz(+1.2°)，见 `room_yaw_deg`）。
参考图里地毯是 10 条竖条纹（红/灰/黑/鲑/棕/绿/橙/黄/灰/黑），带金色包边。
"""
from math import atan2, cos, radians, sin, tau

import bpy
from mathutils import Vector

import scene_helpers
from _detail import add_rings, bevel, face_uv, pbr, rounded_boxes, subdiv, tubes
from _geom import mesh_from

import materials
from seams import EAST_WALL_X, NORTH_WALL_Y, SOFFIT_Z
from shell import SKIRT_T

# 2026-12-06 重测（`tools/footprint_z0.py`，meas_floor_wide + meas_mats 两视图）
# 世界 → 本地 = Rz(-1.2°) 转换
# 缩小避免与墙/踢脚线穿模（贴面接触在 BVH 审计中算穿模）
# 地毯: 1.358 × 1.738 m, angle 86.2°, center (-0.389, 0.524)
RUG_QUAD = ((0.411, -0.173), (0.498, 1.155), (-1.202, 1.266), (-1.289, -0.063))
# 泡沫垫: 2.609 × 1.083 m, angle 87.8°, center (1.127, 0.627)
# 缩小到 y <= 1.70（房间 Y1=1.72，踢脚线在 Y1-0.015=1.705，泡沫垫留 5mm 缝）
MAT_QUAD = ((1.608, -0.785), (1.704, 1.659), (0.691, 1.700), (0.594, -0.745))

# 条纹颜色（东 → 西）。来源：meas_floor_wide v=280 一行采样，见 TASKS §L
RUG_BANDS = ["rug.black", "rug.grey", "rug.yellow", "rug.orange", "rug.green",
             "rug.tan", "rug.salmon", "rug.black", "rug.grey", "rug.red"]

MAT_TILES = ["mat.pink", "mat.lavender", "mat.blue", "mat.peach", "mat.cream"]
MAT_TILE_N = (8, 4)        # 沿长边 8 格、短边 4 格（实测 2.57 x 1.14 m，约 0.31 m 一格）

TAB = (0.97, 1.52, -0.30, 0.15)       # 儿童桌 x0,x1,y0,y1
TAB_TOP = 0.50
CHAIR_A = (1.05, 1.35, -0.65, -0.35)
CHAIR_B = (1.05, 1.35, 0.22, 0.52)
# 黄袋横截面 (x, 中心 y, 中心 z, y 半径, z 半径)，世界系 m。
# 黄袋：西角、南桌、西北总览与俯视的 SAM2 轮廓及深度拟合。
# 红袋：东南/西北总览、北楼梯、北门与俯视的红色轮廓及深度拟合。
# 逐机位数据见 work/spec_batch2.json 的 beanbag.*.silhouette。
BAG_Y = (
    (-0.9222, -1.2777, 0.2197, 0.0000, 0.0000),
    (-0.9171, -1.2788, 0.2184, 0.0261, 0.0262),
    (-0.9021, -1.2820, 0.2147, 0.0532, 0.0532),
    (-0.8775, -1.2873, 0.2088, 0.0820, 0.0814),
    (-0.8442, -1.2946, 0.2015, 0.1120, 0.1099),
    (-0.8031, -1.3042, 0.1942, 0.1407, 0.1352),
    (-0.7555, -1.3164, 0.1895, 0.1629, 0.1504),
    (-0.7028, -1.3318, 0.1898, 0.1722, 0.1480),
    (-0.6467, -1.3515, 0.1936, 0.1698, 0.1336),
    (-0.5888, -1.3765, 0.1973, 0.1633, 0.1236),
    (-0.5309, -1.4065, 0.1972, 0.1602, 0.1311),
    (-0.4747, -1.4354, 0.1949, 0.1584, 0.1452),
    (-0.4221, -1.4570, 0.1929, 0.1530, 0.1504),
    (-0.3745, -1.4687, 0.1924, 0.1410, 0.1401),
    (-0.3334, -1.4739, 0.1929, 0.1222, 0.1191),
    (-0.3000, -1.4759, 0.1938, 0.0975, 0.0923),
    (-0.2755, -1.4766, 0.1946, 0.0679, 0.0627),
    (-0.2604, -1.4769, 0.1952, 0.0348, 0.0317),
    (-0.2554, -1.4770, 0.1953, 0.0000, 0.0000),
)
BAG_R_ANGLE = -0.117809  # 俯视与多视角轮廓共同拟合的横截面朝向，单位 rad。
# 红袋水平截面 (z, 中心 x, 中心 y, 长轴半径, 短轴半径)，世界系 m。
BAG_R = (
    (0.0140, 0.7500, 0.7947, 0.3337, 0.2715),
    (0.0400, 0.7397, 0.8243, 0.3454, 0.3157),
    (0.0541, 0.7379, 0.8367, 0.3510, 0.3342),
    (0.0660, 0.7398, 0.8439, 0.3549, 0.3451),
    (0.0921, 0.7488, 0.8523, 0.3599, 0.3552),
    (0.1160, 0.7524, 0.8572, 0.3584, 0.3529),
    (0.1181, 0.7521, 0.8577, 0.3580, 0.3523),
    (0.1441, 0.7411, 0.8672, 0.3480, 0.3425),
    (0.1701, 0.7278, 0.8820, 0.3324, 0.3275),
    (0.1816, 0.7255, 0.8901, 0.3245, 0.3195),
    (0.1961, 0.7277, 0.9018, 0.3141, 0.3083),
    (0.2222, 0.7397, 0.9256, 0.2945, 0.2832),
    (0.2482, 0.7491, 0.9516, 0.2730, 0.2485),
    (0.2508, 0.7494, 0.9543, 0.2708, 0.2443),
    (0.2742, 0.7452, 0.9773, 0.2487, 0.2021),
    (0.3002, 0.7407, 0.9963, 0.2164, 0.1543),
    (0.3091, 0.7427, 0.9999, 0.2025, 0.1403),
    (0.3262, 0.7549, 1.0016, 0.1710, 0.1170),
    (0.3523, 0.7886, 0.9925, 0.1190, 0.0755),
    (0.3528, 0.7894, 0.9922, 0.1180, 0.0744),
    (0.3783, 0.8311, 0.9735, 0.0714, 0.0091),
)

# ref_overview_nw / ref_south_desk 罩口三角化，转本地系。罩顶取 NW 深度，
# 两个遮挡的罩顶沿相邻灯罩估算。每项为罩口中心、罩顶中心、罩口直径。
LAMP_SHADES = (
    ((-0.197, -1.137, 2.246), (-0.244, -1.151, 2.405), 0.118),
    ((-0.176, -1.247, 2.198), (-0.191, -1.241, 2.351), 0.113),
    ((-0.290, -1.198, 2.176), (-0.316, -1.150, 2.325), 0.122),
    ((-0.237, -1.343, 2.160), (-0.253, -1.332, 2.313), 0.123),
    ((-0.374, -1.241, 2.228), (-0.310, -1.243, 2.388), 0.118),
)
LAMP_ANCHOR = (-0.370, -0.958, 2.45)  # ref_overview_nw 吊线汇合，射线 ∩ 吊顶 z=2.45

# meas_floor_wide / meas_mats 射线 ∩ z=0，取两视图平均后转本地系。
PUZZLE_QUAD = ((-1.161, 0.241), (-0.942, 0.287), (-0.861, 0.003), (-1.084, -0.060))
BLOCK_BOX_QUAD = ((-0.703, 0.603), (-0.578, 0.741), (-0.474, 0.644), (-0.606, 0.508))


def _quad_plate(name, quad, z0, z1, mat, col, zone):
    """Extrude a convex or concave footprint, preserving the support height."""
    n = len(quad)
    verts = [(x, y, z) for z in (z0, z1) for x, y in quad]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    return face_uv(mesh_from(name, verts, faces, mat, col, zone))


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _striped_rug(col, zone):
    # Tuck the north edge around the left standing-desk foot (x=-0.245..-0.195,
    # y>=1.180 in north_wall.py). The rest of the measured perimeter is retained.
    def footprint(t0, t1, v0, v1, clearance):
        def at(t, v):
            return _lerp(_lerp(RUG_QUAD[0], RUG_QUAD[3], t),
                         _lerp(RUG_QUAD[1], RUG_QUAD[2], t), v)

        left, right = -0.245 - clearance, -0.195 + clearance
        start_x, _ = at(0.0, v1)
        end_x, _ = at(1.0, v1)
        breaks = [(x - start_x) / (end_x - start_x) for x in (right, left)]
        ts = [t0] + [t for t in breaks if t0 < t < t1] + [t1]
        top = []
        for a, b in zip(ts, ts[1:]):
            recessed = breaks[0] <= (a + b) / 2 <= breaks[1]
            for t in (a, b):
                x, y = at(t, v1)
                point = (x, min(y, 1.180 - clearance) if recessed else y)
                if not top or top[-1] != point:
                    top.append(point)
        return [at(t0, v0), at(t1, v0), *reversed(top)]

    edge = _quad_plate("Floor_RugEdge", footprint(0, 1, 0, 1, 0.003), 0.0, 0.011,
                       pbr("rug.edge", "cloth", 0.28), col, zone)
    bevel(edge, 0.0009)
    indices = {}
    n = len(RUG_BANDS)
    for k, key in enumerate(RUG_BANDS):
        color = key.split(".")[1]
        index = indices.get(color, 0)
        indices[color] = index + 1
        q = footprint(0.007 + 0.986 * k / n, 0.007 + 0.986 * (k + 1) / n,
                      0.009, 0.991, 0.013)
        _quad_plate(f"Floor_Rug_{color}_{index}", q, 0.011, 0.0125,
                    pbr(key, "cloth", 0.28), col, zone)


def _foam_mat(col, zone):
    # Clip only the corners that run into the skirting. Keep the measured tile grid.
    a, b, c, d = [(min(x, EAST_WALL_X - SKIRT_T - 0.002),
                   min(y, NORTH_WALL_Y - SKIRT_T - 0.002)) for x, y in MAT_QUAD]
    nu, nv = MAT_TILE_N
    _quad_plate("Floor_FoamMatBase", (a, b, c, d), 0.0, 0.009,
                materials.get("mat.cream"), col, zone)

    def p(u, v):
        return _lerp(_lerp(a, b, u), _lerp(d, c, u), v)

    # The reference resolves a few glyphs only. The complete layout is an approximation.
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZABCDEF"
    for i in range(nu):
        for j in range(nv):
            u0, u1 = (i + 0.005) / nu, (i + 0.995) / nu
            v0, v1 = (j + 0.005) / nv, (j + 0.995) / nv
            q = (p(u0, v0), p(u1, v0), p(u1, v1), p(u0, v1))
            index = (i * 3 + j) % len(MAT_TILES)
            tile = _quad_plate(f"Floor_FoamMat_{i}_{j}", q, 0.009, 0.0125,
                               materials.get(MAT_TILES[index]), col, zone)
            bevel(tile, 0.00065)
            glyph = bpy.data.curves.new(f"MatGlyph_{i}_{j}", "FONT")
            glyph.body = letters[i * nv + j]
            glyph.align_x, glyph.align_y = "CENTER", "CENTER"
            glyph.size = 0.225
            glyph.extrude = 0.00015
            glyph.resolution_u = 4
            symbol = bpy.data.objects.new(f"Floor_FoamLetter_{i}_{j}", glyph)
            col.objects.link(symbol)
            symbol.parent = zone
            symbol.location = (*p((u0 + u1) / 2, (v0 + v1) / 2), 0.01265)
            symbol.rotation_euler.z = atan2(q[1][1] - q[0][1], q[1][0] - q[0][0])
            glyph.materials.append(materials.get(MAT_TILES[(index + 2) % len(MAT_TILES)]))


def _table(col, zone):
    x0, x1, y0, y1 = TAB
    mat = pbr("wood.desk_top", "wood", 0.86)
    rounded_boxes("Floor_KidsTable", [((x0, y0, TAB_TOP), (x1, y1, TAB_TOP + 0.035))],
                  mat, col, zone, 0.020, grain=0)
    legs = []
    for lx in (x0 + 0.03, x1 - 0.06):
        for ly in (y0 + 0.03, y1 - 0.06):
            legs.append(((lx, ly, 0.0125), (lx + 0.03, ly + 0.03, TAB_TOP)))
    rounded_boxes("Floor_KidsTableLegs", legs, mat, col, zone, 0.004, grain=2)


def _chair(box, name, col, zone):
    x0, x1, y0, y1 = box
    seat_z = 0.26
    cloth = pbr("fabric.curtain_beige", "cloth", 0.30, color=(0.65, 0.47, 0.28))
    metal = pbr("metal.hardware_satin", "metal", 0.50)
    rounded_boxes(name + "Frame", [
        ((x0, y0, seat_z), (x1, y1, seat_z + 0.03)),
        ((x0, y1 - 0.03, seat_z + 0.03), (x1, y1, seat_z + 0.30)),
    ], cloth, col, zone, 0.019)
    paths = []
    for x in (x0 + 0.035, x1 - 0.035):
        paths.append(([(x, y0 + 0.035, 0.0125), (x, y0 + 0.035, seat_z + 0.008)], 0.015))
        # Continuous rear posts carry the upholstered back through the seat.
        paths.append(([(x, y1 - 0.035, 0.0125), (x, y1 - 0.035, seat_z - 0.025),
                       (x, y1 - 0.016, seat_z + 0.047), (x, y1 - 0.016, seat_z + 0.26)], 0.011))
        paths.append(([(x, y0 + 0.035, seat_z - 0.006),
                       (x, y1 - 0.035, seat_z - 0.006)], 0.010))
    tubes(name + "Legs", paths, metal, col, zone, sides=16)


def _yellow_bag(col, zone):
    # 相机世界系转到 room 局部系，装配时 SCENE_ROOT 旋回 -1.2°。
    c, s = cos(radians(1.2)), sin(radians(1.2))
    count = 32
    angles = [tau * i / count for i in range(count)]
    rings = []
    for x, y, z, ry, rz in BAG_Y[1:-1]:
        ring = []
        for angle in angles:
            ease = min(1.0, ry / 0.08)
            fold = 1.0 - ease * (0.028 * (1 + cos(7 * angle + 19 * x)) ** 2
                                 + 0.016 * (1 + sin(12 * angle - 31 * x)))
            yy = y + ry * fold * cos(angle)
            zz = z + rz * fold * sin(angle)
            # Bring only the underside to the floor. The depth-derived side/top stay anchored.
            if sin(angle) < -0.5:
                zz = max(0.0, zz - 0.070 * ease * (max(0.0, -sin(angle) - 0.5) * 2) ** 2)
            ring.append((c * x - s * yy, s * x + c * yy, zz))
        rings.append(ring)

    verts, faces = [], []
    add_rings(verts, faces, rings)
    faces = faces[:-2]
    for (x, y, z, _, _), start in ((BAG_Y[0], 0), (BAG_Y[-1], len(verts) - count)):
        tip = len(verts)
        verts.append((c * x - s * y, s * x + c * y, z))
        faces.extend((tip, start + i, start + (i + 1) % count) for i in range(count))
    subdiv(face_uv(mesh_from("Floor_BeanbagYellow", verts, faces,
                             pbr("toy.yellow", "cloth", 0.33), col, zone)))


def _red_bag(col, zone):
    # z=0.014 m 平底依据地毯和字母垫的 0.0125 m 装配顶面留缝。
    yaw = radians(1.2)
    c, s = cos(yaw), sin(yaw)
    ca, sa = cos(BAG_R_ANGLE + yaw), sin(BAG_R_ANGLE + yaw)
    angles = [tau * i / 32 for i in range(32)]
    rings = []
    for z, x, y, rx, ry in BAG_R:
        cx, cy = c * x - s * y, s * x + c * y
        ring = []
        for a in angles:
            ease = min(1.0, (z - BAG_R[0][0]) / 0.075)
            fold = 1.0 - ease * (0.025 * (1 + cos(9 * a - 20 * z)) ** 2
                                 + 0.012 * (1 + sin(14 * a + 18 * z)))
            xx = cx + fold * (ca * rx * cos(a) - sa * ry * sin(a))
            yy = cy + fold * (sa * rx * cos(a) + ca * ry * sin(a))
            # North_DeskFrame 前腿在局部 x=0.505..0.555、y≥1.180。
            # 袋面在该处内凹，向两侧平滑过渡。
            leg_clearance = 1.176 + 24 * max(0.0, abs(xx - 0.53) - 0.064) ** 2
            ring.append((xx, min(yy, leg_clearance), 0.0125 if z == BAG_R[0][0] else z))
        rings.append(ring)
    verts, faces = [], []
    add_rings(verts, faces, rings)
    subdiv(face_uv(mesh_from("Floor_BeanbagRed", verts, faces,
                             pbr("toy.red", "cloth", 0.32), col, zone)))


def _circle(center, radius, count):
    x, y, z = center
    return [(x + radius * cos(tau * i / count), y + radius * sin(tau * i / count), z)
            for i in range(count)]


def _pendants(col, zone):
    glass_verts, glass_faces = [], []
    frame_verts, frame_faces = [], []
    cords = []
    ax, ay, az = LAMP_ANCHOR
    for i, (rim, tip, diameter) in enumerate(LAMP_SHADES):
        inner_tip = (tip[0], tip[1], tip[2] - 0.004)
        r = diameter / 2
        # The lips occupy the original outer diameter. The shade is open underneath.
        add_rings(glass_verts, glass_faces, [
            _circle(tip, 0.018, 32), _circle(rim, r - 0.0015, 32),
            _circle(rim, r - 0.004, 32), _circle(inner_tip, 0.015, 32),
        ])
        rim_high = Vector(rim).lerp(Vector(tip), 0.025)
        add_rings(frame_verts, frame_faces, [
            _circle(rim, r, 32), _circle(rim_high, r - 0.0015, 32),
            _circle(rim_high, r - 0.003, 32), _circle(rim, r - 0.003, 32),
        ], caps=False, loop=True)
        add_rings(frame_verts, frame_faces, [
            _circle(tip, 0.0125, 16), _circle((tip[0], tip[1], tip[2] + 0.008), 0.011, 16),
        ])
        anchor = (ax + 0.009 * cos(tau * i / len(LAMP_SHADES)),
                  ay + 0.009 * sin(tau * i / len(LAMP_SHADES)), az - 0.004)
        cords.append(([tip, anchor], 0.0018))
    # The five cords meet a compact canopy flush with the soffit underside.
    mount_z = min(az, SOFFIT_Z)
    add_rings(frame_verts, frame_faces, [
        _circle((ax, ay, mount_z - 0.009), 0.018, 24),
        _circle((ax, ay, mount_z - 0.002), 0.022, 24),
        _circle((ax, ay, mount_z), 0.022, 24),
    ])
    glass = scene_helpers.make_pbr_material("detail.glass.frosted", (0.96, 0.94, 0.89), 0.31)
    shader = glass.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Transmission Weight"].default_value = 0.62
    shader.inputs["IOR"].default_value = 1.46
    for name, verts, faces, mat in (
        ("Floor_PendantLights", glass_verts, glass_faces, glass),
        ("Floor_PendantFrames", frame_verts, frame_faces, pbr("metal.hardware_satin", "metal", 0.50)),
    ):
        obj = face_uv(mesh_from(name, verts, faces, mat, col, zone))
        for face in obj.data.polygons:
            face.use_smooth = len(face.vertices) == 4
    tubes("Floor_PendantCords", cords, materials.get("paint.joinery_satin"), col, zone)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("floor_items")
    zone = scene_helpers.make_zone_root("floor_items", col, cfg, "room", parent=root)

    _striped_rug(col, zone)
    _foam_mat(col, zone)
    _table(col, zone)
    _chair(CHAIR_A, "Floor_ChairA", col, zone)
    _chair(CHAIR_B, "Floor_ChairB", col, zone)
    _yellow_bag(col, zone)
    _red_bag(col, zone)

    _pendants(col, zone)

    # 俯视图只定平面轮廓。厚度按可见薄拼板 / 浅盒近似，底面落在条纹顶面。
    _quad_plate("Floor_LetterPuzzle", PUZZLE_QUAD, 0.0125, 0.027,
                pbr("wood.desk_top", "wood", 0.86), col, zone)
    _quad_plate("Floor_BlockBox", BLOCK_BOX_QUAD, 0.0125, 0.068,
                materials.get("mat.cream"), col, zone)

    return zone
