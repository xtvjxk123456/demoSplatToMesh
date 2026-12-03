"""1px 外轮廓 + 内部特征边缘对齐对比（CLI + 库）。

来源：hinderling/splat-to-model 的做法（未声明许可证，此处按其公开算法重写）。
左：参考图 + 1px 品红边；中：模型图 + 1px 青边；右：叠加，黄色 = 1px 内重合。

相对上游的修补：--batch 支持一次跑多个机位并输出排序摘要，
因为单张图看不出趋势，需要按误差排名。

用法:
    python template/edge_compare.py ref.jpg render.jpg out.jpg --title "Front"
    python template/edge_compare.py --batch poses.json --out-dir renders/edges
"""
import argparse
import json
import os

import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw

MAGENTA = np.array([255, 45, 165], dtype=np.uint8)
CYAN = np.array([0, 235, 255], dtype=np.uint8)
YELLOW = np.array([255, 245, 90], dtype=np.uint8)


def extract_thinned_edges(rgb, thresh=32.0):
    """Sobel + 非极大值抑制 + 细化的 1px 边缘。"""
    gray = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    gray = ndimage.gaussian_filter(gray, sigma=1.0)
    gx = ndimage.sobel(gray, axis=1)
    gy = ndimage.sobel(gray, axis=0)
    mag = np.hypot(gx, gy)
    ang = (np.degrees(np.arctan2(gy, gx)) + 180.0) % 180.0
    m_pad = np.pad(mag, 1, mode="edge")
    c = m_pad[1:-1, 1:-1]
    nms = (((ang < 22.5) | (ang >= 157.5)) & (c >= m_pad[1:-1, :-2]) & (c >= m_pad[1:-1, 2:])
           | (((ang >= 67.5) & (ang < 112.5)) & (c >= m_pad[:-2, 1:-1]) & (c >= m_pad[2:, 1:-1]))
           | (((ang >= 22.5) & (ang < 67.5)) & (c >= m_pad[:-2, :-2]) & (c >= m_pad[2:, 2:]))
           | (((ang >= 112.5) & (ang < 157.5)) & (c >= m_pad[:-2, 2:]) & (c >= m_pad[2:, :-2])))
    edges = nms & (mag > thresh)
    nbrs = ndimage.convolve(edges.astype(np.uint8), np.ones((3, 3), dtype=np.uint8), mode="constant")
    return edges & (nbrs >= 3)


