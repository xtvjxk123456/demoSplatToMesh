"""点提示 SAM2 分割：给一个（世界坐标 → 投影到像素的）点，取目标物体的掩膜。

为什么需要它：YOLO-World 在**俯视**参考图上是分布外样本，`rug`/`carpet` 基本检不出
（实测 900px 俯视图只有 1 个 0.04 置信度的 `play mat` 小框）。SAM2 本身与类别无关，
给点就能分；点由世界坐标投影得到，不靠肉眼读像素。

用法（s2m310 环境）：
    python tools/point_segment.py --poses scenes/playroom/work/poses_measure.json \
        --view meas_floor_wide --image %TEMP%\opencode\meas_ref\meas_floor_wide.png \
        --world "-0.69,0.43" --label rug --out-dir %TEMP%\opencode\masks_pt
"""
import argparse
import json
import os

import numpy as np
from PIL import Image, ImageDraw


def project(cam, pts):
    c2w = np.array(cam["c2w"], np.float64)
    R, t = c2w[:3, :3], c2w[:3, 3]
    pc = (np.asarray(pts, np.float64) - t) @ R
    z = -pc[:, 2]
    ok = z > 1e-6
    z = np.where(ok, z, np.nan)
    return np.stack([cam["fx"] * pc[:, 0] / z + cam["cx"], cam["fy"] * -pc[:, 1] / z + cam["cy"]], 1), ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--poses", required=True)
    ap.add_argument("--view", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--world", required=False, help="世界 XY（z=0 假定）：x,y 或 x1,y1;x2,y2")
    ap.add_argument("--box-world", default=None,
                    help="世界 XY 外接框 x0,y0,x1,y1，投到画面当 SAM2 的 box 提示。条纹/拼块物体"
                         "只给点会把单条纹（实测地毯一条 57px 宽）分出来，必须给框")
    ap.add_argument("--label", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--sam", default="sam2_b.pt")
    ap.add_argument("--device", default="0")
    ap.add_argument("--min-px", type=int, default=800)
    ap.add_argument("--max-frac", type=float, default=0.45)
    args = ap.parse_args()

    poses = json.load(open(args.poses, encoding="utf-8"))
    cams = {c["id"]: c for c in (poses.get("cameras") or poses)}
    cam = cams[args.view]

    pts = []
    for chunk in (args.world or "").split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        x, y = [float(v) for v in chunk.split(",")[:2]]
        pts.append([x, y, 0.0])
    box = None
    if args.box_world:
        x0, y0, x1, y1 = [float(v) for v in args.box_world.split(",")]
        corners = [[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0]]
        cuv, cok = project(cam, corners)
        if not cok.all():
            raise SystemExit("box 的角不在相机前方")
        pad = 4.0
        box = [float(cuv[:, 0].min()) - pad, float(cuv[:, 1].min()) - pad,
               float(cuv[:, 0].max()) + pad, float(cuv[:, 1].max()) + pad]
    if not pts and box is None:
        raise SystemExit("至少要给 --world 或 --box-world")

    pix = []
    if pts:
        uv, ok = project(cam, pts)
        if not ok.all():
            raise SystemExit("种子点不在相机前方")
        pix = [[float(u), float(v)] for u, v in uv]

    from ultralytics import SAM
    model = SAM(args.sam)
    kw = {"device": args.device, "verbose": False}
    if pix:
        kw.update(points=[p for p in pix], labels=[1] * len(pix))
    if box is not None:
        kw.update(bboxes=[box])
    res = model(args.image, **kw)[0]
    if res.masks is None:
        raise SystemExit("SAM2 没有返回掩膜")
    masks = res.masks.data.cpu().numpy() > 0.5
    if masks.ndim == 2:
        masks = masks[None]
    # 多个候选时不是简单取并集：
    #   有点 → 选包含种子点最多、面积最大；
    #   只有框 → 选面积不超过 1.3×框面积里最大的（再大就是整块地板了）。
    box_area = None
    if box is not None:
        box_area = max(1.0, (box[2] - box[0]) * (box[3] - box[1]))
    best, best_key = None, None
    for m in masks:
        area = int(m.sum())
        inside = sum(1 for u, v in pix
                     if 0 <= int(v) < m.shape[0] and 0 <= int(u) < m.shape[1] and m[int(v), int(u)])
        if pix:
            key = (inside, area)
        elif box_area is not None and area > 1.3 * box_area:
            key = (0, -area)
        else:
            key = (1, area)
        if best_key is None or key > best_key:
            best, best_key = m, key
    mask = best
    frac = float(mask.mean())
    if mask.sum() < args.min_px or frac > args.max_frac:
        raise SystemExit("掩膜不合格：px=%d frac=%.2f" % (int(mask.sum()), frac))

    os.makedirs(args.out_dir, exist_ok=True)
    idx_name = "index.json"
    index = []
    p = os.path.join(args.out_dir, idx_name)
    if os.path.exists(p):
        index = json.load(open(p, encoding="utf-8"))
    n = len(index)
    slug = "".join(ch if ch.isalnum() else "_" for ch in args.label)
    fn = "%03d_%s.png" % (n, slug)
    Image.fromarray((mask * 255).astype(np.uint8)).save(os.path.join(args.out_dir, fn))
    index.append({"file": fn, "label": args.label, "view": os.path.basename(args.image),
                  "conf": 1.0, "points": pix})
    with open(p, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    im = Image.open(args.image).convert("RGB")
    from scipy import ndimage
    edge = mask & ~ndimage.binary_erosion(mask, iterations=2)
    ys, xs = np.nonzero(edge)
    arr = np.asarray(im).copy()
    arr[ys, xs] = [0, 255, 120]
    im = Image.fromarray(arr)
    d = ImageDraw.Draw(im)
    if box is not None:
        d.rectangle([box[0], box[1], box[2], box[3]], outline=(0, 200, 255), width=2)
    for u, v in pix:
        d.ellipse([u - 6, v - 6, u + 6, v + 6], outline=(255, 40, 40), width=2)
    im.save(os.path.join(args.out_dir, "%s_overlay.jpg" % os.path.splitext(fn)[0]), quality=92)
    print("mask %s px=%d frac=%.3f -> %s" % (fn, int(mask.sum()), frac, args.out_dir))


if __name__ == "__main__":
    main()
