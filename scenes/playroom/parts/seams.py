"""跨区接缝常量：两侧 part 必须 import 同一个值，不允许各写一份。

坐标系：米制、Z 上、地面 z=0（ply → 模型的变换见 scene_config.json 的
`world_from_transforms`）。数值来源（2026-12-03 实测，见 docs/TASKS.md A1）：

- 地面 z=0：floor_z_units × unit_to_m 归零
- 天花 z=2.714：墙面垂直跨度 × unit_to_m（点云最高点 p99 也是 2.71）
- 墙内表面：x[-2.177,+1.71]、y[-1.69,+1.72]
  来源 = 地面点云在墙脚的终止边界 + 15mm 踢脚线（终止线在踢脚内表面，墙在其后）：
  北 1.705 / 东 1.695 / 南 -1.675 / 西 -2.162 → +15mm → 1.72 / 1.71 / -1.69 / -2.177。
  2026-12-03 之前 west 写的是 -2.10（差 7.7cm），而 shell 又自己写死 -2.16，两套墙位导致
  每个贴墙件都浮空 4~8cm —— 现在 shell 直接取本文件的常量。
- 楼梯：低端 x=-1.05（z≈0.35）→ 高端 x=+0.40（z≈2.20），**朝 +X 升高**（墙面刻度图 y=-1.50 平面读数）；
  宽度方向 y∈[-2.40,-1.45]，即位于 -Y 墙外侧的楼梯间（不是房间内）
- 西墙门洞：y∈[-1.70,-1.30]，通走廊（ref_west_corner 可见）

容差 tol_mm 是 seam_check 的判定上限，先按 PLAN 的 2mm；楼梯口这类拼接缝放宽。
"""

FLOOR_Z = 0.0
CEILING_Z = 2.714

SOUTH_WALL_Y = -1.69
NORTH_WALL_Y = 1.72
WEST_WALL_X = -2.177
EAST_WALL_X = 1.71

WALL_T = 0.06

# 楼梯（-Y 墙外侧的楼梯间）
# 2026-12-03 三角化实测（两机位取白裙板斜边，两平面求交，不靠点云拟合）：
#   斜边方向 = 每升高 1m、x 变 +0.982m（朝 +X 升，45.5°），所在立面 y = -1.64
#   外推 z=0 -> x=-1.75 ; z=2.2 -> x=+0.41
# 旧值 (-1.05, 0.40) 顶端对、底端短 0.7m，所以坡度偏陡（56.6°）
STAIR_X0, STAIR_X1 = -1.75, 0.41
STAIR_Y0, STAIR_Y1 = -2.40, -1.65
STAIR_TOP_Z = 2.20
STAIR_RISERS = 11

# 西墙门洞（通走廊）：2026-12-03 把 ref_west_corner 的开口边界像素反投影到 x=WEST_WALL_X
# 平面读出——右缘 y=-1.175（v=40/300/610 三点一致），顶部 z≈2.52（走廊顶棚，不是拱）
WEST_OPENING_Y = (-1.69, -1.175)
WEST_OPENING_Z = (0.0, 2.55)

# 天花在楼梯上方开口（让楼梯穿到上层）
STAIR_HOLE_X = (-0.20, 0.45)
STAIR_HOLE_Y = (-1.69, -1.45)

# 东墙门洞（通门厅；带玻璃亮窗和帘子）。2026-12-03 深度实测：
#   y 0.55..1.37，洞顶 z≈2.27，上部 2.05..2.27 是玻璃亮窗
EAST_DOOR_Y = (0.55, 1.44)  # 南端沿用；北端 ref_north_door 洞口内缘，局部 x=1.71
EAST_DOOR_Z = (0.0, 2.28)  # ref_north_door 亮窗上方洞口内缘，局部 x=1.71
EAST_DOOR_GLASS_Z = (2.05, 2.28)  # 原亮窗下沿；上沿与洞顶同基准
EAST_DOOR_CASING_Y = (0.44, 1.60)  # 南端 ref_overview_nw，北端 ref_north_door 外侧白边估读