def make_3panel_edge_compare(ref_im, model_im, title="View", edge_thresh=32.0):
    """返回 (image, metrics)。

    指标口径（2026-12-03 改）：
      - model_to_ref_* 是**单方向**：模型边到最近参考边的距离。闸门用它，
        因为参考图是 splat 渲染，含大量纹理边（书脊/贴纸/地毯），双向中位数
        会被这些边主导，几何完全正确也到不了 1.5px。
      - ref_to_ref 方向只作参考，不进闸门。
      - coverage_2px = 模型边里 2px 内有参考边的比例。
    """
    ref_rgb = np.asarray(ref_im.convert("RGB"))
    md_rgb = np.asarray(model_im.convert("RGB"))
    if ref_rgb.shape != md_rgb.shape:
        md_rgb = np.asarray(model_im.convert("RGB").resize(
            (ref_rgb.shape[1], ref_rgb.shape[0]), Image.Resampling.LANCZOS))
    H, W = ref_rgb.shape[:2]

    sp_e = extract_thinned_edges(ref_rgb, thresh=edge_thresh)
    md_e = extract_thinned_edges(md_rgb, thresh=edge_thresh)
    sp_dil = ndimage.binary_dilation(sp_e, iterations=1)
    md_dil = ndimage.binary_dilation(md_e, iterations=1)
    match = (sp_e & md_dil) | (md_e & sp_dil)

    d_md = ndimage.distance_transform_edt(~sp_e)[md_e] if md_e.any() else np.array([])
    d_sp = ndimage.distance_transform_edt(~md_e)[sp_e] if sp_e.any() else np.array([])
    if d_md.size and d_sp.size:
        med_px = float(np.median(np.concatenate([d_md, d_sp])))
        match_pct = 100.0 * float((md_e & sp_dil).sum()) / float(md_e.sum() + 1e-6)
        metrics = {
            "median_edge_px": round(med_px, 3),          # 双向，仅作参考
            "match_pct": round(match_pct, 2),            # 模型边 1px 内命中率
            "model_to_ref_median_px": round(float(np.median(d_md)), 3),
            "model_to_ref_p90_px": round(float(np.percentile(d_md, 90)), 3),
            "coverage_1px_pct": round(100.0 * float((d_md <= 1.0).mean()), 2),
            "coverage_2px_pct": round(100.0 * float((d_md <= 2.0).mean()), 2),
            "coverage_4px_pct": round(100.0 * float((d_md <= 4.0).mean()), 2),
            "ref_to_model_median_px": round(float(np.median(d_sp)), 3),
            "ref_edges": int(sp_e.sum()),
            "model_edges": int(md_e.sum()),
        }
    else:
        metrics = {
            "median_edge_px": None, "match_pct": 0.0,
            "model_to_ref_median_px": None, "model_to_ref_p90_px": None,
            "coverage_1px_pct": 0.0, "coverage_2px_pct": 0.0, "coverage_4px_pct": 0.0,
            "ref_to_model_median_px": None,
            "ref_edges": int(sp_e.sum()), "model_edges": int(md_e.sum()),
        }

    p1 = ref_rgb.copy()
    p1[sp_e] = (p1[sp_e].astype(np.float32) * 0.25 + MAGENTA * 0.75).astype(np.uint8)
    p2 = md_rgb.copy()
    p2[md_e] = (p2[md_e].astype(np.float32) * 0.25 + CYAN * 0.75).astype(np.uint8)
    p3 = np.clip(md_rgb.astype(np.float32) * 0.70, 0, 255).astype(np.uint8)
    p3[sp_e] = (p3[sp_e].astype(np.float32) * 0.15 + MAGENTA * 0.85).astype(np.uint8)
    p3[md_e] = (p3[md_e].astype(np.float32) * 0.15 + CYAN * 0.85).astype(np.uint8)
    p3[match] = YELLOW

    out = Image.new("RGB", (W * 3 + 8, H + 26), (12, 13, 16))
    labels = [f"REFERENCE + EDGES (Magenta) - {title}",
              f"3D MODEL + EDGES (Cyan) - {title}",
              f"EDGE OVERLAY: model->ref med={metrics['model_to_ref_median_px']}px "
              f"cov2px={metrics['coverage_2px_pct']}% (Yellow=Match)"]
    for i, (arr, lbl) in enumerate(zip([p1, p2, p3], labels)):
        im = Image.fromarray(arr)
        d = ImageDraw.Draw(im)
        d.rectangle([4, 4, W - 4, 26], fill=(0, 0, 0))
        d.text((10, 9), lbl, fill=(255, 255, 255))
        out.paste(im, (i * (W + 4), 0))

    df = ImageDraw.Draw(out)
    y0 = H + 5
    x_cur = 12
    for col, txt in [((255, 45, 165), "Reference Edges"), ((0, 235, 255), "3D Model Edges"),
                     ((255, 245, 90), "Exact Match (<=1px)")]:
        df.rectangle([x_cur, y0 + 2, x_cur + 12, y0 + 14], fill=col)
        df.text((x_cur + 17, y0 + 2), txt, fill=(225, 225, 225))
        x_cur += 17 + len(txt) * 6 + 22
    return out, metrics


