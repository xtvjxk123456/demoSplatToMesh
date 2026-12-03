"""把 splat_analyzer 的 interactions.json 换到米制场景坐标，并与 inventory 对账。

splat_analyzer 给出的是 **splat 坐标系下的轴对齐盒**（position + size）。
本场景的 splat→world 变换是 scene_config.world_from_transforms（= unit_to_m × R + 地面平移）。
盒子在 splat 里轴对齐，变换后在世界里不一定轴对齐 → 取变换后 8 角的 AABB。

用法：
    python tools/import_boxes.py --analyzer C:\\code\\splat_analyzer\\out_medium\\interactions.json \
        --scene scenes/playroom --out scenes/playroom/work/detected_boxes.json
"""
import argparse
import json
import os

import numpy as np

# label -> inventory id（只映射确定存在的）
LABEL_TO_ID = {
    "bookshelf": "north.bookcase_open",
    "desk": "north.desk_wall_mounted",
    "door": "south.door_main",
    "staircase": "south.staircase",
    "wardrobe": "west.wardrobe_closed",
    "stroller": "west.stroller",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--analyzer", required=True)
    ap.add_argument("--scene", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    cfg = json.load(open(os.path.join(scene, "scene_config.json"), encoding="utf-8"))
    M = np.array(cfg["coordinate_system"]["world_from_transforms"], float)
    inv = json.load(open(os.path.join(scene, "work", "inventory.json"), encoding="utf-8"))
    inv_by_id = {o["id"]: o for o in inv.get("objects", [])}

    doc = json.load(open(args.analyzer, encoding="utf-8"))
    out = []
    for o in doc.get("objects", []):
        p = np.array([o["position"]["x"], o["position"]["y"], o["position"]["z"]], float)
        s = np.array([o["scale"]["x"], o["scale"]["y"], o["scale"]["z"]], float)
        corners = []
        for sx in (-0.5, 0.5):
            for sy in (-0.5, 0.5):
                for sz in (-0.5, 0.5):
                    q = p + np.array([sx * s[0], sy * s[1], sz * s[2]])
                    corners.append((M @ np.append(q, 1.0))[:3])
        c = np.array(corners)
        mn, mx = c.min(0), c.max(0)
        out.append({
            "label": o["label"],
            "votes": len(o.get("frames") or []),
            "peak_score": max([f.get("score", 0) for f in (o.get("frames") or [])] or [0]),
            "center_world": [round(float(v), 3) for v in (mn + mx) / 2],
            "size_world": [round(float(v), 3) for v in (mx - mn)],
            "aabb_world": [round(float(v), 3) for v in mn] + [round(float(v), 3) for v in mx],
        })

    out.sort(key=lambda d: (-d["votes"], d["label"]))
    print("%-10s %5s %6s  %-24s %-22s" % ("label", "votes", "peak", "center (x,y,z)", "size (dx,dy,dz)"))
    for d in out:
        print("%-10s %5d %6.2f  (%+.2f,%+.2f,%+.2f)     (%.2f,%.2f,%.2f)" % (
            d["label"], d["votes"], d["peak_score"], *d["center_world"], *d["size_world"]))

    print("\n-- 与 inventory 对账（只比已映射的 id；Δ = 检测 - 清单，单位 m）--")
    for d in out:
        oid = LABEL_TO_ID.get(d["label"])
        if not oid or oid not in inv_by_id or not inv_by_id[oid].get("bbox_m"):
            continue
        b = inv_by_id[oid]["bbox_m"]
        inv_c = [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2]
        inv_s = [b[3] - b[0], b[4] - b[1], b[5] - b[2]]
        dc = [d["center_world"][i] - inv_c[i] for i in range(3)]
        ds = [d["size_world"][i] - inv_s[i] for i in range(3)]
        print("  %-24s votes=%-3d Δc=(%+.2f,%+.2f,%+.2f)  Δsize=(%+.2f,%+.2f,%+.2f)" % (
            oid, d["votes"], *dc, *ds))

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"source": os.path.abspath(args.analyzer),
                       "transform": "scene_config.world_from_transforms",
                       "objects": out}, f, ensure_ascii=False, indent=2)
        print("\nwrote %s" % args.out)


if __name__ == "__main__":
    main()
