"""跨区接缝常量：两侧 part 必须 import 同一个值，不允许各写一份。

坐标系：米制、Z 上、地面 z=0（ply → 模型的变换见 scene_config.json 的
`world_from_transforms`）。平面值取自标定与点云统计，不是目测：

- 地面 z=0：scale.json 的 floor_z_units × unit_to_m 归零后的结果（实测 p1=-0.011 m）
- 天花 z=2.714：墙面垂直跨度 × unit_to_m（实测 p99=2.732 m，天花未被 RANSAC 命中，取墙面推定值）
- 墙面位置：点云各向 p1/p99（室内核心范围 x[-2.16,1.76] y[-1.68,1.77]）

容差 tol_mm 是 seam_check 的判定上限，先按 PLAN 的 2mm；楼梯口这类拼接缝放宽。
"""

FLOOR_Z = 0.0
CEILING_Z = 2.714
SOUTH_WALL_Y = -1.70
WEST_WALL_X = -2.10
EAST_WALL_X = 1.72
NORTH_WALL_Y = 1.72

SEAMS = {
    "s.floor_plane": {
        "parts": ["shell", "stairs", "north_wall", "south_wall", "west_wall", "east_wall"],
        "plane": {"point": [0.0, 0.0, FLOOR_Z], "normal": [0.0, 0.0, 1.0]},
        "tol_mm": 2.0,
        "note": "所有落地件共用地板基准；模型地板必须压在这里，不能各自微调",
    },
    "s.south_wall": {
        "parts": ["south_wall", "shell"],
        "plane": {"point": [0.0, SOUTH_WALL_Y, 1.2], "normal": [0.0, 1.0, 0.0]},
        "tol_mm": 2.0,
        "note": "壁挂书桌 / 儿童层板 / 开放书架背板贴合面",
    },
    "s.west_wall": {
        "parts": ["west_wall", "shell"],
        "plane": {"point": [WEST_WALL_X, -0.6, 1.2], "normal": [1.0, 0.0, 0.0]},
        "tol_mm": 2.0,
        "note": "封闭衣柜背面与婴儿车挂点所在墙面",
    },
    "s.east_wall": {
        "parts": ["east_wall", "shell"],
        "plane": {"point": [EAST_WALL_X, -0.6, 1.2], "normal": [-1.0, 0.0, 0.0]},
        "tol_mm": 2.0,
        "note": "窗框与窗台贴合面",
    },
    "s.north_wall": {
        "parts": ["north_wall", "shell"],
        "plane": {"point": [0.8, NORTH_WALL_Y, 1.2], "normal": [0.0, -1.0, 0.0]},
        "tol_mm": 2.0,
        "note": "主门与护墙板贴合面",
    },
    "s.stair_opening": {
        "parts": ["stairs", "shell"],
        "plane": {"point": [-1.70, 1.20, CEILING_Z], "normal": [0.0, 0.0, 1.0]},
        "tol_mm": 5.0,
        "note": "楼梯向西升高到顶端，在天花西端开口；洞口 x∈[-2.16,-1.20] y∈[0.75,1.72]",
    },
}


def get(seam_id):
    """取单个接缝；不存在时明确报错，避免沉默地用错平面。"""
    if seam_id not in SEAMS:
        raise KeyError("unknown seam %r (known: %s)" % (seam_id, ", ".join(sorted(SEAMS))))
    return SEAMS[seam_id]