def run_batch(batch_path, out_dir):
    with open(batch_path, "r", encoding="utf-8") as f:
        items = json.load(f)
    if isinstance(items, dict):
        items = items.get("poses", [])
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for it in items:
        pid = it.get("id", "pose")
        ref = it["ref"]
        mdl = it.get("render") or it.get("model")
        if not mdl or not os.path.exists(mdl):
            rows.append({"id": pid, "status": "missing_render", "render": mdl})
            print("  %-20s SKIP (no render)" % pid)
            continue
        out, m = make_3panel_edge_compare(
            Image.open(ref), Image.open(mdl), title=it.get("title", pid),
            edge_thresh=float(it.get("thresh", 32.0)))
        dst = os.path.join(out_dir, "%s_edges.jpg" % pid)
        out.save(dst, quality=94)
        if m["model_to_ref_median_px"] is None:      # 某一侧完全没有检出边
            rows.append({"id": pid, "status": "no_edges", "image": dst, **m})
            print("  %-20s NO EDGES (ref=%d model=%d) -> %s"
                  % (pid, m["ref_edges"], m["model_edges"], dst))
            continue
        rows.append({"id": pid, "status": "ok", "image": dst, **m})
        print("  %-20s model->ref med=%.2fpx cov2px=%5.1f%% (ref_edges=%d model_edges=%d)"
              % (pid, m["model_to_ref_median_px"], m["coverage_2px_pct"],
                 m["ref_edges"], m["model_edges"]))

    ok = [r for r in rows if r["status"] == "ok"]
    ok.sort(key=lambda r: (-r["model_to_ref_median_px"], r["coverage_2px_pct"]))
    summary = os.path.join(out_dir, "summary.json")
    with open(summary, "w", encoding="utf-8") as f:
        json.dump({"poses": rows,
                   "metric": "model_to_ref（单方向）+ coverage_2px；median_edge_px 为双向仅参考",
                   "worst_first": [r["id"] for r in ok],
                   "no_edges": [r["id"] for r in rows if r["status"] == "no_edges"]},
                  f, ensure_ascii=False, indent=2)
    if ok:
        med = float(np.median([r["model_to_ref_median_px"] for r in ok]))
        cov = float(np.median([r["coverage_2px_pct"] for r in ok]))
        worst = ok[0]
        print("\n%d/%d ok | model->ref median %.2fpx | cov2px median %.1f%% | worst: %s (%.2fpx)"
              % (len(ok), len(rows), med, cov, worst["id"], worst["model_to_ref_median_px"]))
    else:
        print("\n0/%d ok | 没有任何一帧两侧都检出边" % len(rows))


def main():
    p = argparse.ArgumentParser(description="1-px edge alignment comparison.")
    p.add_argument("reference", nargs="?", help="参考图")
    p.add_argument("render", nargs="?", help="模型渲染图")
    p.add_argument("output", nargs="?", help="输出三联动图")
    p.add_argument("--title", default="Matched View")
    p.add_argument("--thresh", type=float, default=32.0)
    p.add_argument("--batch", default=None, help="批量：json [{id,ref,render}]")
    p.add_argument("--out-dir", default=None)
    args = p.parse_args()

    if args.batch:
        if not args.out_dir:
            raise SystemExit("--batch needs --out-dir")
        run_batch(args.batch, args.out_dir)
        return

    if not (args.reference and args.render and args.output):
        raise SystemExit("need reference render output, or --batch/--out-dir")
    out, m = make_3panel_edge_compare(
        Image.open(args.reference), Image.open(args.render), args.title, args.thresh)
    out.save(args.output, quality=94)
    if m["model_to_ref_median_px"] is None:
        print("Saved %s | 模型或参考一侧没有检出边（ref_edges=%d model_edges=%d）"
              % (args.output, m["ref_edges"], m["model_edges"]))
    else:
        print("Saved %s | model->ref median=%.2fpx | cov2px=%.1f%% | (双向 median=%.2fpx)"
              % (args.output, m["model_to_ref_median_px"], m["coverage_2px_pct"],
                 m["median_edge_px"]))


if __name__ == "__main__":
    main()
