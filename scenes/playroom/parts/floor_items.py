"""floor_items：地面与软装——条纹地毯、字母泡沫垫、儿童桌、两把椅子、两个豆袋、三盏吊灯。

位置来自 2026-12-03 的分割/深度测量（与 work/detected_boxes.json 同源）：
  儿童桌   x[ 0.97, 1.52] y[-0.30, 0.15] 台面 z 0.50..0.54
  椅子     x[ 1.05, 1.35] y[-0.65,-0.35] / y[ 0.22, 0.52]
  豆袋黄   x[-0.92,-0.25] y[-1.54,-1.15] z[0.08, 0.35]
  豆袋红   x[ 0.38, 1.12] y[ 0.50, 1.23] z[0, 0.38]

两块垫子改成**实测四边形**（2026-12-04，`tools/footprint_z0.py`，两个俯视机位
`meas_floor_wide` / `meas_mats` 互相一致，见 `work/measure_mats.json`）：
  条纹地毯  世界 [[0.427,-0.188],[0.516,1.167],[-1.218,1.281],[-1.307,-0.075]]
            1.74 x 1.36 m，中心 (-0.39, 0.52)
  字母泡沫垫 世界 [[1.639,-0.868],[1.741,1.739],[0.660,1.782],[0.557,-0.825]]
            1.14 x 2.57 m，中心 (1.13, 0.63)；北/东边贴墙（建的时候收到局部 1.70）
下面 QUAD 常量已经换成**部件本地系**（世界 → 本地 = Rz(+1.2°)，见 `room_yaw_deg`）。
参考图里地毯是 10 条竖条纹（红/灰/黑/鲑/棕/橄榄/绿/橙/黄/灰），带金色包边。
"""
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
BAG_Y = (-0.92, -0.25, -1.54, -1.15, 0.08, 0.35)
BAG_R = (0.38, 1.12, 0.50, 1.10, 0.00, 0.38)   # y 上限收到 1.10：分割框含桌面阴影，会和书桌腿相交

# 吊灯：深度实测（ref_overview_nw, 2026-12-03）灯罩中心 (x -0.32, y -1.19, z 2.20)。
# 注意：它在房间内侧、楼梯口前方，**不在楼梯上方**（y=-1.19，南墙在 -1.69）。
LAMP_Y = -1.19
LAMP_Z = (2.18, 2.34)
LAMP_XS = (-0.40, -0.30, -0.20)
LAMP_CEIL = 2.45          # 吊顶下表面（南半边跌级吊顶）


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


def _bag(box, name, mat_name, col, zone):
    x0, x1, y0, y1, z0, z1 = box
    mat = materials.get(mat_name)
    # 上小下大，像个软袋
    boxes(name, [
        ((x0, y0, z0), (x1, y1, z0 + (z1 - z0) * 0.55)),
        ((x0 + 0.06, y0 + 0.06, z0 + (z1 - z0) * 0.55), (x1 - 0.06, y1 - 0.06, z1)),
    ], mat, col, zone)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("floor_items")
    zone = scene_helpers.make_zone_root("floor_items", col, cfg, "room", parent=root)

    _striped_rug(col, zone)
    _foam_mat(col, zone)
    _table(col, zone)
    _chair(CHAIR_A, "Floor_ChairA", col, zone)
    _chair(CHAIR_B, "Floor_ChairB", col, zone)
    _bag(BAG_Y, "Floor_BeanbagYellow", "toy.yellow", col, zone)
    _bag(BAG_R, "Floor_BeanbagRed", "toy.red", col, zone)

    # 吊灯：三盏灯罩 + 吊线
    shade_mat = materials.get("paint.joinery_eggshell")
    cord_mat = materials.get("paint.joinery_satin")
    shades, cords = [], []
    for lx in LAMP_XS:
        shades.append(((lx - 0.055, LAMP_Y - 0.055, LAMP_Z[0]),
                       (lx + 0.055, LAMP_Y + 0.055, LAMP_Z[1])))
        cords.append(((lx - 0.006, LAMP_Y - 0.006, LAMP_Z[1]),
                      (lx + 0.006, LAMP_Y + 0.006, LAMP_CEIL)))
    boxes("Floor_PendantLights", shades, shade_mat, col, zone)
    boxes("Floor_PendantCords", cords, cord_mat, col, zone)

    return zone
