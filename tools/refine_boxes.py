"""用分割出来的 3D 物簇核对 / 回填 inventory。

对每个 inventory 物体，在物簇里挑**体积重叠比例最高**的那一个（不再取并集，避免相邻件被带进来），
与清单比较；加 `--write` 时把结果写进 `detected_bbox` / `detected_source` / `detected_support`，
**不改 `bbox_m`** —— 是否采纳由人决定。

    python tools/refine_boxes.py --segments seg.json --scene scenes/playroom --write
"""
import argparse
import json
import os

import numpy as np


def fmt(b):
    return "x[%+.2f,%+.2f] y[%+.2f,%+.2f] z[%+.2f,%+.2f]" % (b[0], b[3], b[1], b[4], b[2], b[5])


def inside_frac(box, lo, hi):
    c_lo = np.clip(box[:3], lo, hi)
    c_hi = np.clip(box[3:], lo, hi)
    vol = float(np.prod(np.clip(box[3:] - box[:3], 1e-6, None)))
    return float(np.prod(np.clip(c_hi - c_lo, 0, None))) / vol


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--segments", required=True)
    ap.add_argument("--scene", required=True)
    ap.add_argument("--pad", type=float, default=0.20)
    ap.add_argument("--min-inside", type=float, default=0.6,
                    help="物簇落在目标框内的体积占比下限（低于此不采信）")
    ap.add_argument("--write", action="store_true", help="把结果写进 inventory 的 detected_* 字段")
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    seg = json.load(open(args.segments, encoding="utf-8"))["objects"]
    inv_path = os.path.join(scene, "work", "inventory.json")
    inv_doc = json.load(open(inv_path, encoding="utf-8"))
    inv = inv_doc["objects"]

    clusters = []
    for o in seg:
        b = np.array(o["aabb_world"], float)
        clusters.append({"box": b, "label": o.get("label", "?"),
                         "n": o["points"], "sup": o["support"]})

    print("%-26s %-46s %-46s %s" % ("object", "inventory", "best cluster", "Δlo/Δhi per axis"))
    changed = 0
    for o in inv:
        b = o.get("bbox_m")
        if not b or o["id"].startswith("shell."):
            continue
        inv_b = np.array(b, float)
        lo, hi = inv_b[:3] - args.pad, inv_b[3:] + args.pad
        scored = [(inside_frac(c["box"], lo, hi), c) for c in clusters]
        scored = [(f, c) for f, c in scored if f >= args.min_inside]
        if not scored:
            print("%-26s %-46s %s" % (o["id"], fmt(inv_b), "（无匹配物簇）"))
            continue
        f, c = max(scored, key=lambda t: t[0])
        d = [(c["box"][i] - inv_b[i], c["box"][i + 3] - inv_b[i + 3]) for i in range(3)]
        print("%-26s %-46s %-46s x%+.2f/%+.2f y%+.2f/%+.2f z%+.2f/%+.2f  (%s %.0f%%)" % (
            o["id"], fmt(inv_b), fmt(c["box"]),
            d[0][0], d[0][1], d[1][0], d[1][1], d[2][0], d[2][1], c["label"], 100 * f))
        if args.write:
            o["detected_bbox"] = [round(float(v), 3) for v in c["box"]]
            o["detected_source"] = "%s (segmentation, support=%d, overlap=%.0f%%)" % (
                os.path.basename(args.segments), c["sup"], 100 * f)
            changed += 1

    if args.write:
        with open(inv_path, "w", encoding="utf-8") as fh:
            json.dump(inv_doc, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("\nwrote detected_* for %d objects -> %s" % (changed, inv_path))


if __name__ == "__main__":
    main()
