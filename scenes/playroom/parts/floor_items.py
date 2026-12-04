"""floor_items：地面与软装——条纹地毯、字母泡沫垫、儿童桌、两把椅子、两个豆袋、五盏吊灯。

位置来自 2026-12-03 的分割/深度测量（与 work/detected_boxes.json 同源）：
  儿童桌   x[ 0.97, 1.52] y[-0.30, 0.15] 台面 z 0.50..0.54
  椅子     x[ 1.05, 1.35] y[-0.65,-0.35] / y[ 0.22, 0.52]

两块垫子改成**实测四边形**（2026-12-04，`tools/footprint_z0.py`，两个俯视机位
`meas_floor_wide` / `meas_mats` 互相一致，见 `work/measure_mats.json`）：
  条纹地毯  世界 [[0.427,-0.188],[0.516,1.167],[-1.218,1.281],[-1.307,-0.075]]
            1.74 x 1.36 m，中心 (-0.39, 0.52)
  字母泡沫垫 世界 [[1.639,-0.868],[1.741,1.739],[0.660,1.782],[0.557,-0.825]]
            1.14 x 2.57 m，中心 (1.13, 0.63)；北/东边贴墙（建的时候收到局部 1.70）
下面 QUAD 常量已经换成**部件本地系**（世界 → 本地 = Rz(+1.2°)，见 `room_yaw_deg`）。
参考图里地毯是 10 条竖条纹（红/灰/黑/鲑/棕/橄榄/绿/橙/黄/灰），带金色包边。
"""
from math import cos, radians, sin, tau

import scene_helpers
from _geom import boxes, mesh_from

import materials

# 本地系四边形（顺时针：东南 → 东北 → 西北 → 西南）
# 北边各收 6cm：建模量到 y=1.178..1.255，但北墙书桌的桌腿底面在 y=1.17、z=0..1.12，
# 地毯 12mm 厚会与它相交（bvh_audit 报 block）。收 6cm 后仍与实测边差在 splat 模糊内。
RUG_QUAD = ((0.431, -0.179), (0.492, 1.118), (-1.245, 1.195), (-1.305, -0.102))
# 东边收到 1.69：实测抵到东墙（世界 1.741 → 局部 1.70），但门厅门的贴脸从 x=1.70 起、
# 凸出 2cm，垫子压上去会相交；离墙 2cm 更合理。
MAT_QUAD = ((1.657, -0.834), (1.690, 1.700), (0.623, 1.700), (0.574, -0.813))

