"""单区评审：渲 part-only → 逐机位算边缘指标 → 写 reviews/part_<id>.json + 证据小图。

为什么要有它：之前的 6 份 review 是手写的，数值和代码对不上，坐标一改全部作废。
评审必须可复现：同样的输入重跑一次，得到的数与图必须一样。

用法（系统 python 跑；内部会调 Blender 与 edge_compare）:
    python tools/review_part.py --scene scenes/playroom --part north_wall \
        --blender "D:\\software\\blender-5.3.0-windows-x64\\blender.exe"

前置：参考图必须已存在（P2-C 产物）
    python tools/splat_render_gpu.py --ply ... --cameras work/poses.json \
        --out-dir renders/ref --unit-scale ... --floor-units ... --up-vector=...
没有参考图时本工具**明确失败**，不会编数。

机位选择（机器判定，不是人挑）：
  把该 part 的 AABB 投影到每个机位，算它在画面里的覆盖率；取覆盖率 >= --min-coverage
  的机位（默认 6%）。少于 2 个就取覆盖率最高的 2 个。这样“这个 part 在该机位可见”
  有可复算的依据。

渲染口径（2026-12-03 改）：
  装配时额外带上 shell，只隐藏其它 part。只渲 part 时，墙上的门/柜是「黑底上的白块」，
  那条轮廓边在参考图里并不存在（白门对奶白墙），实测把 south_wall 抬到 40.79px。
  评分时再按该 part 的投影包围框裁剪，避免 shell 的长边稀释 part 的误差。
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from datetime import datetime

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "template"))
import edge_compare  # noqa: E402

EVIDENCE_W = 520


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(p, doc):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)


def project(cam, p):
    c2w = np.array(cam["c2w"], np.float64)
    pc = c2w[:3, :3].T @ (np.asarray(p, float) - c2w[:3, 3])
    x, y, z = pc[0], -pc[1], -pc[2]
    if z <= 1e-6:
        return None
    return (cam["fx"] * x / z + cam["cx"], cam["fy"] * y / z + cam["cy"])


def projected_coverage(cam, mn, mx, n=5):
    """AABB 在画面里的占比：盒内采样，取可见点投影后的包围盒。

    不能用「8 个角 + 任一角在相机后就返回 0」的写法：shell 这类把机位包在盒里的 part，
    必然每帧都有一个角在后方，于是 8 个机位全判 0，选机位退化成按名字排序。
    """
    us, vs = [], []
    for x in np.linspace(mn[0], mx[0], n):
        for y in np.linspace(mn[1], mx[1], n):
            for z in np.linspace(mn[2], mx[2], n):
                uv = project(cam, (x, y, z))
                if uv is None:
                    continue
                us.append(uv[0])
                vs.append(uv[1])
    if not us:
        return 0.0
    w = float(cam["width"])
    h = float(cam["height"])
    # 与画面求交后再算面积
    u0, u1 = max(0.0, min(us)), min(w, max(us))
    v0, v1 = max(0.0, min(vs)), min(h, max(vs))
    if u1 <= u0 or v1 <= v0:
        return 0.0
    return (u1 - u0) * (v1 - v0) / (w * h)


def projected_bbox(cam, mn, mx, scale=1.0, pad=24):
    """该 part 在画面里的包围框（图像像素）。用它把评分限制在 part 自己的范围，
    否则 shell 的长边会把 part 的误差稀释掉。"""
    us, vs = [], []
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                uv = project(cam, (mx[0] if i else mn[0], mx[1] if j else mn[1], mx[2] if k else mn[2]))
                if uv is None:
                    continue
                us.append(uv[0] * scale)
                vs.append(uv[1] * scale)
    if not us:
        return None
    W, H = cam["width"] * scale, cam["height"] * scale
    u0 = max(0, int(min(us)) - pad)
    u1 = min(int(W), int(max(us)) + pad)
    v0 = max(0, int(min(vs)) - pad)
    v1 = min(int(H), int(max(vs)) + pad)
    if u1 - u0 < 32 or v1 - v0 < 32:
        return None
    return (u0, v0, u1, v1)


def part_aabb(scene, part_id):
    """装配 part+shell，再只取该 part 自己对象的 AABB。

    为什么要带 shell：只渲 part 时，墙上的门/柜是「黑底上的白块」，那条轮廓边在参考图里
    并不存在（白门对奶白墙），会把指标抬到几十 px（实测 south_wall 40.79px）。带上 shell
    后 part 有真实背景，边缘才和参考图可比。
    为什么 AABB 只取自己的对象：带 shell 后整体 AABB 会把机位包进去，选机位就失真了。

    为什么 shell 渲染**整场景**（2026-12-04 换口径）：shell 是墙/地/顶本身，它的踢脚线、
    天花线脚在参考图里被家具挡着。只渲 shell 时这些线整条露出来，变成参考图里不存在的边
    （实测加踢脚线后 ref_north_stairs 5.83 → 9.22px、shell 5.42 → 8.11）。参考图是完整房间，
    所以 shell 的对照也必须带家具，遮挡关系才一致。其它 part 仍是 part+shell。
    """
    only = None if part_id == "shell" else "%s,shell" % part_id
    tmp = os.path.join(tempfile.gettempdir(), "s2m_review_%s.blend" % part_id)
    report = os.path.join(tempfile.gettempdir(), "s2m_review_%s.json" % part_id)
    cmd = [BLENDER, "-b", "--python", os.path.join(ROOT, "template", "assemble_scene.py"),
           "--", "--config", CFG]
    if only:
        cmd += ["--only", only]
    cmd += ["--out", tmp, "--report", report, "--skip-pack"]
    run(cmd, "assemble --only %s" % (only or "<all>"))
    dump = os.path.join(tempfile.gettempdir(), "s2m_aabb_%s.json" % part_id)
    run([BLENDER, "-b", tmp, "--python", os.path.join(ROOT, "tools", "dump_aabb.py"),
         "--", dump], "dump aabb")
    data = load_json(dump)
    own = {k: v for k, v in data.items() if v.get("owner") == part_id}
    if not own:
        return tmp, None, None
    mn = [min(v["mn"][i] for v in own.values()) for i in range(3)]
    mx = [max(v["mx"][i] for v in own.values()) for i in range(3)]
    return tmp, mn, mx


def run(cmd, what):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        tail = (r.stdout or "")[-1500:] + (r.stderr or "")[-1500:]
        raise SystemExit("[%s] 失败（exit %d）\n%s" % (what, r.returncode, tail))
    return r.stdout


def main():
    global BLENDER, CFG
    ap = argparse.ArgumentParser(description="Render a part-only scene and score it against reference views.")
    ap.add_argument("--scene", required=True)
    ap.add_argument("--part", required=True)
    ap.add_argument("--blender", required=True)
    ap.add_argument("--poses", default=None, help="默认 <scene>/work/poses.json")
    ap.add_argument("--ref-dir", default=None, help="默认 <scene>/renders/ref")
    ap.add_argument("--out", default=None, help="默认 <scene>/reviews/part_<id>.json")
    ap.add_argument("--evidence-dir", default=None, help="默认 <scene>/reviews/evidence")
    ap.add_argument("--min-coverage", type=float, default=0.06)
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--thresh", type=float, default=32.0)
    ap.add_argument("--min-edges", type=int, default=300,
                    help="模型边少于该值的机位不参与评分：白门对白墙时渲染几乎没有边，指标是噪声")
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    CFG = os.path.join(scene, "scene_config.json")
    BLENDER = args.blender
    poses_path = args.poses or os.path.join(scene, "work", "poses.json")
    ref_dir = args.ref_dir or os.path.join(scene, "renders", "ref")
    out_path = args.out or os.path.join(scene, "reviews", "part_%s.json" % args.part)
    ev_dir = args.evidence_dir or os.path.join(scene, "reviews", "evidence")

    poses = load_json(poses_path)
    cams = poses.get("cameras") or poses
    missing = [c["id"] for c in cams if not os.path.exists(os.path.join(ref_dir, c["id"] + ".png"))]
    if missing:
        raise SystemExit(
            "参考图缺失：%s\n先跑 P2-C 渲染参考图：\n"
            "  python tools/splat_render_gpu.py --ply <ply> --cameras %s --out-dir %s "
            "--unit-scale <m> --floor-units <z> --up-vector=<x,y,z>"
            % (", ".join(missing[:4]) + (" ..." if len(missing) > 4 else ""), poses_path, ref_dir))

    tmp_blend, mn, mx = part_aabb(scene, args.part)
    if mn is None:
        doc = {
            "lens": "part", "part": args.part,
            "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "generator": "tools/review_part.py",
            "status": "no_geometry",
            "scope": "%s 当前不建几何（例如东墙只有贴纸/墙面本身由 shell 提供），无需边缘评分。" % args.part,
            "pose_policy": {"used": [], "not_applicable": [c["id"] for c in cams]},
            "metrics": {},
            "findings": [],
        }
        save_json(out_path, doc)
        print("part %s 无几何 -> 写 no_geometry 评审：%s" % (args.part, out_path))
        return
    print("part bbox: (%.2f,%.2f,%.2f) - (%.2f,%.2f,%.2f)" % (*mn, *mx))

    # 机位选择：按该 part 的屏占比
    scored = [(projected_coverage(c, mn, mx), c["id"]) for c in cams]
    scored.sort(key=lambda t: (-t[0], t[1]))
    if scored[0][0] <= 0.0:
        raise SystemExit("该 part 在全部机位上都不可见（屏占比全为 0），先确认 AABB 或机位是否正确")
    used = [pid for cov, pid in scored if cov >= args.min_coverage]
    if len(used) < 2:
        used = [pid for _, pid in scored[:2]]
    not_applicable = [pid for cov, pid in scored if pid not in used]

    # 渲染 part-only
    render_dir = os.path.join(tempfile.gettempdir(), "s2m_review_%s_render" % args.part)
    os.makedirs(render_dir, exist_ok=True)
    run([BLENDER, "-b", tmp_blend, "--python", os.path.join(ROOT, "tools", "blender_cam_render.py"),
         "--", "--cameras", poses_path, "--out-dir", render_dir, "--samples", str(args.samples)],
        "render part")

    # 逐机位比边缘
    per_pose = {}
    medians, covs = [], []
    os.makedirs(os.path.join(ev_dir, args.part), exist_ok=True)
    for c in cams:
        pid = c["id"]
        ref = os.path.join(ref_dir, pid + ".png")
        mdl = os.path.join(render_dir, pid + ".png")
        if not os.path.exists(mdl):
            continue
        ref_im = Image.open(ref).convert("RGB")
        mdl_im = Image.open(mdl).convert("RGB")
        if mdl_im.size != ref_im.size:
            mdl_im = mdl_im.resize(ref_im.size, Image.Resampling.LANCZOS)
        # 只评该 part 落在画面里的那块：带 shell 渲染后，不裁的话 shell 的长边会把 part 的误差稀释
        box = projected_bbox(c, mn, mx, scale=ref_im.width / float(c["width"]))
        if box:
            ref_im = ref_im.crop(box)
            mdl_im = mdl_im.crop(box)
        img, m = edge_compare.make_3panel_edge_compare(
            ref_im, mdl_im, title=pid, edge_thresh=args.thresh)
        ev = os.path.join(ev_dir, args.part, "%s_edges.jpg" % pid)
        img.save(ev, quality=90)
        # 证据缩略图（入库用）
        thumb = os.path.join(ev_dir, args.part, "%s_edges_small.jpg" % pid)
        if img.width > EVIDENCE_W:
            img.resize((EVIDENCE_W, int(img.height * EVIDENCE_W / img.width)),
                       Image.Resampling.LANCZOS).save(thumb, quality=82)
            ev_rel = os.path.relpath(thumb, scene).replace("\\", "/")
        else:
            ev_rel = os.path.relpath(ev, scene).replace("\\", "/")
        few = m.get("model_edges", 0) < args.min_edges
        per_pose[pid] = dict(m, image=ev_rel, used=(pid in used) and not few,
                             skipped="too_few_model_edges" if few else None)
        if pid in used and not few:
            if m["model_to_ref_median_px"] is not None:
                medians.append(m["model_to_ref_median_px"])
                covs.append(m["coverage_2px_pct"])

    if not medians:
        raise SystemExit("选中的机位里没有任何一帧同时检出两侧边缘，无法评分")

    med = float(np.median(medians))
    cov = float(np.median(covs))
    findings = []
    if med > 5.0:
        findings.append({
            "id": "f.part.%s.001" % args.part, "severity": "flag", "owner_part": args.part,
            "summary": "单区阶段模型边->参考边中位误差 %.2fpx（阈值 5.0）" % med,
            "evidence": [per_pose[p]["image"] for p in used[:2]],
            "metric": {"model_to_ref_median_px": med, "coverage_2px_pct": cov},
            "fix_hint": "按最差机位对齐该区几何；别调整机位来迁就模型",
        })
    if cov < 40.0:
        findings.append({
            "id": "f.part.%s.002" % args.part, "severity": "flag", "owner_part": args.part,
            "summary": "2px 内覆盖率 %.1f%%（阈值 40%%）" % cov,
            "evidence": [per_pose[p]["image"] for p in used[:2]],
            "metric": {"coverage_2px_pct": cov, "model_to_ref_median_px": med},
            "fix_hint": "覆盖率低通常意味着该区的物体缺失或轮廓形状差得远，先补形体再谈细节",
        })

    doc = {
        "lens": "part",
        "part": args.part,
        "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "generator": "tools/review_part.py",
        "scope": "只评 %s 负责的物体；其他 part 的轮廓在本轮必然对不上，这是单区阶段的预期，全画面判定在 P2-F 拼装后。" % args.part,
        "pose_policy": {
            "method": "按该 part AABB 的屏幕覆盖率选机位（阈值 %.0f%%），不是人工挑" % (100 * args.min_coverage),
            "used": used,
            "not_applicable": not_applicable,
            "coverage": {pid: round(c, 4) for c, pid in scored},
        },
        "metrics": {
            "model_to_ref_median_px": round(med, 3),
            "coverage_2px_pct": round(cov, 1),
            "metric_definition": "对 used 机位取中位数；单方向（模型边→最近参考边）+ 2px 覆盖率，见 template/edge_compare.py",
            "per_pose": per_pose,
        },
        "findings": findings,
    }
    save_json(out_path, doc)
    print("\n%d/%d 机位参与评分（%d 个因模型边过少跳过） | model->ref median %.2fpx | cov2px %.1f%%"
          % (len(medians), len(cams), sum(1 for v in per_pose.values() if v.get("skipped")), med, cov))
    print("Review -> %s" % out_path)


if __name__ == "__main__":
    main()
