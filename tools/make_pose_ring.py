"""生成一圈相机（房间内、成人视高），输出与 work/poses.json 同格式。

用于分割/测量：16 个机位绕房间中心一圈，各自看向对面墙，覆盖四个立面。
c2w 用 OpenGL 约定（-Z 前 / +Y 上），与 splat_render_gpu.py 一致。
"""
import argparse
import json
import math
import os

import numpy as np


def lookat(eye, target, up=(0, 0, 1)):
    eye = np.asarray(eye, float)
    tgt = np.asarray(target, float)
    fwd = tgt - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.asarray(up, float))
    right /= np.linalg.norm(right)
    true_up = np.cross(right, fwd)
    R = np.stack([right, true_up, -fwd], axis=1)
    c2w = np.eye(4)
    c2w[:3, :3] = R
    c2w[:3, 3] = eye
    return c2w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=16)
    ap.add_argument("--radius", type=float, default=1.05)
    ap.add_argument("--eye-z", type=float, default=1.55)
    ap.add_argument("--target-z", type=float, default=1.05)
    ap.add_argument("--center", default="0,0")
    ap.add_argument("--fov-deg", type=float, default=70.0)
    ap.add_argument("--res", type=int, default=900)
    args = ap.parse_args()

    cx0, cy0 = (float(v) for v in args.center.split(","))
    fx = 0.5 * args.res / math.tan(math.radians(args.fov_deg) / 2.0)
    cams = []
    for i in range(args.n):
        th = 2.0 * math.pi * i / args.n
        eye = (cx0 + args.radius * math.cos(th), cy0 + args.radius * math.sin(th), args.eye_z)
        tgt = (cx0 - 0.35 * math.cos(th), cy0 - 0.35 * math.sin(th), args.target_z)
        cams.append({
            "id": "ring_%02d" % i,
            "c2w": lookat(eye, tgt).tolist(),
            "fx": fx, "fy": fx, "cx": args.res / 2.0, "cy": args.res / 2.0,
            "width": args.res, "height": args.res,
        })
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"naming_note": "生成机位：绕房间中心一圈，看向对面墙", "cameras": cams}, f,
                  ensure_ascii=False, indent=2)
    print("wrote %d cameras -> %s" % (len(cams), args.out))


if __name__ == "__main__":
    main()
