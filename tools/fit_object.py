r"""把 `segment_objects.py --dump-points` 的 3D 点云拟合成可用的几何量。

为什么不用它输出的 AABB：AABB 会把斜放的地毯量成外接方框（实测 `rug` 的外接框
1.0×1.5m，而它实际是 ~2.6×1.8 的矩形）。这里直接在 XY 平面拟合最小面积矩形。

用法（系统 python 即可）：
    python tools/fit_object.py --points %TEMP%\opencode\pts --labels rug \
        --views ref_overview_se,ref_overview_nw --out work/measure_rug.json \
        --evidence-dir reviews/evidence/measure
"""
import argparse
from itertools import combinations
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import ConvexHull


def load_index(points_dir):
    with open(os.path.join(points_dir, "index.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def collect(points_dir, idx, labels):
    pts, used = [], []
    for meta in idx:
        lab = meta["label"].lower()
        if not any(l.lower() in lab for l in labels):
            continue
        p = np.load(os.path.join(points_dir, meta["file"]))
        pts.append(p[:, :3])
        used.append(meta)
    if not pts:
        raise SystemExit("没有匹配 %r 的点云" % (labels,))
    return pts, used


def trim(pts, zmax=None, pct=(0.5, 99.5)):
    lo = np.percentile(pts, pct[0], axis=0)
    hi = np.percentile(pts, pct[1], axis=0)
    m = np.all((pts >= lo) & (pts <= hi), axis=1)
    if zmax is not None:
        m &= pts[:, 2] <= zmax
    return pts[m]


def min_area_rect(pts, step=0.25):
    try:
        poly = pts[ConvexHull(pts).vertices]
    except Exception:
        poly = pts
    best = None
    for deg in np.arange(0, 90, step):
        th = math.radians(deg)
        c, s = math.cos(th), math.sin(th)
        u = poly[:, 0] * c + poly[:, 1] * s
        v = -poly[:, 0] * s + poly[:, 1] * c
        w, h = u.max() - u.min(), v.max() - v.min()
        if best is None or w * h < best[0] - 1e-9:
            best = (w * h, th, u.min(), u.max(), v.min(), v.max())
    area, th, u0, u1, v0, v1 = best
    c, s = math.cos(th), math.sin(th)
    corners = [[uu * c - vv * s, uu * s + vv * c] for uu, vv in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
    return np.array(corners), float(area), float(math.degrees(th))


def project(cam, pts):
    c2w = np.array(cam["c2w"], np.float64)
    R, t = c2w[:3, :3], c2w[:3, 3]
    pts = np.atleast_2d(np.asarray(pts, np.float64))
    pc = (pts - t) @ R
    z = -pc[:, 2]
    ok = z > 1e-6
    z = np.where(ok, z, np.nan)
    return np.stack([cam["fx"] * pc[:, 0] / z + cam["cx"], cam["fy"] * -pc[:, 1] / z + cam["cy"]], 1), ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--points", required=True)
    ap.add_argument("--labels", required=True, help="逗号分隔，子串匹配（rug / play mat / stroller）")
    ap.add_argument("--scene", default=None)
    ap.add_argument("--poses", default=None)
    ap.add_argument("--views", default=None, help="出叠加图的机位；默认全部有图的")
    ap.add_argument("--ref-dir", default=None)
    ap.add_argument("--zmax", type=float, default=None, help="平放物体：丢掉高于该 z 的点")
    ap.add_argument("--box3d", action="store_true", help="同时给 3D 包围盒（立着的物体用）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--evidence-dir", required=True)
    args = ap.parse_args()

    scene = os.path.abspath(args.scene or "scenes/playroom")
    poses = json.load(open(args.poses or os.path.join(scene, "work", "poses.json"), encoding="utf-8"))
    cams = {c["id"]: c for c in (poses.get("cameras") or poses)}
    ref_dir = args.ref_dir or os.path.join(scene, "renders", "ref")
    labels = [x.strip() for x in args.labels.split(",") if x.strip()]

    clouds, used = collect(args.points, load_index(args.points), labels)
    raw = np.concatenate(clouds, axis=0).astype(np.float64)
    pts = trim(raw, args.zmax)
    corners, area, deg = min_area_rect(pts[:, :2])
    size = [float(np.linalg.norm(corners[1] - corners[0])), float(np.linalg.norm(corners[2] - corners[1]))]
    doc = {
        "labels": labels,
        "masks_used": [{"file": u["file"], "view": u["view"], "n": u["n"]} for u in used],
        "points_raw": int(len(raw)), "points_used": int(len(pts)),
        "footprint": {
            "corners_xy": [[round(float(x), 3), round(float(y), 3)] for x, y in corners],
            "size_m": [round(size[0], 3), round(size[1], 3)],
            "area_m2": round(area, 3),
            "angle_deg": round(deg, 1),
            "center_xy": [round(float(pts[:, 0].mean()), 3), round(float(pts[:, 1].mean()), 3)],
        },
        "z_range": [round(float(np.percentile(pts[:, 2], 1)), 3), round(float(np.percentile(pts[:, 2], 99)), 3)],
    }
    if args.box3d:
        lo = np.percentile(pts, 0.5, axis=0)
        hi = np.percentile(pts, 99.5, axis=0)
        doc["aabb_world"] = [[round(float(v), 3) for v in lo], [round(float(v), 3) for v in hi]]
        doc["size_xyz_m"] = [round(float(h - l), 3) for l, h in zip(lo, hi)]
        by_view = {}
        for cloud, meta in zip(clouds, used):
            by_view.setdefault(meta["view"], []).append((cloud, meta.get("mask_touches_image_border")))
        view_boxes = []
        for view, members in by_view.items():
            points = trim(np.concatenate([cloud for cloud, _ in members]), args.zmax)
            if not len(points):
                continue
            bounds = np.percentile(points, [0.5, 99.5], axis=0)
            clipped = [flag for _, flag in members]
            view_boxes.append({
                "view": view,
                "aabb_world": bounds.tolist(),
                "center_world": bounds.mean(axis=0).tolist(),
                "mask_touches_image_border": True if any(clipped) else None if None in clipped else False,
            })
        doc["view_boxes"] = view_boxes
        doc["max_cross_view_center_delta_m"] = max(
            (math.dist(a["center_world"], b["center_world"]) for a, b in combinations(view_boxes, 2)),
            default=None,
        )

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)

    views = [v.strip() for v in args.views.split(",")] if args.views else list(cams)
    os.makedirs(args.evidence_dir, exist_ok=True)
    tag = "_".join(labels).replace(" ", "_")
    for cid in views:
        ref_path = os.path.join(ref_dir, cid + ".png")
        if cid not in cams or not os.path.exists(ref_path):
            continue
        im = Image.open(ref_path).convert("RGB")
        d = ImageDraw.Draw(im)
        top = doc["aabb_world"][1][2] if args.box3d else 0.002
        ring = [[x, y, top] for x, y in doc["footprint"]["corners_xy"]]
        uv, ok = project(cams[cid], ring)
        if ok.all():
            d.line([tuple(map(float, p)) for p in uv] + [tuple(map(float, uv[0]))], fill=(0, 255, 120), width=3)
        if args.box3d:
            lo, hi = np.array(doc["aabb_world"][0]), np.array(doc["aabb_world"][1])
            for z in (lo[2], hi[2]):
                box = [[lo[0], lo[1], z], [hi[0], lo[1], z], [hi[0], hi[1], z], [lo[0], hi[1], z]]
                uv2, ok2 = project(cams[cid], box)
                if ok2.all():
                    d.line([tuple(map(float, p)) for p in uv2] + [tuple(map(float, uv2[0]))],
                           fill=(0, 220, 255), width=2)
            for x, y in ((lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])):
                uv3, ok3 = project(cams[cid], [[x, y, lo[2]], [x, y, hi[2]]])
                if ok3.all():
                    d.line([tuple(map(float, p)) for p in uv3], fill=(0, 220, 255), width=2)
        d.text((8, 8), "%s  %s  %.2fx%.2fm  area=%.2fm2  angle=%.1f"
               % (tag, cid, size[0], size[1], area, deg), fill=(255, 255, 255))
        out = os.path.join(args.evidence_dir, "%s_%s.jpg" % (tag, cid))
        im.save(out, quality=92)
        print("overlay ->", out)
    print(json.dumps(doc["footprint"], ensure_ascii=False))
    if args.box3d:
        print("aabb", doc["aabb_world"], "size", doc["size_xyz_m"])


if __name__ == "__main__":
    main()
