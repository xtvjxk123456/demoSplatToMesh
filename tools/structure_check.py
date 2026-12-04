r"""双向结构检查：单件物体是否**解释了参考图里该由它解释的边**。

为什么不用 `part` 闸门那套指标（docs/TASKS.md §K）：
  - 它是单方向的（模型边 → 最近参考边），缺内容永远不扣分；
  - 「最近任意边」在参考图这种纹理密集的图上很容易蒙对；
  - 按 part 裁剪，`shell` 会被拿去和楼梯/家具的边比。

这里的口径：
  1. 用 `render_obj_mask.py` 渲出该物体的剪影（它自己占哪些像素），不靠猜；
  2. **explained_ref**：落在剪影里的参考边里，多远有模型边能解释（↔ 缺内容会掉）
  3. **explained_model**：落在剪影里的模型边里，多远有参考边能解释（旧口径）
  4. **boundary**：剪影轮廓到最近参考边的距离（物体在哪，参考图的物体就在哪）
  5. **density**：剪影内模型边 / 参考边（内容多寡的粗信号）

用法：
    python tools/structure_check.py --scene scenes/playroom \
        --model-dir %TEMP%\opencode\model --mask-dir %TEMP%\opencode\masks \
        --groups "South_Door,Floor_Mat*,West_Stroller" --out reviews/structure_objects.json
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "template"))
import edge_compare  # noqa: E402

EVID_W = 520


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def load_mask(paths):
    m = None
    for p in paths:
        a = np.asarray(Image.open(p).convert("L")) > 127
        m = a if m is None else (m | a)
    return m


def boundary(mask, occ=None, border=2):
    """剪影外轮廓。排除贴图像边框的像素（物体出画时那条边不是参考图的物体边：
    实测 West_Wardrobe 在 ref_west_corner 出画 -> 46px 假报警）。"""
    inner = ndimage.binary_erosion(mask, iterations=1)
    b = mask & ~inner
    if border:
        b[:border, :] = False
        b[-border:, :] = False
        b[:, :border] = False
        b[:, -border:] = False
    if occ is not None:
        b &= ~ndimage.binary_dilation(occ, iterations=1)
    return b


def grad_mag(rgb):
    """参考图的梯度强度（与 edge_compare 同一套预处理），用来判断「参考图这里有没有边可见」。"""
    gray = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    gray = ndimage.gaussian_filter(gray, sigma=1.0)
    gx = ndimage.sobel(gray, axis=1)
    gy = ndimage.sobel(gray, axis=0)
    return np.hypot(gx, gy)


def compare(ref_rgb, mdl_rgb, mask, occ=None, thresh=32.0, tol=3.0):
    ref_e = edge_compare.extract_thinned_edges(ref_rgb, thresh=thresh)
    mdl_e = edge_compare.extract_thinned_edges(mdl_rgb, thresh=thresh)
    if ref_rgb.shape != mdl_rgb.shape:
        raise SystemExit("ref/model size mismatch")
    area = ndimage.binary_dilation(mask, iterations=1)
    ref_in = ref_e & area
    mdl_in = mdl_e & area
    bnd = boundary(mask, occ)
    out = {
        "coverage_pct": round(100.0 * float(mask.mean()), 2),
        "ref_edges_in": int(ref_in.sum()),
        "model_edges_in": int(mdl_in.sum()),
        "boundary_px": int(bnd.sum()),
        "ring_px": int(area.sum()),
    }
    if ref_in.sum() < 40 or mdl_in.sum() < 40:
        out["status"] = "too_few_edges"
        return out
    d_ref = ndimage.distance_transform_edt(~ref_e)
    d_mdl = ndimage.distance_transform_edt(~mdl_e)
    dr = d_mdl[ref_in]
    dm = d_ref[mdl_in]
    out.update({
        "status": "ok",
        "explained_ref_pct": round(100.0 * float((dr <= tol).mean()), 1),
        "ref_to_model_median_px": round(float(np.median(dr)), 2),
        "ref_to_model_p90_px": round(float(np.percentile(dr, 90)), 2),
        "explained_model_pct": round(100.0 * float((dm <= tol).mean()), 1),
        "model_to_ref_median_px": round(float(np.median(dm)), 2),
        "density_ratio": round(float(mdl_in.sum()) / float(ref_in.sum()), 2),
    })
    if bnd.sum() >= 20:
        bd = d_ref[bnd]
        out["boundary_median_px"] = round(float(np.median(bd)), 2)
        out["boundary_ok_pct"] = round(100.0 * float((bd <= tol).mean()), 1)
        # 参考图在剪影上的平均梯度：白柜贴白墙时这个值很低，说明「这一帧看不出边界」，
        # 此时 boundary_ok 低不代表模型错。只作旁证，不做筛选（筛了会变成循环论证）。
        g = grad_mag(ref_rgb)
        out["boundary_grad_median"] = round(float(np.median(g[bnd])), 1)
    else:
        out["boundary_median_px"] = None
        out["boundary_ok_pct"] = None
        out["boundary_grad_median"] = None
    return out


def evidence(ref_im, mdl_im, mask, ref_e, mdl_e, tol, path, occ=None):
    """左：参考图 + 剪影轮廓 + 未解释参考边（红）；右：模型 + 剪影轮廓。"""
    w, h = ref_im.size
    ref_rgb = np.asarray(ref_im.convert("RGB")).copy()
    mdl_rgb = np.asarray(mdl_im.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)).copy()
    d_mdl = ndimage.distance_transform_edt(~mdl_e)
    area = ndimage.binary_dilation(mask, iterations=1)
    ref_in = ref_e & area
    unexp = ref_in & (d_mdl > tol)
    exp = ref_in & (d_mdl <= tol)

    def paint(rgb, edge_mask, color, alpha):
        c = np.array(color, np.float32)
        rgb[edge_mask] = (rgb[edge_mask].astype(np.float32) * (1 - alpha) + c * alpha).astype(np.uint8)

    paint(ref_rgb, exp, (255, 245, 90), 0.85)
    paint(ref_rgb, unexp, (255, 40, 40), 0.85)
    for rgb in (ref_rgb, mdl_rgb):
        paint(rgb, boundary(mask, occ), (0, 235, 120), 0.9)
    p1 = Image.fromarray(ref_rgb)
    p2 = Image.fromarray(mdl_rgb)
    gap = 4
    sheet = Image.new("RGB", (w * 2 + gap, h + 22), (12, 13, 16))
    d = ImageDraw.Draw(sheet)
    d.text((8, 5), "REFERENCE: yellow=explained by model, red=unexplained", fill=(235, 235, 235))
    d.text((w + gap + 8, 5), "MODEL: green = object silhouette", fill=(235, 235, 235))
    sheet.paste(p1, (0, 22))
    sheet.paste(p2, (w + gap, 22))
    sheet = sheet.resize((EVID_W, int(sheet.height * EVID_W / sheet.width)), Image.Resampling.LANCZOS)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    sheet.save(path, quality=92)


def main():
    ap = argparse.ArgumentParser(description="Per-object two-way structure check.")
    ap.add_argument("--scene", required=True)
    ap.add_argument("--poses", default=None)
    ap.add_argument("--ref-dir", default=None)
    ap.add_argument("--model-dir", required=True, help="整场景模型渲染（与 ref 同机位同名）")
    ap.add_argument("--mask-dir", required=True, help="tools/render_obj_mask.py 的输出目录")
    ap.add_argument("--groups", required=True, help="逗号分隔；支持 `前缀*`")
    ap.add_argument("--out", default=None)
    ap.add_argument("--evidence-dir", default=None)
    ap.add_argument("--thresh", type=float, default=32.0)
    ap.add_argument("--tol", type=float, default=3.0)
    ap.add_argument("--min-coverage", type=float, default=0.01)
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    poses = load_json(args.poses or os.path.join(scene, "work", "poses.json"))
    cams = poses.get("cameras") or poses
    ref_dir = args.ref_dir or os.path.join(scene, "renders", "ref")
    ev_dir = args.evidence_dir or os.path.join(scene, "reviews", "evidence", "structure")
    out_path = args.out or os.path.join(scene, "reviews", "structure_objects.json")
    masks = sorted(glob.glob(os.path.join(args.mask_dir, "*__*.png")))
    if not masks:
        raise SystemExit("mask-dir 里没有 <pose>__<name>.png：先跑 tools/render_obj_mask.py")

    doc = {"lens": "structure", "generator": "tools/structure_check.py",
           "tol_px": args.tol, "groups": {}, "poses": [c["id"] for c in cams]}
    for g in [x.strip() for x in args.groups.split(",") if x.strip()]:
        rows = {}
        pooled = {"ref_in": 0, "mdl_in": 0, "exp_ref": 0, "exp_mdl": 0}
        for cam in cams:
            cid = cam.get("id")
            ref_p = os.path.join(ref_dir, "%s.png" % cid)
            mdl_p = os.path.join(args.model_dir, "%s.png" % cid)
            if not (os.path.exists(ref_p) and os.path.exists(mdl_p)):
                rows[cid] = {"status": "missing_image"}
                continue
            tag = g.replace("*", "star")
            hit = os.path.join(args.mask_dir, "%s__%s.png" % (cid, tag))
            if not os.path.exists(hit):
                rows[cid] = {"status": "missing_mask", "expected": os.path.basename(hit)}
                continue
            mask = load_mask([hit])
            if mask is None or mask.mean() < args.min_coverage:
                rows[cid] = {"status": "not_in_view", "coverage_pct": round(100.0 * float(mask.mean()), 2)}
                continue
            occ = None
            ref_im = Image.open(ref_p).convert("RGB")
            mdl_im = Image.open(mdl_p).convert("RGB")
            if ref_im.size != (int(cam["width"]), int(cam["height"])):
                ref_im = ref_im.resize((int(cam["width"]), int(cam["height"])), Image.Resampling.LANCZOS)
            if mdl_im.size != ref_im.size:
                mdl_im = mdl_im.resize(ref_im.size, Image.Resampling.LANCZOS)
            r = compare(np.asarray(ref_im), np.asarray(mdl_im), mask, occ, args.thresh, args.tol)
            rows[cid] = r
            if r.get("status") == "ok":
                ref_e = edge_compare.extract_thinned_edges(np.asarray(ref_im), args.thresh)
                mdl_e = edge_compare.extract_thinned_edges(np.asarray(mdl_im), args.thresh)
                evidence(ref_im, mdl_im, mask, ref_e, mdl_e, args.tol,
                         os.path.join(ev_dir, "%s_%s.jpg" % (os.path.basename(g).replace("*", "star"), cid)), occ)
                pooled["ref_in"] += r["ref_edges_in"]
                pooled["mdl_in"] += r["model_edges_in"]
                pooled["exp_ref"] += int(round(r["explained_ref_pct"] / 100.0 * r["ref_edges_in"]))
                pooled["exp_mdl"] += int(round(r["explained_model_pct"] / 100.0 * r["model_edges_in"]))
        ok = [k for k, v in rows.items() if v.get("status") == "ok"]
        agg = {"poses_used": len(ok)}
        if ok:
            bnd_px = sum(rows[k].get("boundary_px") or 0 for k in ok)
            bnd_ok = sum((rows[k]["boundary_ok_pct"] or 0.0) / 100.0 * (rows[k].get("boundary_px") or 0) for k in ok)
            agg.update({
                "explained_ref_pct": round(100.0 * pooled["exp_ref"] / max(1, pooled["ref_in"]), 1),
                "unexplained_ref_pct": round(100.0 * (1 - pooled["exp_ref"] / max(1, pooled["ref_in"])), 1),
                "explained_model_pct": round(100.0 * pooled["exp_mdl"] / max(1, pooled["mdl_in"]), 1),
                "density_ratio": round(pooled["mdl_in"] / max(1, pooled["ref_in"]), 2),
                "boundary_ok_pct": round(100.0 * bnd_ok / max(1, bnd_px), 1),
                "ref_edges": pooled["ref_in"], "model_edges": pooled["mdl_in"],
                "worst_pose": min(ok, key=lambda k: rows[k]["explained_ref_pct"]),
                "worst_explained_ref_pct": rows[min(ok, key=lambda k: rows[k]["explained_ref_pct"])]["explained_ref_pct"],
            })
        doc["groups"][g] = {"aggregate": agg, "per_pose": rows}
        print("%-24s bnd_ok=%5s%%  ref_exp=%5s%%  mdl_exp=%5s%%  density=%5s  worst=%s" % (
            g, agg.get("boundary_ok_pct"), agg.get("explained_ref_pct"), agg.get("explained_model_pct"),
            agg.get("density_ratio"), agg.get("worst_pose")))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print("report ->", out_path)


if __name__ == "__main__":
    main()
