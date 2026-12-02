"""3DGS .ply 读取与几何分析（纯 numpy，可在系统 Python 与 Blender 内置 Python 下运行）。

其他工具（splat_preview / splat_render*）此前各复制了一份 PLY 头解析，四份拷贝已经
超过可接受范围，这里抽成单一来源。刻意只依赖 numpy，不引入 torch/PIL。

坐标约定：本模块内部一律把点云视为「原始 ply 坐标系」，上轴转换由调用方通过
`up_matrix()` / `to_zup()` 显式施加，不做隐式猜测。
"""
import numpy as np
import math

SH_C0 = 0.28209479177387814

PLY_TYPES = {
    "float": "<f4", "float32": "<f4",
    "double": "<f8", "float64": "<f8",
    "uchar": "u1", "uint8": "u1",
    "char": "i1", "int8": "i1",
    "int": "<i4", "int32": "<i4",
}

GS_REQUIRED = ("x", "y", "z", "scale_0", "scale_1", "scale_2", "opacity")


def open_ply_memmap(ply_path):
    """把二进制小端 PLY 的 vertex 表映射为只读数组（不整体读入内存）。"""
    props, n_verts, offset = [], 0, 0
    with open(ply_path, "rb") as f:
        while True:
            line = f.readline()
            if not line:
                raise ValueError("Unexpected EOF before end_header")
            s = line.decode("ascii", "replace").strip()
            if s.startswith("element vertex"):
                n_verts = int(s.split()[-1])
            elif s.startswith("property"):
                parts = s.split()
                if len(parts) != 3:
                    raise ValueError("Unsupported property line: %r" % s)
                _, typ, name = parts
                if typ not in PLY_TYPES:
                    raise ValueError("Unsupported property type %r (%s)" % (typ, name))
                props.append((name, PLY_TYPES[typ]))
            elif s == "end_header":
                offset = f.tell()
                break
    if n_verts <= 0:
        raise ValueError("No vertex element in %s" % ply_path)
    return np.memmap(ply_path, dtype=np.dtype(props), mode="r", offset=offset, shape=(n_verts,))


def require_3dgs(arr):
    missing = [k for k in GS_REQUIRED if k not in (arr.dtype.names or ())]
    if missing:
        raise ValueError("Not a 3DGS ply, missing properties: %s" % ", ".join(missing))


def up_matrix(ply_up):
    """ply 上轴 -> Blender Z-up 的旋转（仅支持轴对齐的两种常见约定）。"""
    if ply_up.upper() == "Y":
        return np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float64)
    return np.eye(3, dtype=np.float64)


def rotation_from_up_vector(v):
    """把任意上方向 v 旋到 +Z 的旋转矩阵（Rodrigues）。

    3DGS 来自 COLMAP，世界系是任意的：实测 playroom 的地面法向与坐标轴差 23°，
    所以「Y-up / Z-up 二选一」不足够，必须支持任意方向。
    """
    u = np.asarray(v, dtype=np.float64)
    n = np.linalg.norm(u)
    if n < 1e-12:
        raise ValueError("up vector is zero")
    u = u / n
    z = np.array([0.0, 0.0, 1.0])
    c = float(np.dot(u, z))
    if c > 1.0 - 1e-9:
        return np.eye(3)
    if c < -1.0 + 1e-9:
        # 上方向朝下：绕 X 轴转 180°
        return np.diag([1.0, -1.0, -1.0])
    axis = np.cross(u, z)
    axis /= np.linalg.norm(axis)
    K = np.array([[0.0, -axis[2], axis[1]],
                  [axis[2], 0.0, -axis[0]],
                  [-axis[1], axis[0], 0.0]])
    ang = math.acos(max(-1.0, min(1.0, c)))
    return np.eye(3) + math.sin(ang) * K + (1.0 - math.cos(ang)) * (K @ K)


def to_zup(x, y, z, ply_up="Z"):
    x = np.asarray(x, np.float32)
    y = np.asarray(y, np.float32)
    z = np.asarray(z, np.float32)
    if ply_up.upper() == "Y":
        return x, -z, y
    return x, y, z


