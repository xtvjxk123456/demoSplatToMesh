"""在已训练的 splat 上做「视图分割 -> 3D 提升 -> 聚类成物体 -> bbox」。

输入是 splat_analyzer 的产物（它已经渲好 90 个视角的 RGB + 每像素深度 + 相机）：
    out_medium/transforms.json
    out_medium/frames/frame_XXXX.png / depth_XXXX.npy

坐标约定（已用房间高度验证）：transform_matrix 是 COLMAP 式（+y 下 / +z 前），
    p_world = M @ T @ [(u-cx)/f*d, (v-cy)/f*d, d, 1]
其中 M 是 scene_config 的 world_from_transforms。

流程：
  1. FastSAM 对每帧出类别无关的掩膜；
  2. 每个掩膜按深度提升成 3D 点（世界系），算 AABB / 质心 / 点数；
  3. 跨帧把 3D AABB 重叠的掩膜并成同一物体（union-find）；
  4. 输出支持度 >= min_support 的物体，按点数排序。

用法（s2m310 环境）：
    python tools/segment_objects.py --analyzer C:\\code\\splat_analyzer\\out_medium \
        --scene scenes/playroom --out scenes/playroom/work/segments.json
"""
import argparse
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage


def iou(a, b):
    lo = np.maximum(a[:3], b[:3])
    hi = np.minimum(a[3:], b[3:])
    d = np.clip(hi - lo, 0, None)
    inter = float(np.prod(d))
    va = float(np.prod(np.clip(a[3:] - a[:3], 0, None)))
    vb = float(np.prod(np.clip(b[3:] - b[:3], 0, None)))
    u = va + vb - inter
    return inter / u if u > 0 else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--analyzer", default=None)
    ap.add_argument("--poses", default=None, help="我们的 poses.json（OpenGL c2w）")
    ap.add_argument("--renders-dir", default=None, help="我们的 RGB 渲染目录")
    ap.add_argument("--depth-dir", default=None, help="我们的深度目录（<id>_depth.npy）")
    ap.add_argument("--scene", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-frames", type=int, default=90)
    ap.add_argument("--stride", type=int, default=3, help="掩膜内采样步长（像素）")
    ap.add_argument("--conf", type=float, default=0.4)
    ap.add_argument("--iou-thr", type=float, default=0.9)
    ap.add_argument("--max-mask-frac", type=float, default=0.45,
                    help="覆盖画面超过该比例的掩膜丢弃（墙/地板）")
    ap.add_argument("--merge-iou", type=float, default=0.25)
    ap.add_argument("--min-support", type=int, default=3)
    ap.add_argument("--prompt", default=None,
                    help="文本提示（逗号分隔）。给了就用 YOLO-World 检测 + SAM2 出掩膜；不给则 FastSAM 全自动")
    ap.add_argument("--yolo", default="yolov8s-worldv2.pt")
    ap.add_argument("--sam", default="sam2_b.pt")
    ap.add_argument("--fastsam-weights", default="FastSAM-s.pt")
    ap.add_argument("--device", default="0")
    ap.add_argument("--dump-points", default=None,
                    help="把每个保留掩膜的世界点云存成 npy（<idx>_<label>.npy）+ index.json，供 fit_rects.py 拟合")
    ap.add_argument("--dump-masks", default=None,
                    help="把每个保留掩膜的像素掩膜存成 png（<idx>_<label>.png），供 z=0 足迹测量用")
    args = ap.parse_args()

    from ultralytics import FastSAM, SAM, YOLOWorld

    scene = os.path.abspath(args.scene)
    M = np.array(json.load(open(os.path.join(scene, "scene_config.json"), encoding="utf-8"))
                 ["coordinate_system"]["world_from_transforms"], float)

    views = []        # (img_path, depth_path, Wm, fx, fy, cx, cy, w, h)
    if args.poses:
        pdoc = json.load(open(args.poses, encoding="utf-8"))
        cams = pdoc.get("cameras", pdoc) if isinstance(pdoc, dict) else pdoc
        flip = np.diag([1.0, -1.0, -1.0, 1.0])
        for c in cams:
            ip = os.path.join(args.renders_dir, c["id"] + ".png")
            dp = os.path.join(args.depth_dir, c["id"] + "_depth.npy")
            if not (os.path.exists(ip) and os.path.exists(dp)):
                continue
            Wm = np.array(c["c2w"], float) @ flip        # COLMAP 相机 -> 世界（米制）
            views.append((ip, dp, Wm, float(c["fx"]), float(c["fy"]),
                          float(c["cx"]), float(c["cy"]), int(c["width"]), int(c["height"])))
        print("our poses: %d views" % len(views))
    else:
        an = os.path.abspath(args.analyzer)
        doc = json.load(open(os.path.join(an, "transforms.json"), encoding="utf-8"))
        f, cx, cy = float(doc["fl_x"]), float(doc["cx"]), float(doc["cy"])
        W, H = int(doc["w"]), int(doc["h"])
        for fi, fr in enumerate(doc["frames"][: args.max_frames]):
            dpath = os.path.join(an, fr["depth_path"].replace(".png", ".npy"))
            if not os.path.exists(dpath):
                dpath = os.path.join(an, "frames", "depth_%04d.npy" % fi)
            views.append((os.path.join(an, fr["file_path"]), dpath,
                          M @ np.array(fr["transform_matrix"], float),
                          f, f, cx, cy, W, H))
        print("analyzer frames: %d" % len(views))

    if args.prompt:
        yolo = YOLOWorld(args.yolo)
        yolo.set_classes([p.strip() for p in args.prompt.split(",") if p.strip()])
        sam_model = SAM(args.sam)
        print("prompt: %s" % args.prompt)
    else:
        model = FastSAM(args.fastsam_weights)

    masks_meta = []          # 每个掩膜: dict(label, box, n, frame)
    dump_index = []
    dump_masks = []
    print("views: %d" % len(views))

    for fi, (img, dpath, Wm, fx, fy, cx, cy, W, H) in enumerate(views):
        dep = np.load(dpath)
        if args.prompt:
            det = yolo(img, device=args.device, conf=args.conf, verbose=False)[0]
            if det.boxes is None or len(det.boxes) == 0:
                continue
            boxes = [[float(v) for v in b] for b in det.boxes.xyxy]
            confs = [float(v) for v in det.boxes.conf]
            labels = [yolo.names[int(c)] for c in det.boxes.cls]
            seg = sam_model(img, bboxes=boxes, device=args.device, verbose=False)[0]
            if seg.masks is None:
                continue
            pairs = list(zip(labels, seg.masks.data.cpu().numpy(), boxes, confs))
        else:
            det = model(img, device=args.device, retina_masks=True, imgsz=max(W, H),
                        conf=args.conf, iou=args.iou_thr, verbose=False)[0]
            if det.masks is None:
                continue
            pairs = []
            for m in det.masks.data.cpu().numpy():
                mm = m > 0.5
                ys, xs = np.where(mm)
                bb = [float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())] if xs.size else [0, 0, 0, 0]
                pairs.append(("object", m, bb, 1.0))

        for label, m, bb, conf in pairs:
            mm = m > 0.5
            frac = mm.mean()
            if frac > args.max_mask_frac:
                continue
            vv, uu = np.where(mm)
            if vv.size < 200:
                continue
            sel = (uu % args.stride == 0) & (vv % args.stride == 0)
            uu, vv = uu[sel], vv[sel]
            d = dep[vv, uu].astype(np.float64)
            ok = d > 0
            if ok.sum() < 50:
                continue
            uu, vv, d = uu[ok], vv[ok], d[ok]
            pc = np.stack([(uu - cx) / fx * d, (vv - cy) / fy * d, d, np.ones_like(d)], 1)
            pw = (pc @ Wm.T)[:, :3]
            mn, mx = pw.min(0), pw.max(0)
            ext = mx - mn
            if np.prod(np.clip(ext, 1e-3, None)) < 1e-3:   # 退化
                continue
            masks_meta.append({"frame": fi, "label": label, "conf": float(conf),
                               "bbox2d": [round(float(v), 1) for v in bb],
                               "view": os.path.basename(img),
                               "box": np.concatenate([mn, mx]),
                               "n": int(len(pw)), "frac": float(frac)})
            if args.dump_points:
                # 存原始世界点云：AABB 会把旋转的地毯量成外接方框，拟合必须用点
                os.makedirs(args.dump_points, exist_ok=True)
                slug = "".join(ch if ch.isalnum() else "_" for ch in label)
                fn = "%03d_%s.npy" % (len(masks_meta) - 1, slug)
                np.save(os.path.join(args.dump_points, fn), pw.astype(np.float32))
                dump_index.append({"file": fn, "label": label, "view": os.path.basename(img),
                                   "conf": float(conf), "n": int(len(pw)),
                                   "mask_touches_image_border": bool(
                                       mm[0].any() or mm[-1].any() or mm[:, 0].any() or mm[:, -1].any())})
            if args.dump_masks:
                # 平放物体的可靠量法：掩膜像素 + 射线与 z=0 求交（深度有 ±7cm 噪声，
                # 直接反投影会把 1.5m 的地毯沿视线方向拉成 2.8m，实测过）
                os.makedirs(args.dump_masks, exist_ok=True)
                slug = "".join(ch if ch.isalnum() else "_" for ch in label)
                fn = "%03d_%s.png" % (len(masks_meta) - 1, slug)
                Image.fromarray((mm * 255).astype(np.uint8)).save(os.path.join(args.dump_masks, fn))
                dump_masks.append({"file": fn, "label": label, "view": os.path.basename(img),
                                   "conf": float(conf)})
        if (fi + 1) % 10 == 0:
            print("  view %d/%d, masks kept %d" % (fi + 1, len(views), len(masks_meta)))

    print("masks: %d" % len(masks_meta))
    if not masks_meta:
        raise SystemExit("没有可用掩膜")

    # union-find 合并
    n = len(masks_meta)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # 只对「大小相近」的做两两比较太慢；用 3D 网格分桶加速
    cell = 0.5
    buckets = {}
    for i, m in enumerate(masks_meta):
        b = m["box"]
        for gx in range(int(np.floor(b[0] / cell)), int(np.floor(b[3] / cell)) + 1):
            for gy in range(int(np.floor(b[1] / cell)), int(np.floor(b[4] / cell)) + 1):
                for gz in range(int(np.floor(b[2] / cell)), int(np.floor(b[5] / cell)) + 1):
                    buckets.setdefault((gx, gy, gz), []).append(i)
    for idxs in buckets.values():
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                if find(i) == find(j):
                    continue
                if masks_meta[i]["label"] != masks_meta[j]["label"]:
                    continue
                if iou(masks_meta[i]["box"], masks_meta[j]["box"]) >= args.merge_iou:
                    union(i, j)

    clusters = {}
    for i in range(n):
        clusters.setdefault(find(i), []).append(i)

    objs = []
    for ids in clusters.values():
        if len(ids) < args.min_support:
            continue
        boxes = np.array([masks_meta[i]["box"] for i in ids])
        # 用中位数抑制离群（单个错掩膜不会把框拉大）
        mn = np.median(boxes[:, :3], axis=0)
        mx = np.median(boxes[:, 3:], axis=0)
        npts = int(sum(masks_meta[i]["n"] for i in ids))
        labels = sorted(set(masks_meta[i]["label"] for i in ids))
        best = max(ids, key=lambda i: masks_meta[i].get("conf", 0.0))
        ev = masks_meta[best]
        objs.append({"label": "|".join(labels), "support": len(ids), "points": npts,
                     "aabb_world": [round(float(v), 3) for v in np.concatenate([mn, mx])],
                     "evidence": {"view": ev.get("view"), "bbox2d": ev.get("bbox2d"),
                                  "conf": ev.get("conf")}})
    objs.sort(key=lambda o: (-o["support"], o["label"]))

    # 二次合并：同一物体常被切成上下两半（足迹相同、z 相邻），按足迹重叠 + z 间隙合并
    def ov(a0, a1, b0, b1):
        """两个区间重叠长度 / 较短区间长度。"""
        inter = max(0.0, min(a1, b1) - max(a0, b0))
        return inter / max(1e-6, min(a1 - a0, b1 - b0))

    def same_column(a, b):
        return (ov(a[0], a[3], b[0], b[3]) >= 0.6 and ov(a[1], a[4], b[1], b[4]) >= 0.6)

    def zgap(a, b):
        return max(0.0, max(a[2], b[2]) - min(a[5], b[5]))

    merged = True
    while merged:
        merged = False
        for i in range(len(objs)):
            for j in range(i + 1, len(objs)):
                a, b = objs[i]["aabb_world"], objs[j]["aabb_world"]
                if same_column(a, b) and zgap(a, b) <= 0.20:
                    u = [min(a[0], b[0]), min(a[1], b[1]), min(a[2], b[2]),
                         max(a[3], b[3]), max(a[4], b[4]), max(a[5], b[5])]
                    objs[i]["aabb_world"] = [round(float(v), 3) for v in u]
                    objs[i]["support"] += objs[j]["support"]
                    objs[i]["points"] += objs[j]["points"]
                    objs[i]["label"] = "|".join(sorted(set(objs[i]["label"].split("|") + objs[j]["label"].split("|"))))
                    objs.pop(j)
                    merged = True
                    break
            if merged:
                break
    objs.sort(key=lambda o: (-o["support"], o["label"]))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"source": args.analyzer or args.poses, "frames": len(views), "objects": objs}, fh,
                  ensure_ascii=False, indent=2)
    if args.dump_points:
        with open(os.path.join(args.dump_points, "index.json"), "w", encoding="utf-8") as fh:
            json.dump(dump_index, fh, ensure_ascii=False, indent=2)
        print("points -> %s (%d masks)" % (args.dump_points, len(dump_index)))
    if args.dump_masks:
        with open(os.path.join(args.dump_masks, "index.json"), "w", encoding="utf-8") as fh:
            json.dump(dump_masks, fh, ensure_ascii=False, indent=2)
        print("masks -> %s (%d masks)" % (args.dump_masks, len(dump_masks)))

    print("\n%d 个物簇（support>=%d），前 15：" % (len(objs), args.min_support))
    for o in objs[:15]:
        b = o["aabb_world"]
        print("  %-16s support=%-3d pts=%-6d  x[%+.2f,%+.2f] y[%+.2f,%+.2f] z[%+.2f,%+.2f]" % (
            o["label"], o["support"], o["points"], b[0], b[3], b[1], b[4], b[2], b[5]))
    print("\nwrote %s" % args.out)


if __name__ == "__main__":
    main()
