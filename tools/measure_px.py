"""像素 + 深度 -> 世界坐标（抗浮点）。不再假设任何平面。

单像素容易打到漂浮高斯：这里取 (2r+1)² 窗口的**中位深度**，并要求窗口内
「与中位差 < tol 的有效像素」占比 >= agree，否则报不确定。

用法：
    python tools/measure_px.py --cameras scenes/playroom/work/poses.json \
        --pose ref_north_stairs --depth-dir %TEMP%/opencode/depth_ref \
        --u 250 300 350 --v 700 720 740

    # 或在一条边上密集采样
    python tools/measure_px.py ... --u 200:400:10 --v 700
"""
import argparse
import json
import os

import numpy as np


def parse_spec(s):
    """'a' / 'a:b:step' -> 数组。"""
    if ":" in s:
        a, b, st = (float(x) for x in s.split(":"))
        return np.arange(a, b + 1e-9, st)
    return np.array([float(s)])


def robust_depth(dep, u, v, r=5, tol=0.15):
    H, W = dep.shape
    u0, u1 = max(0, int(u) - r), min(W, int(u) + r + 1)
    v0, v1 = max(0, int(v) - r), min(H, int(v) + r + 1)
    patch = dep[v0:v1, u0:u1]
    ok = patch[np.isfinite(patch) & (patch > 0)]
    if ok.size < 10:
        return None, 0.0, ok.size
    med = float(np.median(ok))
    agree = float((np.abs(ok - med) < tol).mean())
    return med, agree, ok.size


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cameras", required=True)
    ap.add_argument("--pose", required=True)
    ap.add_argument("--depth-dir", required=True)
    ap.add_argument("--depth-scale", type=float, default=1.0)
    ap.add_argument("--radius", type=int, default=5, help="取深度的窗口半径（像素）")
    ap.add_argument("--tol", type=float, default=0.15, help="窗口内一致性容差（米）")
    ap.add_argument("--min-agree", type=float, default=0.6, help="低于此占比判为不确定")
    ap.add_argument("--u", required=True)
    ap.add_argument("--v", required=True)
    args = ap.parse_args()

    doc = json.load(open(args.cameras, encoding="utf-8"))
    cams = doc.get("cameras", doc) if isinstance(doc, dict) else doc
    cam = next(c for c in cams if c["id"] == args.pose)

    dep = np.load(os.path.join(args.depth_dir, "%s_depth.npy" % args.pose))
    H, W = dep.shape
    fx, fy = cam["fx"] * args.depth_scale, cam["fy"] * args.depth_scale
    cx, cy = cam["cx"] * args.depth_scale, cam["cy"] * args.depth_scale
    c2w = np.array(cam["c2w"], float)
    flip = np.diag([1.0, -1.0, -1.0, 1.0])

    us = parse_spec(args.u)
    vs = parse_spec(args.v)
    print("pose=%s  depth %dx%d  window %dx%d tol=%.2fm  (抗浮点：取窗口中位)" % (
        args.pose, W, H, 2 * args.radius + 1, 2 * args.radius + 1, args.tol))
    pts = []
    for u in us:
        for v in vs:
            if not (0 <= u < W and 0 <= v < H):
                continue
            d, agree, n = robust_depth(dep, u, v, args.radius, args.tol)
            if d is None:
                print("  px(%4d,%4d) 深度不足（n=%d）" % (u, v, n))
                continue
            pc = np.array([(u - cx) / fx * d, (v - cy) / fy * d, d, 1.0])
            pw = (c2w @ flip @ pc)[:3]
            flag = "" if agree >= args.min_agree else "  <-- 不确定（一致率 %.0f%%）" % (100 * agree)
            print("  px(%4d,%4d) d=%6.3f 一致率 %3.0f%% -> (%+.3f, %+.3f, %+.3f)%s" % (
                u, v, d, 100 * agree, *pw, flag))
            if agree >= args.min_agree:
                pts.append(pw)
    if pts:
        p = np.array(pts)
        print("\n%d 个可信点  中位: x=%+.3f  y=%+.3f  z=%+.3f" % (
            len(p), *np.median(p, axis=0)))
        print("           IQR: dx=%.3f dy=%.3f dz=%.3f" % tuple(
            np.percentile(p[:, i], 75) - np.percentile(p[:, i], 25) for i in range(3)))


if __name__ == "__main__":
    main()
