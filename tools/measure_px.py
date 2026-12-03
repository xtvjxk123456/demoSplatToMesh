"""像素 + 深度 -> 世界坐标。不再假设任何平面。

配合 `tools/splat_render_gpu.py --depth` 产出的 `<id>_depth.npy`：
    python tools/measure_px.py --cameras scenes/playroom/work/poses.json \
        --pose ref_north_stairs --depth-dir %TEMP%/opencode/depth_ref --u 600 --v 517

约定（与 splat_render_gpu.py 一致）：
  - cam["c2w"] 是 OpenGL（-Z 前 / +Y 上）
  - 渲染时 gsplat 用 w2c = inverse(c2w @ diag(1,-1,-1,1))，深度沿相机 +Z（COLMAP 约定）
  - 反算：p_cam_colmap = [(u-cx)/fx*d, (v-cy)/fy*d, d]；p_world = c2w @ diag(1,-1,-1,1) @ p_cam
"""
import argparse
import json
import os

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cameras", required=True)
    ap.add_argument("--pose", required=True)
    ap.add_argument("--depth-dir", required=True)
    ap.add_argument("--depth-scale", type=float, default=1.0,
                    help="渲染时使用的 --scale（深度按该分辨率存，像素坐标按同分辨率给）")
    ap.add_argument("--u", type=float, nargs="+", required=True)
    ap.add_argument("--v", type=float, nargs="+", required=True)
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

    print("pose=%s  depth %dx%d  depth_dir=%s" % (args.pose, W, H, args.depth_dir))
    for u, v in zip(args.u, args.v):
        iu, iv = int(round(u)), int(round(v))
        if not (0 <= iu < W and 0 <= iv < H):
            print("  (%d,%d) 超出画面" % (iu, iv))
            continue
        d = float(dep[iv, iu])
        if not np.isfinite(d) or d <= 0:
            print("  (%d,%d) 深度无效 %s（可能是天空/空洞）" % (iu, iv, d))
            continue
        pc = np.array([(u - cx) / fx * d, (v - cy) / fy * d, d, 1.0])
        pw = (c2w @ flip @ pc)[:3]
        print("  px(%4d,%4d) depth=%6.3f -> world (%+.3f, %+.3f, %+.3f)" % (iu, iv, d, *pw))


if __name__ == "__main__":
    main()