# 储物间门洞：2026-12-04，ref_east_window 像素射线与 x=EAST_WALL_X 平面求交，深度交叉验证。
EAST_STORAGE_DOOR_Y = (SOUTH_WALL_Y, -0.97)  # 南端固定墙角；北端正视与 NW 内缘局部平面读数
EAST_STORAGE_DOOR_TOP_Z = 2.045             # ref_east_window / ref_overview_nw 外沿，局部 x=1.71
EAST_STORAGE_CASING_Y = -0.925              # ref_east_window 北柱外侧，局部 x=1.71
EAST_ART_CENTER_X = 1.635  # Round 60: conservative plaster fit with clearance at the foam tiles.
EAST_ART_WALL_PROFILE = (
    (EAST_STORAGE_DOOR_Y[1], EAST_WALL_X), (-.84, EAST_WALL_X),
    (-.70, EAST_ART_CENTER_X), (.26, EAST_ART_CENTER_X),
    (.44, EAST_WALL_X), (EAST_DOOR_Y[0], EAST_WALL_X),
)

# 南半边跌级吊顶：实测 z≈2.45、前缘 y≈-0.76（494 点沿 x 贯通，投到 ref_overview_nw 落在
# 门上方白带底边）。进深方向到 y=-1.40 靠楼梯口边界推定，点云没稳定重建吊顶面本身。
SOFFIT_Z = 2.45
SOFFIT_Y = (-1.40, -0.76)

SEAMS = {
    "s.floor_plane": {
        "parts": ["shell", "stairs", "north_wall", "south_wall", "west_wall", "east_wall"],
        "plane": {"point": [0.0, 0.0, FLOOR_Z], "normal": [0.0, 0.0, 1.0]},
        "tol_mm": 2.0,
        "note": "所有落地件共用地板基准；模型地板必须压在这里，不能各自微调",
    },
    "s.north_wall": {
        "parts": ["north_wall", "shell"],
        "plane": {"point": [0.0, NORTH_WALL_Y, 1.2], "normal": [0.0, -1.0, 0.0]},
        "tol_mm": 2.0,
        "note": "书桌 / 开放书架 / 儿童层架 / 贴纸所在墙（+Y）",
    },
    "s.south_wall": {
        "parts": ["south_wall", "shell"],
        "plane": {"point": [1.1, SOUTH_WALL_Y, 1.2], "normal": [0.0, 1.0, 0.0]},
        "tol_mm": 2.0,
        "note": "主门所在墙（-Y）。注意：该墙只存在于 x≥0.45；x<0.45 段是楼梯与楼梯间",
    },
    "s.west_wall": {
        "parts": ["west_wall", "shell"],
        "plane": {"point": [WEST_WALL_X, 0.6, 1.2], "normal": [1.0, 0.0, 0.0]},
        "tol_mm": 2.0,
        "note": "衣柜（y 0.35..1.60）与婴儿车（y -0.95..-0.10）所在墙；南段 y -1.70..-1.30 是通走廊的门洞",
    },
    "s.east_wall": {
        "parts": ["east_wall", "shell"],
        "plane": {"point": [EAST_WALL_X, 0.0, 1.2], "normal": [-1.0, 0.0, 0.0]},
        "tol_mm": 2.0,
        "note": "贴纸墙（实测无窗）",
    },
    "s.stair_back": {
        "parts": ["stairs", "shell"],
        "plane": {"point": [0.0, STAIR_Y0, 1.2], "normal": [0.0, 1.0, 0.0]},
        "tol_mm": 5.0,
        "note": "楼梯间的后墙；楼梯体与它贴合",
    },
    "s.stair_opening": {
        "parts": ["stairs", "shell"],
        "plane": {"point": [0.125, -1.6, CEILING_Z], "normal": [0.0, 0.0, 1.0]},
        "tol_mm": 5.0,
        "note": "天花在楼梯上方的开口：x[-0.20,0.45]、y[-1.76,-1.45]，楼梯由此外露到上层",
    },
}


def get(seam_id):
    """取单个接缝；不存在时明确报错，避免沉默地用错平面。"""
    if seam_id not in SEAMS:
        raise KeyError("unknown seam %r (known: %s)" % (seam_id, ", ".join(sorted(SEAMS))))
    return SEAMS[seam_id]