# 条纹颜色（东 → 西）。来源：meas_floor_wide v=280 一行采样，见 TASKS §L
RUG_BANDS = ["rug.grey", "rug.yellow", "rug.orange", "rug.green", "rug.olive",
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
    """把四边形挤出成薄板（底面 z0、顶面 z1）。"""
    verts = [(x, y, z0) for x, y in quad] + [(x, y, z1) for x, y in quad]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7),
             (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return mesh_from(name, verts, faces, mat, col, zone)


def _quad_face(name, quad, z, mat, col, zone):
    """单个平面四边形（放在薄板顶上，避免重面 z-fighting）。"""
    return mesh_from(name, [(x, y, z) for x, y in quad], [(0, 1, 2, 3)], mat, col, zone)


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _striped_rug(col, zone):
    """条纹地毯：底衬（金色包边）+ 10 条竖条纹。"""
    quads = {}
    n = len(RUG_BANDS)
    for k, mat_name in enumerate(RUG_BANDS):
        t0, t1 = k / n, (k + 1) / n
        # P0→P3 与 P1→P2 是长边；条纹沿短边方向铺
        a = _lerp(RUG_QUAD[0], RUG_QUAD[3], t0)
        b = _lerp(RUG_QUAD[0], RUG_QUAD[3], t1)
        c = _lerp(RUG_QUAD[1], RUG_QUAD[2], t1)
        d = _lerp(RUG_QUAD[1], RUG_QUAD[2], t0)
        quads.setdefault(mat_name, []).append((a, b, c, d))
    _quad_plate("Floor_RugEdge", RUG_QUAD, 0.0, 0.012, materials.get("rug.edge"), col, zone)
    for mat_name, qs in quads.items():
        for i, q in enumerate(qs):
            _quad_face("Floor_Rug_%s_%d" % (mat_name.split(".")[1], i), q, 0.0125,
                       materials.get(mat_name), col, zone)


def _foam_mat(col, zone):
    """字母泡沫垫：整块底衬 + 1 格 1 个色块（字母不建，属于贴图内容）。"""
    a, b, c, d = MAT_QUAD
    nu, nv = MAT_TILE_N
    _quad_plate("Floor_FoamMatBase", MAT_QUAD, 0.0, 0.012,
                materials.get("mat.cream"), col, zone)

    def p(u, v):
        p0 = _lerp(a, b, u)
        p1 = _lerp(d, c, u)
        return _lerp(p0, p1, v)

    for i in range(nu):
        for j in range(nv):
            u0, u1 = i / nu, (i + 1) / nu
            v0, v1 = j / nv, (j + 1) / nv
            q = (p(u0, v0), p(u1, v0), p(u1, v1), p(u0, v1))
            name = MAT_TILES[(i * 3 + j) % len(MAT_TILES)]
            _quad_face("Floor_FoamMat_%d_%d" % (i, j), q, 0.0125,
                       materials.get(name), col, zone)


def _table(col, zone):
    x0, x1, y0, y1 = TAB
    mat = materials.get("wood.desk_top")
    leg = materials.get("wood.desk_top")
    boxes("Floor_KidsTable", [((x0, y0, TAB_TOP), (x1, y1, TAB_TOP + 0.035))], mat, col, zone)
    legs = []
    for lx in (x0 + 0.03, x1 - 0.06):
        for ly in (y0 + 0.03, y1 - 0.06):
            legs.append(((lx, ly, 0.0), (lx + 0.03, ly + 0.03, TAB_TOP)))
    boxes("Floor_KidsTableLegs", legs, leg, col, zone)


def _chair(box, name, col, zone):
    x0, x1, y0, y1 = box
    seat_z = 0.26
    wood = materials.get("wood.desk_top")
    boxes(name + "Frame", [
        ((x0, y0, seat_z), (x1, y1, seat_z + 0.03)),             # 座面
        ((x0, y1 - 0.03, seat_z), (x1, y1, seat_z + 0.30)),      # 靠背
    ], wood, col, zone)
    boxes(name + "Legs", [
        ((x0 + 0.02, y0 + 0.02, 0.0), (x0 + 0.05, y0 + 0.05, seat_z)),
        ((x1 - 0.05, y0 + 0.02, 0.0), (x1 - 0.02, y0 + 0.05, seat_z)),
        ((x0 + 0.02, y1 - 0.05, 0.0), (x0 + 0.05, y1 - 0.02, seat_z)),
        ((x1 - 0.05, y1 - 0.05, 0.0), (x1 - 0.02, y1 - 0.02, seat_z)),
    ], wood, col, zone)


def _yellow_bag(col, zone):
    # 相机世界系转到 room 局部系，装配时 SCENE_ROOT 旋回 -1.2°。
    c, s = cos(radians(1.2)), sin(radians(1.2))
    count = 32
    angles = [tau * i / count for i in range(count)]
    rings = []
    for x, y, z, ry, rz in BAG_Y[1:-1]:
        ring = []
        for angle in angles:
            yy = y + ry * cos(angle)
            ring.append((c * x - s * yy, s * x + c * yy, z + rz * sin(angle)))
        rings.append(ring)

    verts, faces = [], []
    _append_rings(verts, faces, rings)
    faces = faces[:-2]
    for (x, y, z, _, _), start in ((BAG_Y[0], 0), (BAG_Y[-1], len(verts) - count)):
        tip = len(verts)
        verts.append((c * x - s * y, s * x + c * y, z))
        faces.extend((tip, start + i, start + (i + 1) % count) for i in range(count))
    ob = mesh_from("Floor_BeanbagYellow", verts, faces, materials.get("toy.yellow"), col, zone)
    for face in ob.data.polygons:
        face.use_smooth = True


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
            xx = cx + ca * rx * cos(a) - sa * ry * sin(a)
            yy = cy + sa * rx * cos(a) + ca * ry * sin(a)
            # North_DeskFrame 前腿在局部 x=0.505..0.555、y≥1.180。
            # 袋面在该处内凹，向两侧平滑过渡。
            leg_clearance = 1.176 + 24 * max(0.0, abs(xx - 0.53) - 0.064) ** 2
            ring.append((xx, min(yy, leg_clearance), z))
        rings.append(ring)
    verts, faces = [], []
    _append_rings(verts, faces, rings)
    ob = mesh_from("Floor_BeanbagRed", verts, faces, materials.get("toy.red"), col, zone)
    for face in ob.data.polygons:
        face.use_smooth = len(face.vertices) == 4


def _append_rings(verts, faces, rings):
    start, n = len(verts), len(rings[0])
    for ring in rings:
        verts.extend(ring)
    for k in range(len(rings) - 1):
        a = start + k * n
        faces.extend((a + i, a + (i + 1) % n, a + n + (i + 1) % n, a + n + i)
                     for i in range(n))
    faces.append(tuple(start + i for i in reversed(range(n))))
    faces.append(tuple(len(verts) - n + i for i in range(n)))


def _circle(center, radius, count):
    x, y, z = center
    return [(x + radius * cos(tau * i / count), y + radius * sin(tau * i / count), z)
            for i in range(count)]


def _pendants(col, zone):
    shade_verts, shade_faces = [], []
    cord_verts, cord_faces = [], []
    ax, ay, az = LAMP_ANCHOR
    for i, (rim, tip, diameter) in enumerate(LAMP_SHADES):
        # 环序从外顶绕过罩口到内顶，留下朝下的空腔。
        inner_tip = (tip[0], tip[1], tip[2] - 0.004)
        _append_rings(shade_verts, shade_faces, [
            _circle(tip, 0.018, 12), _circle(rim, diameter / 2, 12),
            _circle(rim, diameter / 2 - 0.003, 12), _circle(inner_tip, 0.015, 12),
        ])
        anchor = (ax + 0.009 * cos(tau * i / len(LAMP_SHADES)),
                  ay + 0.009 * sin(tau * i / len(LAMP_SHADES)), az)
        _append_rings(cord_verts, cord_faces, [_circle(tip, 0.0018, 6), _circle(anchor, 0.0018, 6)])
    mesh_from("Floor_PendantLights", shade_verts, shade_faces,
              materials.get("paint.joinery_eggshell"), col, zone)
    mesh_from("Floor_PendantCords", cord_verts, cord_faces,
              materials.get("paint.joinery_satin"), col, zone)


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
                materials.get("wood.desk_top"), col, zone)
    _quad_plate("Floor_BlockBox", BLOCK_BOX_QUAD, 0.0125, 0.068,
                materials.get("mat.cream"), col, zone)

    return zone
