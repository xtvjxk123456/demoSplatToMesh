"""用分割出来的 3D 物簇核对 inventory 的 bbox。

规则：对每个 inventory 物体，把「质心落在其 bbox（外扩 pad）」里的物簇收集起来，
取这些物簇的并集作为「分割测得的 bbox」，与清单比较。
这只用来看偏差，不自动改 inventory —— 改不改由人决定。
"""
import argparse
import json
import os

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--segments", required=True)
    ap.add_argument("--scene", required=True)
    ap.add_argument("--pad", type=float, default=0.25)
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    seg = json.load(open(args.segments, encoding="utf-8"))["objects"]
    inv = json.load(open(os.path.join(scene, "work", "inventory.json"), encoding="utf-8"))["objects"]

    clusters = []
    for o in seg:
        b = np.array(o["aabb_world"], float)
        clusters.append({"box": b, "c": (b[:3] + b[3:]) / 2, "n": o["points"], "sup": o["support"]})

    def fmt(b):
        return "x[%+.2f,%+.2f] y[%+.2f,%+.2f] z[%+.2f,%+.2f]" % (
            b[0], b[3], b[1], b[4], b[2], b[5])

    print("%-26s %-46s %-46s %s" % ("object", "inventory", "measured (union)", "Δlo/Δhi per axis"))
    for o in inv:
        b = o.get("bbox_m")
        if not b or o["id"].startswith("shell."):
            continue
        inv_b = np.array(b, float)
        lo, hi = inv_b[:3] - args.pad, inv_b[3:] + args.pad
        sel = [c for c in clusters if np.all(c["c"] >= lo) and np.all(c["c"] <= hi)]
        if not sel:
            print("%-26s %-46s %s" % (o["id"], fmt(inv_b), "（无物簇）"))
            continue
        mn = np.min([c["box"][:3] for c in sel], axis=0)
        mx = np.max([c["box"][3:] for c in sel], axis=0)
        d = [(mn[i] - inv_b[i], mx[i] - inv_b[i + 3]) for i in range(3)]
        print("%-26s %-46s %-46s x%+.2f/%+.2f y%+.2f/%+.2f z%+.2f/%+.2f" % (
            o["id"], fmt(inv_b), fmt(np.concatenate([mn, mx])),
            d[0][0], d[0][1], d[1][0], d[1][1], d[2][0], d[2][1]))


if __name__ == "__main__":
    main()
