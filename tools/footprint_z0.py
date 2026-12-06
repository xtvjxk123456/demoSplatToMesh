r"""平放地面物体的足迹测量：SAM2 掩膜 + 射线与 z=0 求交。

为什么不用深度反投影：深度有 ±5–7cm 噪声，平放物体沿视线方向会被拉长
（实测同一块地毯从 1.5m 变 2.8m）。地毯就在 z=0 上，用平面交点误差只有像素级。

输入 = `segment_objects.py --dump-masks` 的产物（每掩膜一张 png + index.json）。
每个掩膜单独量一次，按足迹重叠合并。views_agree 检查跨机位中心差。
可用 --boundary-points 提供按掩膜文件名索引的原图外边界点，独立检查拟合外框。

用法：
    python tools/footprint_z0.py --masks %TEMP%\opencode\masks_seg --labels rug,play \
        --views ref_overview_se,ref_overview_nw --out work/measure_mats.json \
        --evidence-dir reviews/evidence/measure
"""
import argparse
from itertools import combinations
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.spatial import ConvexHull

COLORS = [(0, 255, 120), (255, 140, 0), (90, 170, 255), (255, 90, 200)]
MAX_CENTER_DELTA_M = 0.05
MAX_BOUNDARY_ERROR_M = 0.05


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


