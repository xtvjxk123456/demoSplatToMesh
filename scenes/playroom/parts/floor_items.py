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
from math import atan2, cos, exp, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

import scene_helpers
from _detail import add_rings, bevel, face_uv, pbr, rounded_boxes, subdiv, tubes
from _geom import mesh_from
from _kids_toys import build_toys
from _foam_tiles import build_foam_tiles
from _cushions import build_cushions
from _desk_props import build_desk_props
from _rug_toys import build_rug_toys
from _south_toys import build_south_toys

import materials
from seams import SOFFIT_Z

# 两个校准俯视机位的外边与十条色带拟合。详见 work/rug_footprint_refit.json。
RUG_QUAD = ((0.6074, -0.1789), (0.6670, 1.1163), (-1.2435, 1.2043), (-1.3031, -0.0909))

# 条纹颜色（东 → 西）。来源：meas_floor_wide v=280 一行采样，见 TASKS §L
RUG_BANDS = ["rug.black", "rug.grey", "rug.yellow", "rug.orange", "rug.green",
             "rug.tan", "rug.salmon", "rug.black", "rug.grey", "rug.red"]

# 儿童桌：三个近景的原图角点三角化，见 work/kids_table_landmarks.json。
TAB = (-0.235, 0.235, -0.308, 0.308)  # 桌面本地 x0,x1,y0,y1
TAB_CENTER = (1.322, -0.135)
TAB_YAW = -0.041
TAB_TOP = 0.486
# 三个近景中的椅背端点和座板。面向桌子：A 从西侧入座，B 从东侧入座。
CHAIR_A = (1.165, -0.233, radians(-87), 0.305)
CHAIR_B = (1.440, 0.330, radians(90), 0.279)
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
    # 双视图轮廓位于修订后的桌脚前方，地毯边沿可以连续铺设。
    def footprint(t0, t1, v0, v1):
        def at(t, v):
            return _lerp(_lerp(RUG_QUAD[0], RUG_QUAD[3], t),
                         _lerp(RUG_QUAD[1], RUG_QUAD[2], t), v)

        return [at(t0, v0), at(t1, v0), at(t1, v1), at(t0, v1)]

    origin = Vector(RUG_QUAD[0])
    across = (origin - Vector(RUG_QUAD[3])).normalized()
    along = Vector((-across.y, across.x))

    def panel(name, quad, z0, z1, key):
        # 顶面沿地毯长短轴共用米制坐标。底面和周边各自使用独立 UV 岛。
        obj = _quad_plate(name, quad, z0, z1, pbr(key, "cloth", 0.28), col, zone)
        mesh = obj.data
        uv = mesh.uv_layers.active.data
        perimeter = [0.0]
        n = len(quad)
        for i, point in enumerate(quad):
            perimeter.append(perimeter[-1] + (Vector(quad[(i + 1) % n]) - Vector(point)).length)
        for face in mesh.polygons:
            if abs(face.normal.z) > 0.5:
                for loop in face.loop_indices:
                    co = mesh.vertices[mesh.loops[loop].vertex_index].co.xy - origin
                    u, v = co.dot(across), co.dot(along)
                    uv[loop].uv = (u, v) if face.normal.z > 0 else (-u, v - 3.0)
                continue
            start, end = sorted({i % n for i in face.vertices})
            if end - start != 1:
                start = end
            for loop in face.loop_indices:
                vertex = mesh.vertices[mesh.loops[loop].vertex_index]
                u = perimeter[start + (vertex.index % n != start)]
                uv[loop].uv = (u, -0.1 + vertex.co.z - z0)
        return obj

    edge = panel("Floor_RugEdge", footprint(0, 1, 0, 1), 0.0, 0.011, "rug.edge")
    bevel(edge, 0.0009)
    indices = {}
    n = len(RUG_BANDS)
    for k, key in enumerate(RUG_BANDS):
        color = key.split(".")[1]
        index = indices.get(color, 0)
        indices[color] = index + 1
        q = footprint(0.007 + 0.986 * k / n, 0.007 + 0.986 * (k + 1) / n,
                      0.009, 0.991)
        band = panel(f"Floor_Rug_{color}_{index}", q, 0.011, 0.0125, key)
        # 三角化保留桌脚凹口，再细分条纹网格。PBR 贴图提供织物微纹理。
        bm = bmesh.new()
        bm.from_mesh(band.data)
        caps = [face for face in bm.faces if abs(face.normal.z) > 0.5]
        bmesh.ops.triangulate(bm, faces=caps)
        edges = [edge for edge in bm.edges if abs(edge.verts[0].co.z - edge.verts[1].co.z) < 1e-6]
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=5, use_grid_fill=True)
        bm.to_mesh(band.data)
        bm.free()
        band.data.update()