def quat_to_matrix(q):
    """(w, x, y, z) -> 3x3 旋转矩阵（批量）。"""
    w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    n = np.sqrt(w * w + x * x + y * y + z * z)
    n = np.where(n < 1e-12, 1.0, n)
    w, x, y, z = w / n, x / n, y / n, z / n
    R = np.empty((len(w), 3, 3), dtype=np.float32)
    R[:, 0, 0] = 1 - 2 * (y * y + z * z)
    R[:, 0, 1] = 2 * (x * y - w * z)
    R[:, 0, 2] = 2 * (x * z + w * y)
    R[:, 1, 0] = 2 * (x * y + w * z)
    R[:, 1, 1] = 1 - 2 * (x * x + z * z)
    R[:, 1, 2] = 2 * (y * z - w * x)
    R[:, 2, 0] = 2 * (x * z - w * y)
    R[:, 2, 1] = 2 * (y * z + w * x)
    R[:, 2, 2] = 1 - 2 * (x * x + y * y)
    return R


def sigmoid(v):
    return 1.0 / (1.0 + np.exp(-np.asarray(v, np.float32)))


def sh_dc_to_rgb(dc):
    """SH 的 DC 分量 -> [0,1] RGB（与主流 viewer 一致）。"""
    return np.clip(SH_C0 * np.asarray(dc, np.float32) + 0.5, 0.0, 1.0)


def orientation_candidates(points, max_points=60000, max_planes=8, seed=0,
                           tol_frac=0.004, include_axes=True):
    """生成候选朝向：每个强平面法向 → 转到 Z-up 的旋转；另加三个轴对齐方案。

    去重规则：法向夹角 < ~3° 视为同一候选。返回按「平面支持度」降序的列表。
    """
    pts = np.asarray(points, np.float32)
    if len(pts) > max_points:
        rng = np.random.default_rng(seed)
        pts = pts[rng.choice(len(pts), max_points, replace=False)]

    diag = float(np.linalg.norm(np.percentile(pts, 99, axis=0) - np.percentile(pts, 1, axis=0)))
    tol = max(1e-6, tol_frac * diag)

    cands, seen = [], []

    def add(normal, source, frac):
        v = np.asarray(normal, np.float64)
        v = v / max(1e-12, np.linalg.norm(v))
        if any(abs(float(np.dot(v, s))) > 0.9986 for s in seen):   # ~3°
            return
        seen.append(v)
        R = rotation_from_up_vector(v)
        cands.append({"id": len(cands), "source": source, "normal": [float(t) for t in v],
                      "support": float(frac),
                      "rotation": [[float(t) for t in row] for row in R]})

    for pl in _ransac_planes(pts, tol, seed=seed, max_planes=max_planes):
        add(pl["normal"], "plane", pl["frac"])

    if include_axes:
        for ax in ([0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]):
            add(ax, "axis", 0.0)

    return cands


