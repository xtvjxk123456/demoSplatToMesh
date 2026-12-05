r"""测量成果的机检（不靠人看图）：把 3D 几何投影回参考图，逐项判定。

为什么要有它：把测量交给 codex 之后，主会话不该再用眼睛判对错。这里把「对不对」变成
三个可算的量：

  1. **edge_hit_pct**：把该几何（折线/四边形/盒体）投到指定机位，沿投影线按 1px 采样，
     有多少比例的采样点落在参考图 4px 内的边（Sobel 细化边）上。测量错了必然掉。
  2. **grad_median**：参考图在该处的梯度中位数。**低对比（白贴白）时 hit 低不算错**，
     这时判 `low_contrast`（不可证伪），不判 FAIL——否则会把正确的白件测量判死。
  3. **inside_room / in_frame**：几何必须在房间包围盒内、投影必须在画面内。

规格文件（`work/spec_*.json`）：
    {"items": [
      {"id": "skirt.top", "kind": "polyline", "tol_px": 4,
       "points": [[x,y,z], [x,y,z]], "views": ["ref_west_corner", "ref_overview_se"]},
      {"id": "door.leaf", "kind": "quad", "points": [[...]x4], "views": [...]},
      {"id": "stroller.box", "kind": "box", "points": [[x0,y0,z0],[x1,y1,z1]], "views": [...]}
    ]}

用法：
    python tools/measure_audit.py --scene scenes/playroom --spec work/spec_trim.json
退出码：全部 PASS / low_contrast 为 0；有 FAIL 为 1（方便 codex 自己收敛）。
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "template"))
import edge_compare  # noqa: E402

ROOM = (-2.20, 1.75, -1.75, 1.76, -0.06, 2.78)   # x0,x1,y0,y1,z0,z1（含 3cm 余量）

def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def project(cam, pts):
    c2w = np.array(cam["c2w"], np.float64)
    R, t = c2w[:3, :3], c2w[:3, 3]
    p = np.atleast_2d(np.asarray(pts, np.float64))
    pc = (p - t) @ R
    z = -pc[:, 2]
    ok = z > 1e-6
    z = np.where(ok, z, np.nan)
    return np.stack([cam["fx"] * pc[:, 0] / z + cam["cx"],
                     cam["fy"] * -pc[:, 1] / z + cam["cy"]], 1), ok


def item_segments(kind, pts):
    """把 item 变成世界空间的线段列表（用于采样）。"""
    if kind == "polyline":
        return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    if kind == "quad":
        return [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
    if kind == "box":
        lo, hi = np.array(pts[0], float), np.array(pts[1], float)
        corners = [(x, y, z) for z in (lo[2], hi[2]) for y in (lo[1], hi[1]) for x in (lo[0], hi[0])]
        idx = [(0, 1), (1, 3), (3, 2), (2, 0), (4, 5), (5, 7), (7, 6), (6, 4),
               (0, 4), (1, 5), (2, 6), (3, 7)]
        return [(corners[a], corners[b]) for a, b in idx]
    raise SystemExit("unknown kind %r" % kind)


def grad_mag(rgb):
    """**彩色**梯度：分层 Sobel 取最大。只用亮度会漏掉色度边——实测地毯红条与木地板的
    亮度几乎相同（灰度 87 vs 89），灰度边检测在地毯边界上完全失效（grad≈3）。"""
    a = rgb.astype(np.float32) / 255.0
    a = ndimage.gaussian_filter(a, (1.0, 1.0, 0.0))
    m = np.zeros(a.shape[:2], np.float32)
    for c in range(3):
        m = np.maximum(m, np.hypot(ndimage.sobel(a[..., c], axis=1),
                                   ndimage.sobel(a[..., c], axis=0)))
    return m


def color_edges(rgb, thresh=0.12):
    return grad_mag(rgb) > thresh


def sample_segment(cam, a, b, step_px=1.0):
    """把一条世界线段按投影后的像素长度采样，返回 [(u,v)]（含端点）。"""
    uv, ok = project(cam, [a, b])
    if not ok.all():
        return []
    n = max(2, int(np.linalg.norm(uv[1] - uv[0]) / step_px) + 1)
    return [(float(u), float(v)) for u, v in zip(np.linspace(uv[0][0], uv[1][0], n),
                                                np.linspace(uv[0][1], uv[1][1], n))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--poses", default=None)
    ap.add_argument("--ref-dir", default=None)
    ap.add_argument("--min-hit-pct", type=float, default=60.0)
    ap.add_argument("--tol-px", type=float, default=4.0)
    ap.add_argument("--room", default=None,
                    help="房间包围盒 x0,x1,y0,y1,z0,z1；默认内置 ROOM")
    ap.add_argument("--evidence-dir", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    room = ROOM
    if args.room:
        room = tuple(float(v) for v in args.room.split(","))
        if len(room) != 6:
            raise SystemExit("--room 需要 6 个数：x0,x1,y0,y1,z0,z1")
    poses = load_json(args.poses or os.path.join(scene, "work", "poses.json"))
    cams = {c["id"]: c for c in (poses.get("cameras") or poses)}
    ref_dir = args.ref_dir or os.path.join(scene, "renders", "ref")
    ev_dir = args.evidence_dir or os.path.join(scene, "reviews", "evidence", "measure")
    doc = load_json(args.spec)

    cache = {}
    def view_data(cid):
        if cid not in cache:
            p = os.path.join(ref_dir, cid + ".png")
            if not os.path.exists(p):
                raise SystemExit("参考图不存在：%s" % p)
            rgb = np.asarray(Image.open(p).convert("RGB"))
            e = color_edges(rgb)
            cache[cid] = (rgb, e, ndimage.distance_transform_edt(~e), grad_mag(rgb))
        return cache[cid]

    results, failed = [], 0
    for item in doc.get("items", []):
        iid = item.get("id", "item")
        pts = np.array(item["points"], float)
        tol = float(item.get("tol_px", args.tol_px))
        lo = np.array([room[0], room[2], room[4]])
        hi = np.array([room[1], room[3], room[5]])
        inside = bool(np.all(pts >= lo) and np.all(pts <= hi))
        row = {"id": iid, "kind": item.get("kind"), "inside_room": inside, "views": {}}
        segs = item_segments(item.get("kind", "polyline"), pts)
        for cid in item.get("views", []):
            rgb, edges, dist, grad = view_data(cid)
            H, W = edges.shape
            samples = []
            for a, b in segs:
                samples += sample_segment(cams[cid], a, b)
            if not samples:
                row["views"][cid] = {"status": "behind_camera"}
                continue
            u_all = np.array([s[0] for s in samples])
            v_all = np.array([s[1] for s in samples])
            m = (u_all >= 0) & (u_all < W) & (v_all >= 0) & (v_all < H)
            in_frame = float(m.mean())
            if m.sum() < 40:
                row["views"][cid] = {"status": "partial_view", "in_frame_pct": round(in_frame * 100.0, 1)}
                continue
            u = u_all[m].astype(int)
            v = v_all[m].astype(int)
            d = dist[v, u]
            g = grad[v, u]
            hit = float(np.mean(d <= tol) * 100.0)
            row["views"][cid] = {
                "edge_hit_pct": round(hit, 1),
                "median_px_to_edge": round(float(np.median(d)), 2),
                "p90_px_to_edge": round(float(np.percentile(d, 90)), 2),
                "grad_median": round(float(np.median(g)), 3),
                "in_frame_pct": round(in_frame * 100.0, 1),
                "samples": int(m.sum()),
            }
            if ev_dir:
                im = Image.open(os.path.join(ref_dir, cid + ".png")).convert("RGB")
                dr = ImageDraw.Draw(im)
                for k, (a, b) in enumerate(segs):
                    uv, ok = project(cams[cid], [a, b])
                    if ok.all():
                        dr.line([tuple(map(float, uv[0])), tuple(map(float, uv[1]))],
                                fill=(0, 255, 120), width=2)
                os.makedirs(ev_dir, exist_ok=True)
                im.save(os.path.join(ev_dir, "audit_%s_%s.jpg" % (iid.replace(".", "_"), cid)), quality=90)

        used = [v for v in row["views"].values() if "edge_hit_pct" in v]
        visible = [v for v in used if v["grad_median"] >= 0.06]
        if not inside:
            row["verdict"] = "FAIL"
            row["reason"] = "outside room bounds"
        elif not used:
            row["verdict"] = "FAIL"
            row["reason"] = "no usable view"
        elif not visible:
            # 所有机位在该处都是低对比（被家具挡住 / 白贴白）：没有证据，不判对错
            row["verdict"] = "unverified"
            row["reason"] = "所有机位在该处无可检测边（grad<0.06）"
        else:
            worst_med = max(v["median_px_to_edge"] for v in visible)
            worst_hit = min(v["edge_hit_pct"] for v in visible)
            row["worst_median_px"] = worst_med
            row["worst_edge_hit_pct"] = worst_hit
            row["visible_views"] = [cid for cid, v in row["views"].items()
                                    if v.get("grad_median", 0) >= 0.06]
            if worst_med <= tol and worst_hit >= args.min_hit_pct:
                row["verdict"] = "PASS"
            else:
                row["verdict"] = "FAIL"
                row["reason"] = ("投影线没落在参考边上：中位 %.1fpx > %.1fpx（hit %.0f%% < %.0f%%）"
                                 % (worst_med, tol, worst_hit, args.min_hit_pct))
        if row["verdict"] == "FAIL":
            failed += 1
        results.append(row)
        print("%-28s %-13s hit=%s grad=%s %s" % (
            iid, row["verdict"],
            "/".join("%.0f" % v["edge_hit_pct"] for v in row["views"].values() if "edge_hit_pct" in v),
            "/".join("%.2f" % v["grad_median"] for v in row["views"].values() if "grad_median" in v),
            row.get("reason", "")))

    out = {"lens": "measure_audit", "spec": os.path.abspath(args.spec),
           "min_hit_pct": args.min_hit_pct, "tol_px": args.tol_px,
           "items": results, "failed": failed}
    op = args.out or os.path.splitext(args.spec)[0] + "_audit.json"
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\n%d item(s), %d FAIL -> %s" % (len(results), failed, op))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