def _rug_puzzle_and_box(col, zone):
    # 标定俯视的四行字母积木顺序与颜色。保留分件，轮廓用圆润粗体近似。
    plywood = pbr("wood.desk_top", "wood", 0.86)
    board = _quad_plate("Floor_LetterPuzzle", PUZZLE_QUAD, .0125, .023, plywood, col, zone)
    bevel(board, .0015)
    shades = {name: scene_helpers.make_pbr_material("puzzle." + name, rgb, .55)
              for name, rgb in {
                  "r": (.59, .070, .047), "p": (.72, .133, .252), "g": (.27, .52, .084),
                  "b": (.17, .31, .56), "y": (.90, .68, .031), "o": (.88, .39, .071),
              }.items()}
    p0, p1, p2, p3 = map(Vector, PUZZLE_QUAD)
    to_right = (p0-p3).normalized()
    angle = atan2(to_right.y, to_right.x)
    for row, (letters, colors) in enumerate((("ABCDEFG", "rgbypor"), ("HIJKLMN", "gpyrobg"),
                                            ("OPQRSTU", "orpbygp"), ("VWXYZ", "bygro"))):
        v = (row + .5) / 4
        for col_idx, (letter, shade) in enumerate(zip(letters, colors)):
            u = (col_idx + .5) / 5 if row == 3 else (col_idx + .5) / 7
            pt = p3.lerp(p2, v).lerp(p0.lerp(p1, v), u)
            glyph = bpy.data.curves.new(f"PuzzleLetter{letter}", "FONT")
            glyph.body = letter
            glyph.align_x = "CENTER"
            glyph.align_y = "CENTER"
            glyph.size = .052
            glyph.offset = .0034
            glyph.extrude = .0024
            glyph.bevel_depth = .00045
            glyph.materials.append(shades[shade])
            obj = bpy.data.objects.new(f"Floor_PuzzleLetter_{letter}", glyph)
            col.objects.link(obj)
            obj.parent = zone
            obj.location = (*pt, .0255)
            obj.rotation_euler.z = angle

    # 盒盖的可见图案来自同机位俯视，盒身上的字样没有清晰可读的证据。
    body = materials.get("mat.cream")
    box = _quad_plate("Floor_BlockBox", BLOCK_BOX_QUAD, .0125, .068, body, col, zone)
    cover = scene_helpers.make_pbr_material("paper.playroom.block_box", (.83, .72, .58), .63)
    tree = cover.node_tree
    texture = tree.nodes.new("ShaderNodeTexImage")
    path = Path(__file__).resolve().parents[1] / "data/detail_decals/rug_block_box.png"
    texture.image = bpy.data.images.load(str(path), check_existing=True)
    tree.links.new(texture.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])
    box.data.materials.append(cover)
    uv = box.data.uv_layers.active.data
    for face in box.data.polygons:
        if face.normal.z > .99:
            face.material_index = 1
            for loop in face.loop_indices:
                vertex = box.data.loops[loop].vertex_index % 4
                uv[loop].uv = ((0, 1), (1, 1), (1, 0), (0, 0))[vertex]
    bevel(box, .0015)


def _table(col, zone):
    x0, x1, y0, y1 = TAB
    mat = pbr("wood.kids_table", "wood", 0.24)
    pose = Matrix.Translation((*TAB_CENTER, 0.0)) @ Matrix.Rotation(TAB_YAW, 4, "Z")
    inset, h = 0.012, 0.036
    trim = [((x0, y0, TAB_TOP - h), (x0 + inset, y1, TAB_TOP)),
            ((x1 - inset, y0, TAB_TOP - h), (x1, y1, TAB_TOP)),
            ((x0 + inset, y0, TAB_TOP - h), (x1 - inset, y0 + inset, TAB_TOP)),
            ((x0 + inset, y1 - inset, TAB_TOP - h), (x1 - inset, y1, TAB_TOP))]
    top = rounded_boxes("Floor_KidsTable", trim, mat, col, zone, 0.003, grain=1)
    top.matrix_basis = pose
    surface = rounded_boxes("Floor_KidsTableInset", [
        ((x0 + inset, y0 + inset, TAB_TOP - 0.021), (x1 - inset, y1 - inset, TAB_TOP - 0.010)),
    ], materials.get("paint.joinery_satin"), col, zone, 0.002)
    surface.matrix_basis = pose
    legs = []
    for lx in (x0 + 0.014, x1 - 0.049):
        for ly in (y0 + 0.014, y1 - 0.049):
            legs.append(((lx, ly, 0.0125), (lx + 0.035, ly + 0.035, TAB_TOP - 0.024)))
    legs = rounded_boxes("Floor_KidsTableLegs", legs, mat, col, zone, 0.004, grain=2)
    legs.matrix_basis = pose
    build_toys(col, zone, TAB_TOP - 0.010)


