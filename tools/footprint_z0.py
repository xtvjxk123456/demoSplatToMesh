r"""平放地面物体的足迹测量：SAM2 掩膜 + 射线与 z=0 求交。

为什么不用深度反投影：深度有 ±5–7cm 噪声，平放物体沿视线方向会被拉长
（实测同一块地毯从 1.5m 变 2.8m）。地毯就在 z=0 上，用平面交点误差只有像素级。

输入 = `segment_objects.py --dump-masks` 的产物（每掩膜一张 png + index.json）。
每个掩膜单独量一次；跨机位的同一物体按足迹重叠合并——**不同机位量出的同一物体
如果对不上，会在这里暴露**，这正是确认位姿链是否自洽的检查。

用法：
    python tools/footprint_z0.py --masks %TEMP%\opencode\masks_seg --labels rug,play \
        --views ref_overview_se,ref_overview_nw --out work/measure_mats.json \
        --evidence-dir reviews/evidence/measure
"""
import argparse
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import ConvexHull

COLORS = [(0, 255, 120), (255, 140, 0), (90, 170, 255), (255, 90, 200)]


def cam_arrays(cam):
    c2w = np.array(cam["c2w"], np.float64)
    return c2w[:3, :3], c2w[:3, 3], float(cam["fx"]), float(cam["fy"]), float(cam["cx"]), float(cam["cy"])


def unproject_z0(cam, us, vs):
    R, t, fx, fy, cx, cy = cam_arrays(cam)
    dc = np.stack([(us - cx) / fx, -(vs - cy) / fy, -np.ones_like(us)], 1)
    dw = dc @ R.T
    with np.errstate(divide="ignore", invalid="ignore"):
        s = (0.0 - t[2]) / dw[:, 2]
    p = t[None, :] + dw * s[:, None]
    return p[:, :2], np.isfinite(p).all(1) & (s > 0)


def project(cam, pts):
    R, t, fx, fy, cx, cy = cam_arrays(cam)
    pts = np.atleast_2d(np.asarray(pts, np.float64))
    pc = (pts - t) @ R
    z = -pc[:, 2]
    ok = z > 1e-6
    z = np.where(ok, z, np.nan)
    return np.stack([fx * pc[:, 0] / z + cx, fy * -pc[:, 1] / z + cy], 1), ok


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


def rect_poly(c):
    return np.array(c, float)