def check_alignment(points_zup, max_points=60000, seed=0, tol_frac=0.004):
    """对齐闸门：判断给定点云是否已经处于「Z 向上」的房间坐标系。

    四条信号（任一不过即 fail）：
      1. 至少 1 个近水平强平面（|nz|>0.95，支持度>=5%）—— 地面/天花
      2. 至少 2 个近垂直强平面（|nz|<0.2，支持度>=2%）—— 墙面；这条抓「把墙当地面」
      3. 该水平平面应位于质量底部（上方点占比 >=55%）—— 抓上下颠倒
      4. 净高/footprint 的合理性需要尺度，单独由 detect_scale 判定
    """
    pts = np.asarray(points_zup, np.float32)
    if len(pts) > max_points:
        rng = np.random.default_rng(seed)
        pts = pts[rng.choice(len(pts), max_points, replace=False)]

    diag = float(np.linalg.norm(np.percentile(pts, 99, axis=0) - np.percentile(pts, 1, axis=0)))
    tol = max(1e-6, tol_frac * diag)
    planes = _ransac_planes(pts, tol, seed=seed, max_planes=8)

    horiz = [p for p in planes if abs(float(p["normal"][2])) > 0.95 and p["frac"] >= 0.05]
    vert = [p for p in planes if abs(float(p["normal"][2])) < 0.20 and p["frac"] >= 0.02]
    h_support = max((p["frac"] for p in horiz), default=0.0)

    above = None
    if horiz:
        pl = max(horiz, key=lambda p: p["frac"])
        nz = float(pl["normal"][2])
        z_plane = -float(pl["offset"]) / (nz if abs(nz) > 1e-9 else 1.0)
        above = float((pts[:, 2] > z_plane).mean())

    reasons = []
    if not horiz:
        reasons.append("no strong horizontal plane (floor/ceiling)")
    if len(vert) < 2:
        reasons.append("fewer than 2 vertical planes (walls) — likely the wall was taken as floor")
    if above is not None and above < 0.55:
        reasons.append("mass sits below the horizontal plane — up/down flipped")

    return {
        "pass": not reasons,
        "reasons": reasons,
        "horizontal_planes": len(horiz),
        "vertical_planes": len(vert),
        "horizontal_support": float(h_support),
        "mass_above_floor": above,
        "planes": [{"normal": [float(v) for v in p["normal"]], "frac": float(p["frac"])}
                   for p in planes],
    }


def resolve_up_rotation(up="auto", up_vector=None, points=None):
    """统一的上方向解析：返回 (R, label, info)，R 把原始点云旋到 Z-up。

    up: "Y" | "Z" | "plane" | "auto"
    up_vector: "x,y,z" 显式上方向，优先级最高
    points: 用于 RANSAC 平面判定的点（auto/plane 必需）

    判定不出来时抛 ValueError —— 按项目约束，猜不准必须失败，不许蒙。
    """
    if up_vector:
        v = [float(t) for t in up_vector.split(",")]
        return rotation_from_up_vector(v), "vector(%s)" % up_vector, None

    if up in ("Y", "Z"):
        return up_matrix(up), up, None

    if points is None:
        raise ValueError("points are required for up=plane/auto")
    info = analyze_up_axis(points)
    if up == "plane" or (up == "auto" and info["inlier_frac"] >= 0.15):
        n = info["normal"]
        return (rotation_from_up_vector(n),
                "plane(%.3f,%.3f,%.3f)" % tuple(n), info)
    raise ValueError(
        "up direction ambiguous: plane inliers=%.1f%%, normal=%s, confidence=%.2f"
        % (100 * info["inlier_frac"], info["normal"], info["confidence"]))


def max_scales(arr, sample=None):
    """每个高斯的 3D 最大尺度（米）。sample 可限制计算量。"""
    idx = slice(None) if sample is None else np.s_[:sample]
    return np.max(np.stack([np.exp(arr["scale_%d" % i][idx].astype(np.float32)) for i in range(3)], axis=1), axis=1)


def _ransac_planes(pts, tol, iters=300, max_planes=6, seed=0):
    """迭代 RANSAC：找出若干个互不共面的强平面。"""
    rng = np.random.default_rng(seed)
    remaining = pts.copy()
    planes = []
    n = len(pts)
    for _ in range(max_planes):
        if len(remaining) < max(200, 0.02 * n):
            break
        best = None
        for _ in range(iters):
            i = rng.choice(len(remaining), 3, replace=False)
            a, b, c = remaining[i]
            nrm = np.cross(b - a, c - a)
            ln = np.linalg.norm(nrm)
            if ln < 1e-9:
                continue
            nrm = nrm / ln
            d = -float(np.dot(nrm, a))
            dist = np.abs(remaining @ nrm + d)
            inl = dist < tol
            cnt = int(inl.sum())
            if best is None or cnt > best[0]:
                best = (cnt, nrm, d, inl)
        if best is None or best[0] < max(200, 0.01 * n):
            break
        cnt, nrm, d, inl = best
        # 符号：让多数点位于正侧
        if (remaining @ nrm + d > 0).mean() < 0.5:
            nrm, d = -nrm, -d
        planes.append({"normal": nrm, "offset": float(d),
                       "inliers": cnt, "frac": cnt / n})
        remaining = remaining[~inl]
    return planes


