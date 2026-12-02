"""从 3DGS .ply 推定米制尺度：多锚点共识，不做单一假设。

背景（AGENTS.md §2）：只有 ply，没有 transforms.json，3DGS 是 up-to-scale 的。

做法：先取若干个**互相独立**的锚点，各自给出一个 scale 候选，再看它们在 log 空间里
是否聚成同一簇。簇越大 = 越多独立证据指向同一个尺度，这个数才可信。

锚点类型：
  - 天花高度     假设室内净高 ∈ {2.4, 2.6, 2.8, 3.0} m
  - 中位水平面   假设书桌/餐桌面 ≈ 0.73 / 0.75 / 0.90 / 1.05 m（桌面、台面、柜台）
  - 水平足迹     假设房间短边 ∈ {3.0, 3.5, 4.0, 4.5} m

已知该夹具天花板缺失（7k iteration），所以主要靠「中位水平面 + 足迹」两组锚点。

用法:
    python tools/detect_scale.py --ply data/splat.ply --calib work/calibration.json --out work/scale.json
    python tools/detect_scale.py --ply data/splat.ply --up-vector=0,0,1 --choose 0.40
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ply_io

DESK_TARGETS = [0.73, 0.75, 0.90, 1.05]
CEIL_TARGETS = [2.4, 2.6, 2.8, 3.0]
FOOT_TARGETS = [3.0, 3.5, 4.0, 4.5]
CLUSTER_TOL = 0.08          # log 空间聚类容差（≈8%）


def horizontal_planes(pts, seed=0):
    diag = float(np.linalg.norm(np.percentile(pts, 99, axis=0) - np.percentile(pts, 1, axis=0)))
    tol = max(1e-6, 0.004 * diag)
    planes = ply_io._ransac_planes(pts, tol, seed=seed, max_planes=10)
    out = []
    for p in planes:
        nz = float(p["normal"][2])
        if abs(nz) < 0.95:
            continue
        z = -float(p["offset"]) / (nz if abs(nz) > 1e-9 else 1.0)
        out.append({"z": z, "support": float(p["frac"])})
    out.sort(key=lambda d: d["z"])
    return out


def wall_heights(pts, seed=0, min_support=0.02, min_inliers=200):
    """用墙面（近垂直平面）的垂直跨度估计房间净高。

    为什么需要它：天花板常常是重建最差的部分（实测该 ply 在 7k iteration 时几乎没有天花），
    但墙一定存在，而墙的上下边界就是地面与天花。
    """
    diag = float(np.linalg.norm(np.percentile(pts, 99, axis=0) - np.percentile(pts, 1, axis=0)))
    tol = max(1e-6, 0.004 * diag)
    out = []
    for pl in ply_io._ransac_planes(pts, tol, seed=seed, max_planes=10):
        nz = abs(float(pl["normal"][2]))
        if nz >= 0.2 or pl["frac"] < min_support:
            continue
        nrm = np.asarray(pl["normal"], np.float64)
        inl = np.abs(pts @ nrm + float(pl["offset"])) < tol
        if inl.sum() < min_inliers:
            continue
        zz = pts[inl][:, 2]
        zlo, zhi = np.percentile(zz, [2, 98])
        out.append({"span_units": float(zhi - zlo), "z_lo": float(zlo), "z_hi": float(zhi),
                    "support": float(pl["frac"])})
    out.sort(key=lambda d: -d["span_units"])
    return out


def main():
    p = argparse.ArgumentParser(description="Estimate metric scale from a 3DGS ply via multi-anchor consensus.")
    p.add_argument("--ply", required=True)
    p.add_argument("--calib", default=None, help="calibration.json（取 up.rotation）")
    p.add_argument("--up", default="auto", choices=["Y", "Z", "auto", "plane"])
    p.add_argument("--up-vector", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--choose", type=float, default=None,
                   help="人工选定 scale（米/单位），写入 --out 的 chosen 字段")
    p.add_argument("--max-points", type=int, default=400000)
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args()

    arr = ply_io.open_ply_memmap(args.ply)
    ply_io.require_3dgs(arr)
    n = len(arr)
    idx = np.arange(n)
    if n > args.max_points:
        rng = np.random.default_rng(args.seed)
        idx = np.sort(rng.choice(n, args.max_points, replace=False))

    raw = np.stack([arr["x"][idx], arr["y"][idx], arr["z"][idx]], axis=1).astype(np.float32)
    op = ply_io.sigmoid(arr["opacity"][idx])
    smax = ply_io.max_scales(arr)[idx]
    keep = (op >= 0.3) & (smax <= 0.35)
    if keep.sum() < 1000:
        keep = np.ones(len(raw), bool)
    core = raw[keep]

    R, label = None, None
    calib = None
    if args.calib and os.path.exists(args.calib):
        calib = json.load(open(args.calib, "r", encoding="utf-8"))
        rot = (calib.get("up") or {}).get("rotation")
        if rot:
            R = np.asarray(rot, dtype=np.float64)
            label = "calibration:%s" % (calib.get("up") or {}).get("label", "?")
    if R is None:
        try:
            R, label, _ = ply_io.resolve_up_rotation(args.up, args.up_vector, core)
        except ValueError as e:
            raise SystemExit("%s\n先跑 orient_candidates.py + set_up.py 确定朝向。" % e)

    pts = core @ R.T.astype(np.float32)
    z = pts[:, 2]
    floor_z = float(np.percentile(z, 1.0))
    print("up = %s" % label)
    print("floor_z (p1) = %+.4f units, points used = %d" % (floor_z, len(core)))

    planes = horizontal_planes(pts, seed=args.seed)
    heights = [{"h": pl["z"] - floor_z, "support": pl["support"]} for pl in planes
               if pl["z"] - floor_z > 0.02]
    print("horizontal planes above floor:")
    for h in heights:
        print("   h=%+.3f units  support=%.1f%%" % (h["h"], 100 * h["support"]))

    anchors = []
    walls = wall_heights(pts, seed=args.seed)
    print("wall spans (vertical planes, units):")
    for w in walls[:4]:
        print("   span=%.3f units  support=%.1f%%  z=[%.2f, %.2f]"
              % (w["span_units"], 100 * w["support"], w["z_lo"], w["z_hi"]))

    # 1) 房间净高：优先用墙的垂直跨度（天花缺失时唯一可靠的净高来源）
    if walls:
        span = walls[0]["span_units"]
        for t in CEIL_TARGETS:
            anchors.append({"kind": "wall_height", "assume_m": t, "measured": round(span, 4),
                            "scale": round(t / span, 4)})
    # 天花平面存在且高度可信时，再加一组
    if heights:
        top = max(heights, key=lambda h: h["h"])
        if walls and top["h"] > 0.5 * walls[0]["span_units"]:
            for t in CEIL_TARGETS:
                anchors.append({"kind": "ceiling", "assume_m": t, "measured": round(top["h"], 4),
                                "scale": round(t / top["h"], 4)})
    # 2) 中位水平面：桌面/台面（必须明显高于地面且低于房间一半，否则是噪声）
    room_h = walls[0]["span_units"] if walls else (heights[-1]["h"] if heights else 0.0)
    mid = [h for h in heights if room_h and 0.12 * room_h < h["h"] < 0.55 * room_h]
    for h in sorted(mid, key=lambda d: -d["support"])[:3]:
        for t in DESK_TARGETS:
            anchors.append({"kind": "desk", "assume_m": t, "measured": round(h["h"], 4),
                            "scale": round(t / h["h"], 4)})
    # 3) 水平足迹短边
    lo, hi = np.percentile(pts, [1, 99], axis=0)
    ext = np.maximum(hi - lo, 1e-6)
    short = float(min(ext[0], ext[1]))
    for t in FOOT_TARGETS:
        anchors.append({"kind": "footprint", "assume_m": t, "measured": round(short, 4),
                        "scale": round(t / short, 4)})
    print("footprint (units): %.3f x %.3f, height %.3f" % (ext[0], ext[1], ext[2]))

    # log 空间聚类：容差内互相同意的候选归为一簇
    anchors.sort(key=lambda a: a["scale"])
    clusters = []
    for a in anchors:
        placed = False
        for c in clusters:
            if abs(math.log(a["scale"] / c["scale_center"])) <= CLUSTER_TOL:
                c["members"].append(a)
                c["scale_center"] = float(np.exp(np.mean([math.log(m["scale"]) for m in c["members"]])))
                placed = True
                break
        if not placed:
            clusters.append({"scale_center": a["scale"], "members": [a]})
    clusters.sort(key=lambda c: (-len(c["members"]), -c["scale_center"]))

    print("\nscale consensus (%d anchors, tol %d%%):" % (len(anchors), int(100 * CLUSTER_TOL)))
    for i, c in enumerate(clusters):
        kinds = {}
        for m in c["members"]:
            kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
        print("  cluster %d: scale=%.4f  votes=%d  (%s)"
              % (i, c["scale_center"], len(c["members"]),
                 ", ".join("%s x%d" % (k, v) for k, v in kinds.items())))

    result = {
        "ply": os.path.abspath(args.ply),
        "up": {"label": label, "rotation": [[float(v) for v in row] for row in R]},
        "floor_z_units": floor_z,
        "horizontal_planes": heights,
        "footprint_units": [float(v) for v in ext],
        "anchors": anchors,
        "clusters": [{"scale": round(c["scale_center"], 4), "votes": len(c["members"]),
                      "kinds": [m["kind"] for m in c["members"]]} for c in clusters],
        "chosen": None,
    }

    if args.choose is not None:
        result["chosen"] = float(args.choose)
        print("\nchosen scale = %.4f (1 unit = %.4f m)" % (args.choose, args.choose))
    else:
        print("\n未指定 --choose：先看哪个 cluster 的独立证据最多，再回填。")

    if args.out:
        out = os.path.abspath(args.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("Scale report -> %s" % out)


if __name__ == "__main__":
    main()
