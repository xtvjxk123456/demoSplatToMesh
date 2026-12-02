"""从 3DGS .ply 推定「上方向」与「米制尺度」，产出 calibration 草案。

背景（见 AGENTS.md §2）：本项目输入只有 Brush 导出的 splat ply，没有 transforms.json，
3DGS 又是 up-to-scale 的，所以：
  - **上方向**：用 RANSAC 主导平面法向，做任意旋转（实测 playroom 的地面法向与坐标轴差 23°，
    轴交换不够用）。
  - **尺度**：先量出「地面到天花板」的高度距离，再给出若干现实房间身高对应的缩放候选，
    由人选定。**不做自动决定**——房间高度本身没有绝对真值。

用法:
    python tools/detect_scale.py --ply data/splat.ply --out work/calibration_draft.json
    python tools/detect_scale.py --ply data/splat.ply --up Z --heights 2.4,2.6,2.8,3.0
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ply_io


def plane_peaks(z, bins=200, min_frac=0.02):
    """沿给定坐标找平面峰（地面/天花/桌面都表现为尖峰）。"""
    lo, hi = np.percentile(z, [0.2, 99.8])
    if hi - lo < 1e-9:
        return []
    hist, edges = np.histogram(z, bins=bins, range=(lo, hi))
    total = max(1, hist.sum())
    peaks = []
    for i in range(1, bins - 1):
        if hist[i] >= hist[i - 1] and hist[i] >= hist[i + 1] and hist[i] / total >= min_frac:
            peaks.append({"z": float((edges[i] + edges[i + 1]) / 2),
                          "frac": float(hist[i] / total)})
    peaks.sort(key=lambda p: p["z"])
    return peaks


def main():
    p = argparse.ArgumentParser(description="Estimate up direction and metric scale from a 3DGS ply.")
    p.add_argument("--ply", required=True)
    p.add_argument("--out", required=True, help="output calibration draft json")
    p.add_argument("--up", default="auto", choices=["Y", "Z", "auto", "plane"])
    p.add_argument("--up-vector", default=None)
    p.add_argument("--heights", default="2.4,2.6,2.8,3.0",
                   help="候选房间净高（米），用于给出缩放建议")
    p.add_argument("--max-points", type=int, default=400000)
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args()

    arr = ply_io.open_ply_memmap(args.ply)
    ply_io.require_3dgs(arr)

    n = len(arr)
    idx = np.arange(n)
    if n > args.max_points:
        rng = np.random.default_rng(args.seed)
        idx = rng.choice(n, args.max_points, replace=False)
    idx.sort()

    raw = np.stack([arr["x"][idx], arr["y"][idx], arr["z"][idx]], axis=1).astype(np.float32)
    op = ply_io.sigmoid(arr["opacity"][idx])
    smax = ply_io.max_scales(arr, sample=None)[idx]

    # 只用品相较好的高斯估计朝向与尺度，避免 floaters 主导
    solid = (op >= 0.3) & (smax <= 0.35)
    if solid.sum() < 1000:
        solid = np.ones(len(raw), bool)
    core = raw[solid]

    try:
        R, label, info = ply_io.resolve_up_rotation(args.up, args.up_vector, core)
    except ValueError as e:
        raise SystemExit("%s\nPass --up Y|Z|plane or --up-vector x,y,z after checking ortho views." % e)

    pts = core @ R.T.astype(np.float32)
    z = pts[:, 2]
    peaks = plane_peaks(z)
    print("up = %s" % label)
    print("solid gaussians used: %d / %d" % (len(core), len(raw)))
    print("peaks along Z (candidate horizontal planes):")
    for pk in peaks:
        print("   z=%+.4f  mass=%.1f%%" % (pk["z"], 100 * pk["frac"]))

    result = {
        "ply": os.path.abspath(args.ply),
        "points_total": int(n),
        "points_used": int(len(core)),
        "up": {"label": label, "rotation": [[float(v) for v in row] for row in R],
               "analysis": info},
        "peaks_z": peaks,
        "bbox": {"min": [float(v) for v in pts.min(axis=0)],
                 "max": [float(v) for v in pts.max(axis=0)]},
        "scale": None,
    }

    if len(peaks) >= 2:
        floor = peaks[0]
        ceiling = peaks[-1]
        h_units = ceiling["z"] - floor["z"]
        targets = [float(v) for v in args.heights.split(",")]
        cands = [{"target_height_m": t, "scale": float(t / h_units)} for t in targets] if h_units > 1e-6 else []
        print("floor z=%.4f  ceiling z=%.4f  -> height = %.4f units" % (floor["z"], ceiling["z"], h_units))
        print("scale candidates (room height target -> scale factor):")
        for c in cands:
            print("   %.2f m -> x%.4f" % (c["target_height_m"], c["scale"]))
        extent = np.percentile(pts, 99, axis=0) - np.percentile(pts, 1, axis=0)
        print("horizontal footprint (units): %.3f x %.3f, height %.3f"
              % (extent[0], extent[1], extent[2]))
        if h_units < 1.0 or h_units > 6.0:
            print("WARN: height %.3f units looks implausible for a room; check the up direction first"
                  % h_units)
        result["scale"] = {"floor_z": floor["z"], "ceiling_z": ceiling["z"],
                           "height_units": float(h_units), "candidates": cands,
                           "chosen": None,
                           "note": "需人工选定 target_height_m 后回填 chosen"}
    else:
        print("WARN: fewer than 2 horizontal planes found; cannot estimate room height")

    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("Draft -> %s" % out)


if __name__ == "__main__":
    main()