def analyze_up_axis(points, max_points=60000, seed=0, tol_frac=0.004):
    """估计「上」方向。

    做法不是「哪个轴跨度最小」（实测会错），也不是「单个最大平面」（实测不稳定：
    有/无 floaters 时 RANSAC 会选中不同的面）。而是：
      1. 迭代 RANSAC 找出若干强平面；
      2. 把每个平面法向当作候选「上」，转到 Z-up；
      3. 用「房间是扁的」这一可测事实打分：高度应明显小于水平 footprint 的短边。
         墙当上时，竖直方向会等于房间进深，通常大于短边，因而被淘汰。

    返回 {'suggested': 'plane'|None, 'confidence', 'normal', 'inlier_frac',
          'axis_angle', 'candidates': [...], 'axes': {...}}
    """
    pts = np.asarray(points, np.float32)
    if len(pts) > max_points:
        rng = np.random.default_rng(seed)
        pts = pts[rng.choice(len(pts), max_points, replace=False)]

    diag = float(np.linalg.norm(np.percentile(pts, 99, axis=0) - np.percentile(pts, 1, axis=0)))
    tol = max(1e-6, tol_frac * diag)

    axes = {}
    for i, name in enumerate("XYZ"):
        v = pts[:, i]
        lo, hi = np.percentile(v, [0.5, 99.5])
        hist, edges = np.histogram(v, bins=120, range=(lo, hi))
        top = np.argsort(hist)[-3:][::-1]
        axes[name] = {
            "extent": float(hi - lo), "lo": float(lo), "hi": float(hi),
            "peaks": [{"at": float((edges[j] + edges[j + 1]) / 2),
                       "frac": float(hist[j] / max(1, hist.sum()))} for j in top],
        }

    planes = _ransac_planes(pts, tol, seed=seed)
    if not planes:
        return {"suggested": None, "confidence": 0.0, "normal": None,
                "inlier_frac": 0.0, "axis_angle": None, "candidates": [], "axes": axes}

    base = {"suggested": None, "confidence": 0.0, "normal": None, "inlier_frac": 0.0,
            "axis_angle": None, "candidates": [], "axes": axes}

    cands = []
    for pl in planes:
        R = rotation_from_up_vector(pl["normal"])
        p = pts @ R.T.astype(np.float32)
        lo, hi = np.percentile(p, [1, 99], axis=0)
        ext = np.maximum(hi - lo, 1e-6)
        footprint_short = float(min(ext[0], ext[1]))
        height = float(ext[2])
        # 房间应当「扁平」：高度明显小于水平短边
        flatness = footprint_short / height if height > 1e-6 else 0.0
        cands.append({"normal": [float(v) for v in pl["normal"]], "frac": float(pl["frac"]),
                      "extent": [float(v) for v in ext], "flatness": float(flatness),
                      "rotation": [[float(v) for v in row] for row in R]})

    cands.sort(key=lambda c: c["flatness"], reverse=True)
    base["candidates"] = cands

    best = cands[0]
    runner = cands[1]["flatness"] if len(cands) > 1 else 0.0
    margin = best["flatness"] / runner if runner > 1e-6 else float("inf")
    # 只有在「够扁」且「明显优于次优」时才敢自动判定
    confidence = 0.0
    if best["flatness"] >= 1.3:
        confidence = min(1.0, (best["flatness"] - 1.3) / 1.2)
    confidence *= min(1.0, max(0.0, (margin - 1.05) / 0.5)) if margin != float("inf") else 1.0

    base.update({
        "suggested": "plane" if confidence >= 0.5 else None,
        "confidence": float(confidence),
        "normal": best["normal"],
        "inlier_frac": best["frac"],
        "axis_angle": None,
        "margin": float(margin) if margin != float("inf") else None,
    })
    return base