def boundary_errors(corners, points):
    """Distance from each reference point to the fitted footprint perimeter."""
    edges = np.roll(corners, -1, axis=0) - corners
    delta = points[:, None, :] - corners
    t = (delta * edges).sum(axis=2) / (edges * edges).sum(axis=1)
    return np.linalg.norm(delta - np.clip(t, 0, 1)[..., None] * edges, axis=2).min(axis=1)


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
    ap.add_argument("--boundary-points", help="按掩膜文件名索引的 JSON，值为原图外边界像素 [[u,v],...]")
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    poses = json.load(open(args.poses or os.path.join(scene, "work", "poses.json"), encoding="utf-8"))
    cams = {c["id"]: c for c in (poses.get("cameras") or poses)}
    ref_dir = args.ref_dir or os.path.join(scene, "renders", "ref")
    index = json.load(open(os.path.join(args.masks, "index.json"), encoding="utf-8"))
    labels = [x.strip().lower() for x in args.labels.split(",") if x.strip()]
    boundary_px = {}
    if args.boundary_points:
        with open(args.boundary_points, encoding="utf-8") as f:
            boundary_px = json.load(f)
        if not isinstance(boundary_px, dict):
            ap.error("--boundary-points 需要 JSON 对象")
        unknown = boundary_px.keys() - {meta["file"] for meta in index}
        if unknown:
            ap.error("外边界点对应的掩膜不在 index.json 中: " + ", ".join(sorted(unknown)))

    per_mask = []
    for meta in index:
        if not any(l in meta["label"].lower() for l in labels):
            continue
        cid = os.path.splitext(meta["view"])[0]
        cam = cams[cid]
        filename = meta["file"]
        m = np.asarray(Image.open(os.path.join(args.masks, filename)).convert("L")) > 127
        vs, us = np.nonzero(m)
        if len(us) < 500:
            continue
        pts, ok = unproject_z0(cam, us.astype(np.float64), vs.astype(np.float64))
        pts = pts[ok]
        if len(pts) < 200:
            continue
        corners, area, deg = min_area_rect(pts)
        pixels = np.empty((0, 2))
        boundary_xy = np.empty((0, 2))
        if filename in boundary_px:
            pixels = np.asarray(boundary_px[filename], dtype=float)
            if (pixels.ndim != 2 or pixels.shape[1] != 2 or not len(pixels)
                    or not np.isfinite(pixels).all() or (pixels < 0).any()
                    or (pixels >= [m.shape[1], m.shape[0]]).any()):
                ap.error(f"{filename} 的外边界点必须是原图范围内的 [u,v]")
            boundary_xy, valid = unproject_z0(cam, *pixels.T)
            if not valid.all():
                ap.error(f"{filename} 的外边界点无法投影到 z=0")
        per_mask.append({
            "file": meta["file"], "view": cid, "label": meta["label"],
            "px": int(len(us)), "points": int(len(pts)),
            "corners": corners, "area_m2": round(area, 3), "angle_deg": round(deg, 1),
            "center": pts.mean(axis=0).tolist(),
            "boundary_px": pixels, "boundary_xy": boundary_xy,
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

    print("measurement plane: z=0 in calibrated world coordinates (m)")
    doc = {"lens": "footprint_z0", "labels": labels, "masks": [], "objects": [],
           "max_center_delta_m": MAX_CENTER_DELTA_M, "max_boundary_error_m": MAX_BOUNDARY_ERROR_M}
    for m in per_mask:
        doc["masks"].append({k: m[k] for k in ("file", "view", "label", "px", "points", "area_m2", "angle_deg", "center")})
        print("%-18s %-14s px=%5d area=%5.2fm2 angle=%5.1f center=(%6.2f,%6.2f)"
              % (m["view"], m["label"], m["px"], m["area_m2"], m["angle_deg"], m["center"][0], m["center"][1]))

    for gi, g in enumerate(groups):
        # 用成员矩形的角点拟合合并后的外框。
        pts_all = np.concatenate([np.array(m["corners"]) for m in g["members"]], 0)
        corners, area, deg = min_area_rect(pts_all)
        g["corners"] = corners
        g["area_m2"] = round(area, 3)
        g["angle_deg"] = round(deg, 1)
        g["size_m"] = [round(float(np.linalg.norm(corners[1] - corners[0])), 3),
                       round(float(np.linalg.norm(corners[2] - corners[1])), 3)]
        g["views"] = sorted(set(m["view"] for m in g["members"]))

        # 跨视图中心差分析
        cross_view_deltas = [
            (a["view"], b["view"], math.dist(a["center"], b["center"]))
            for a, b in combinations(g["members"], 2)
            if a["view"] != b["view"]
        ]
        center_delta = max((d for _, _, d in cross_view_deltas), default=None)

        boundary_checks = []
        for m in g["members"]:
            if not len(m["boundary_xy"]):
                continue
            errors = boundary_errors(corners, m["boundary_xy"])
            boundary_checks.append({
                "file": m["file"], "view": m["view"], "pixels_uv": m["boundary_px"].tolist(),
                "distance_m": [round(float(e), 4) for e in errors],
                "distance_stats_m": {
                    "mean": round(float(np.mean(errors)), 4),
                    "max": round(float(np.max(errors)), 4),
                },
                "within_tolerance": bool((errors <= MAX_BOUNDARY_ERROR_M).all()),
            })
        boundary_status = "unverified"
        if any(not check["within_tolerance"] for check in boundary_checks):
            boundary_status = "fail"
        elif len({check["view"] for check in boundary_checks}) >= 2:
            boundary_status = "pass"

        doc["objects"].append({
            "id": "obj%d" % gi, "views": g["views"], "masks": [m["file"] for m in g["members"]],
            "corners_xy": [[round(float(x), 3), round(float(y), 3)] for x, y in corners],
            "size_m": g["size_m"], "area_m2": g["area_m2"], "angle_deg": g["angle_deg"],
            "center_xy": [round(float(np.mean([m["center"][0] for m in g["members"]])), 3),
                          round(float(np.mean([m["center"][1] for m in g["members"]])), 3)],
            "max_cross_view_center_delta_m": center_delta,
            "cross_view_deltas_m": [(a, b, round(d, 4)) for a, b, d in cross_view_deltas],
            "views_agree": center_delta is not None and center_delta <= MAX_CENTER_DELTA_M,
            "boundary_status": boundary_status, "boundary_checks": boundary_checks,
        })

    # 输出诊断信息
    print("\n" + "="*80)
    print("FOOTPRINT MEASUREMENT REPORT")
    print("="*80)
    for obj in doc["objects"]:
        print(f"\n[OBJ] {obj['id']} ({', '.join(obj['views'])})")
        print(f"   Size: {obj['size_m'][0]:.3f} x {obj['size_m'][1]:.3f} m (area {obj['area_m2']:.2f} m2)")
        print(f"   Center: ({obj['center_xy'][0]:+.3f}, {obj['center_xy'][1]:+.3f})")

        if obj['cross_view_deltas_m']:
            print(f"   Cross-view center deltas:")
            for v1, v2, delta in obj['cross_view_deltas_m']:
                status = "[OK]" if delta <= MAX_CENTER_DELTA_M else "[FAIL]"
                print(f"      {status} {v1} -> {v2}: {delta:.4f} m")

        if obj['boundary_checks']:
            print(f"   Boundary validation:")
            for check in obj['boundary_checks']:
                status = "[OK]" if check['within_tolerance'] else "[FAIL]"
                print(f"      {status} {check['view']}: max {check['distance_stats_m']['max']:.4f} m (mean {check['distance_stats_m']['mean']:.4f} m)")

        status_icon = "[OK]" if obj['views_agree'] else ("[UNVERIFIED]" if obj['boundary_status'] == 'unverified' else "[FAIL]")
        print(f"   Verdict: {status_icon} views_agree={obj['views_agree']}, boundary={obj['boundary_status']}")

    # 总体诊断
    all_agree = all(obj['views_agree'] for obj in doc['objects'])
    any_boundary_fail = any(obj['boundary_status'] == 'fail' for obj in doc['objects'])
    print("\n" + "="*80)
    if all_agree and not any_boundary_fail:
        print("✓ All objects passed measurement validation")
    else:
        if not all_agree:
            failed = [obj['id'] for obj in doc['objects'] if not obj['views_agree']]
            print(f"✗ Cross-view agreement failed for: {', '.join(failed)}")
        if any_boundary_fail:
            failed = [obj['id'] for obj in doc['objects'] if obj['boundary_status'] == 'fail']
            print(f"✗ Boundary validation failed for: {', '.join(failed)}")
    print("="*80 + "\n")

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
            col = COLORS[gi % len(COLORS)]
            for m in g["members"]:
                if m["view"] != cid:
                    continue
                with Image.open(os.path.join(args.masks, m["file"])) as image:
                    mask = image.convert("L").point(lambda v: 255 if v > 127 else 0)
                contour = mask.filter(ImageFilter.FIND_EDGES)
                im.paste((0, 210, 255), mask=contour)
                for u, v in m["boundary_px"]:
                    d.ellipse((u - 3, v - 3, u + 3, v + 3), outline="white", width=2)
            uv, ok = project(cams[cid], [[x, y, 0.0] for x, y in g["corners"]])
            if not ok.all():
                continue
            d.line([tuple(map(float, p)) for p in uv] + [tuple(map(float, uv[0]))], fill=col, width=3)
            d.text((float(uv[:, 0].min()) + 4, float(uv[:, 1].min()) - 14),
                   "obj%d %.2fx%.2fm %.2fm2 (%.0fdeg)" % (gi, g["size_m"][0], g["size_m"][1], g["area_m2"], g["angle_deg"]),
                   fill=col)
        d.rectangle((0, 0, 438, 22), fill="black")
        d.text((5, 4), "Cyan: input mask   White: reference points   Color: fitted footprint", fill="white")
        out = os.path.join(args.evidence_dir, "%s_%s.jpg" % (tag, cid))
        im.save(out, quality=92)
        print("overlay ->", out)
    print("report ->", os.path.abspath(args.out))


if __name__ == "__main__":
    main()