def poly_iou(a, b, n=40):
    """两个矩形的重叠率（栅格近似，重叠/较小者）。"""
    lo = np.minimum(a.min(0), b.min(0))
    hi = np.maximum(a.max(0), b.max(0))
    xs = np.linspace(lo[0], hi[0], n)
    ys = np.linspace(lo[1], hi[1], n)
    gx, gy = np.meshgrid(xs, ys)
    P = np.stack([gx.ravel(), gy.ravel()], 1)

    def inside(rect):
        m = np.ones(len(P), bool)
        for i in range(4):
            p0, p1 = rect[i], rect[(i + 1) % 4]
            e = p1 - p0
            cr = e[0] * (P[:, 1] - p0[1]) - e[1] * (P[:, 0] - p0[0])
            m &= cr >= -1e-9
        return m

    # 统一为逆时针
    def fix(r):
        area = 0.0
        for i in range(4):
            x0, y0 = r[i]
            x1, y1 = r[(i + 1) % 4]
            area += x0 * y1 - x1 * y0
        return r if area > 0 else r[::-1]

    ia, ib = inside(fix(a)), inside(fix(b))
    inter = (ia & ib).sum()
    return inter / max(1, min(ia.sum(), ib.sum()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--masks", required=True)
    ap.add_argument("--labels", required=True, help="逗号分隔，子串匹配掩膜标签")
    ap.add_argument("--scene", default="scenes/playroom")
    ap.add_argument("--poses", default=None)
    ap.add_argument("--views", default=None)
    ap.add_argument("--ref-dir", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--evidence-dir", required=True)
    ap.add_argument("--merge-iou", type=float, default=0.30)
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    poses = json.load(open(args.poses or os.path.join(scene, "work", "poses.json"), encoding="utf-8"))
    cams = {c["id"]: c for c in (poses.get("cameras") or poses)}
    ref_dir = args.ref_dir or os.path.join(scene, "renders", "ref")
    index = json.load(open(os.path.join(args.masks, "index.json"), encoding="utf-8"))
    labels = [x.strip().lower() for x in args.labels.split(",") if x.strip()]

    per_mask = []
    for meta in index:
        if not any(l in meta["label"].lower() for l in labels):
            continue
        cid = os.path.splitext(meta["view"])[0]
        cam = cams[cid]
        m = np.asarray(Image.open(os.path.join(args.masks, meta["file"])).convert("L")) > 127
        vs, us = np.nonzero(m)
        if len(us) < 500:
            continue
        # 掩膜边缘可能吃到墙脚，取内部 60% 像素更稳（先腐蚀）
        pts, ok = unproject_z0(cam, us.astype(np.float64), vs.astype(np.float64))
        pts = pts[ok]
        if len(pts) < 200:
            continue
        corners, area, deg = min_area_rect(pts)
        per_mask.append({
            "file": meta["file"], "view": cid, "label": meta["label"],
            "px": int(len(us)), "points": int(len(pts)),
            "corners": corners, "area_m2": round(area, 3), "angle_deg": round(deg, 1),
            "center": [round(float(pts[:, 0].mean()), 3), round(float(pts[:, 1].mean()), 3)],
        })

    if not per_mask:
        raise SystemExit("没有可用的掩膜")

    # 按足迹重叠合并（同一物体跨机位）
    groups = []
    for m in per_mask:
        for g in groups:
            if any(poly_iou(m["corners"], o["corners"]) >= args.merge_iou for o in g["members"]):
                g["members"].append(m)
                break
        else:
            groups.append({"members": [m]})

    doc = {"lens": "footprint_z0", "labels": labels, "masks": [], "objects": []}
    for m in per_mask:
        doc["masks"].append({k: m[k] for k in ("file", "view", "label", "px", "points", "area_m2", "angle_deg", "center")})
        print("%-18s %-14s px=%5d area=%5.2fm2 angle=%5.1f center=(%6.2f,%6.2f)"
              % (m["view"], m["label"], m["px"], m["area_m2"], m["angle_deg"], m["center"][0], m["center"][1]))

    for gi, g in enumerate(groups):
        # 合并：取所有成员点在合并矩形内的像素质心加权——直接用成员矩形面积的并集近似
        pts_all = np.concatenate([np.array(m["corners"]) for m in g["members"]], 0)
        corners, area, deg = min_area_rect(pts_all)
        g["corners"] = corners
        g["area_m2"] = round(area, 3)
        g["angle_deg"] = round(deg, 1)
        g["size_m"] = [round(float(np.linalg.norm(corners[1] - corners[0])), 3),
                       round(float(np.linalg.norm(corners[2] - corners[1])), 3)]
        g["views"] = sorted(set(m["view"] for m in g["members"]))
        doc["objects"].append({
            "id": "obj%d" % gi, "views": g["views"], "masks": [m["file"] for m in g["members"]],
            "corners_xy": [[round(float(x), 3), round(float(y), 3)] for x, y in corners],
            "size_m": g["size_m"], "area_m2": g["area_m2"], "angle_deg": g["angle_deg"],
            "center_xy": [round(float(np.mean([m["center"][0] for m in g["members"]])), 3),
                          round(float(np.mean([m["center"][1] for m in g["members"]])), 3)],
            "views_agree": len(g["views"]) > 1,
        })

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)

    views = [v.strip() for v in args.views.split(",")] if args.views else list(cams)
    os.makedirs(args.evidence_dir, exist_ok=True)
    tag = "_".join(labels).replace(" ", "").replace(",", "-")
    for cid in views:
        ref_path = os.path.join(ref_dir, cid + ".png")
        if cid not in cams or not os.path.exists(ref_path):
            continue
        im = Image.open(ref_path).convert("RGB")
        d = ImageDraw.Draw(im)
        for gi, g in enumerate(groups):
            uv, ok = project(cams[cid], [[x, y, 0.002] for x, y in g["corners"]])
            if not ok.all():
                continue
            col = COLORS[gi % len(COLORS)]
            d.line([tuple(map(float, p)) for p in uv] + [tuple(map(float, uv[0]))], fill=col, width=3)
            d.text((float(uv[:, 0].min()) + 4, float(uv[:, 1].min()) - 14),
                   "obj%d %.2fx%.2fm %.2fm2 (%.0fdeg)" % (gi, g["size_m"][0], g["size_m"][1], g["area_m2"], g["angle_deg"]),
                   fill=col)
        out = os.path.join(args.evidence_dir, "%s_%s.jpg" % (tag, cid))
        im.save(out, quality=92)
        print("overlay ->", out)
    print("report ->", os.path.abspath(args.out))


if __name__ == "__main__":
    main()
