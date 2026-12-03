"""floor_items：地面与软装——泡沫垫、儿童桌、两把椅子、两个豆袋。

位置来自 2026-12-03 的分割/深度测量（与 work/detected_boxes.json 同源）：
  泡沫垫   x[-1.26, 0.25] y[-0.15, 1.19] z[0, 0.03]
  儿童桌   x[ 0.97, 1.52] y[-0.30, 0.15] 台面 z 0.50..0.54
  椅子     x[ 1.05, 1.35] y[-0.65,-0.35] / y[ 0.22, 0.52]
  豆袋黄   x[-0.92,-0.25] y[-1.54,-1.15] z[0.08, 0.35]
  豆袋红   x[ 0.38, 1.12] y[ 0.50, 1.23] z[0, 0.38]

这些都是「看起来像那个房间」的主要来源，几何刻意简单（盒子），不追求形状精度。
"""
import scene_helpers
from _geom import boxes

import materials

MAT = (-1.26, 0.25, -0.15, 1.19)      # 泡沫垫 x0,x1,y0,y1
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


def _mat(col, zone):
    """泡沫拼接垫：0.25m 方格，颜色交错，厚度 1.2cm。"""
    palette = ["toy.red", "toy.yellow", "toy.blue", "toy.green", "toy.orange", "toy.purple"]
    x0, x1, y0, y1 = MAT
    tiles = {}
    nx = int(round((x1 - x0) / 0.25))
    ny = int(round((y1 - y0) / 0.25))
    for i in range(nx):
        for j in range(ny):
            name = palette[(i * 3 + j * 5) % len(palette)]
            tiles.setdefault(name, []).append(
                ((x0 + i * 0.25, y0 + j * 0.25, 0.0), (x0 + (i + 1) * 0.25, y0 + (j + 1) * 0.25, 0.012)))
    for name, bl in tiles.items():
        boxes("Floor_Mat", bl, materials.get(name), col, zone)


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

    _mat(col, zone)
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