def _chair(spec, name, col, zone):
    cx, cy, yaw, seat = spec
    pose = Matrix.Translation((cx, cy, 0)) @ Matrix.Rotation(yaw, 4, "Z")
    half_w, half_d = .134, .137
    rail, back = .027, .517
    wood = pbr("wood.kids_table", "wood", .24)
    frame = [((-half_w, -half_d + rail, seat - .041), (-half_w + rail, half_d - rail, seat)),
             ((half_w - rail, -half_d + rail, seat - .041), (half_w, half_d - rail, seat)),
             ((-half_w + rail, -half_d, seat - .041), (half_w - rail, -half_d + rail, seat)),
             ((-half_w + rail, half_d - rail, seat - .041), (half_w - rail, half_d, seat)),
             ((-half_w + rail, -half_d, back - .050), (half_w - rail, -half_d + .019, back - .008))]
    obj = rounded_boxes(name + "Frame", frame, wood, col, zone, .004, grain=0)
    obj.matrix_basis = pose
    legs = []
    for x in (-half_w, half_w - rail):
        legs.append(((x, -half_d, .0125), (x + rail, -half_d + rail, back)))
        legs.append(((x, half_d - rail, .0125), (x + rail, half_d, seat)))
    obj = rounded_boxes(name + "Legs", legs, wood, col, zone, .004, grain=2)
    obj.matrix_basis = pose
    obj = rounded_boxes(name + "Seat", [((-half_w + rail, -half_d + rail, seat - .014),
                        (half_w - rail, half_d - rail, seat - .002))],
                        materials.get("paint.joinery_satin"), col, zone, .003)
    obj.matrix_basis = pose


def _bag_surface(name, verts, faces, count, sections, mat, col, zone):
    obj = mesh_from(name, verts, faces, mat, col, zone)
    mesh = obj.data
    uv = mesh.uv_layers.new(name="UVMap").data
    station = [section[0] - sections[0][0] for section in sections]
    width = tau * max((a + b) / 2 for _, _, _, a, b in sections)
    pointed = sections[0][-1] == 0.0
    rows = station[1:-1] if pointed else station
    ring_size = len(rows) * count
    # 侧面按角度展开，在首列切缝。黄袋两端并入同一 UV 岛，红袋端面单独投影。
    for face in mesh.polygons:
        if len(face.vertices) == count:
            offset = -2.0 if face.vertices[0] < count else -4.0
            for i in face.loop_indices:
                co = mesh.vertices[mesh.loops[i].vertex_index].co
                uv[i].uv = (co.x, co.y + offset)
            continue
        columns = [v % count for v in face.vertices if v < ring_size]
        wraps = 0 in columns and count - 1 in columns
        if wraps:
            columns = [count if column == 0 else column for column in columns]
        for i in face.loop_indices:
            vertex = mesh.loops[i].vertex_index
            if vertex >= ring_size:
                column = sum(columns) / len(columns)
                v = station[0] if vertex == ring_size else station[-1]
            else:
                row, column = divmod(vertex, count)
                if wraps and column == 0:
                    column = count
                v = rows[row]
            uv[i].uv = (width * column / count, v)
    return subdiv(obj)


def _crease(angle, along, phase, center, spread, slope):
    # 斜褶沿布面逐渐变浅。落点参考大轮廓，细节为建模近似。
    distance = (along - center) / spread
    across = sin((angle - phase - slope * distance) / 2) / 0.15
    return exp(-across ** 2 - distance ** 2)


def _yellow_bag(col, zone):
    # 世界系转为 room 本地系，装配时 SCENE_ROOT 旋回 -1.2°。
    c, s = cos(radians(1.2)), sin(radians(1.2))
    count = 40
    angles = [tau * i / count for i in range(count)]
    rings = []
    for x, y, z, ry, rz in BAG_Y[1:-1]:
        ring = []
        for angle in angles:
            ease = min(1.0, ry / 0.08)
            fold = 1.0 - ease * (0.024 + 0.051 * _crease(angle, x, 0.85, -0.66, 0.12, 0.42)
                                 + 0.060 * _crease(angle, x, 2.42, -0.51, 0.12, -0.50)
                                 + 0.044 * _crease(angle, x, -0.30, -0.43, 0.14, 0.28))
            yy = y + ry * fold * cos(angle)
            zz = z + rz * fold * sin(angle)
            # 底部压平贴地，顶面和侧面沿用深度拟合截面。
            if sin(angle) < -0.5:
                zz = max(0.0, zz - 0.070 * ease * (max(0.0, -sin(angle) - 0.5) * 2) ** 2)
            ring.append((c * x - s * yy, s * x + c * yy, zz))
        rings.append(ring)

    verts, faces = [], []
    add_rings(verts, faces, rings, caps=False)
    for (x, y, z, _, _), start in ((BAG_Y[0], 0), (BAG_Y[-1], len(verts) - count)):
        tip = len(verts)
        verts.append((c * x - s * y, s * x + c * y, z))
        faces.extend((tip, start + i, start + (i + 1) % count) for i in range(count))
    _bag_surface("Floor_BeanbagYellow", verts, faces, count, BAG_Y,
                 pbr("toy.yellow", "cloth", 0.33), col, zone)


def _red_bag(col, zone):
    # 袋底沿用泡沫垫装配顶面高度。
    yaw = radians(1.2)
    c, s = cos(yaw), sin(yaw)
    ca, sa = cos(BAG_R_ANGLE + yaw), sin(BAG_R_ANGLE + yaw)
    count = 40
    angles = [tau * i / count for i in range(count)]
    rings = []
    for z, x, y, rx, ry in BAG_R:
        cx, cy = c * x - s * y, s * x + c * y
        ring = []
        for a in angles:
            ease = min(1.0, (z - BAG_R[0][0]) / 0.075)
            fold = 1.0 - ease * (0.029 + 0.038 * _crease(a, z, -1.42, 0.27, 0.10, 0.38)
                                 + 0.035 * _crease(a, z, -2.15, 0.22, 0.095, -0.35)
                                 + 0.032 * _crease(a, z, 0.45, 0.16, 0.085, -0.43))
            xx = cx + fold * (ca * rx * cos(a) - sa * ry * sin(a))
            yy = cy + fold * (sa * rx * cos(a) + ca * ry * sin(a))
            # 与 North_DeskFrame 前腿保持原有避让，局部 x=0.505..0.555、y≥1.180。
            leg_clearance = 1.176 + 24 * max(0.0, abs(xx - 0.53) - 0.064) ** 2
            ring.append((xx, min(yy, leg_clearance), 0.0125 if z == BAG_R[0][0] else z))
        rings.append(ring)
    verts, faces = [], []
    add_rings(verts, faces, rings)
    _bag_surface("Floor_BeanbagRed", verts, faces, count, BAG_R,
                 pbr("toy.red", "cloth", 0.32), col, zone)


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
    glass = scene_helpers.make_pbr_material("detail.glass.frosted", (0.96, 0.88, 0.74), 0.49)
    rim_mat = scene_helpers.make_pbr_material("detail.pendant.ivory_trim", (0.88, 0.81, 0.68), 0.50)
    shader = glass.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Transmission Weight"].default_value = 0.08
    shader.inputs["IOR"].default_value = 1.46
    for name, verts, faces, mat in (
        ("Floor_PendantLights", glass_verts, glass_faces, glass),
        ("Floor_PendantFrames", frame_verts, frame_faces, rim_mat),
    ):
        obj = face_uv(mesh_from(name, verts, faces, mat, col, zone))
        for face in obj.data.polygons:
            face.use_smooth = len(face.vertices) == 4
    tubes("Floor_PendantCords", cords, materials.get("paint.joinery_satin"), col, zone)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("floor_items")
    zone = scene_helpers.make_zone_root("floor_items", col, cfg, "room", parent=root)

    _striped_rug(col, zone)
    build_foam_tiles(col, zone)
    build_cushions(col, zone)
    build_desk_props(col, zone, cfg)
    build_rug_toys(col, zone)
    build_south_toys(col, zone)
    _table(col, zone)
    _chair(CHAIR_A, "Floor_ChairA", col, zone)
    _chair(CHAIR_B, "Floor_ChairB", col, zone)
    _yellow_bag(col, zone)
    _red_bag(col, zone)

    _pendants(col, zone)

    _rug_puzzle_and_box(col, zone)

    return zone
