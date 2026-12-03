"""阶段闸门检查（机器判定，不靠口头）。

设计要点（见 AGENTS.md §5）：能不能过关由脚本判定，人只负责判断"为什么没过"。
每个 stage 读固定位置的产物，按 template/gates.json 的阈值给出 pass/fail 与原因。

用法:
    python tools/gate_check.py --scene scenes/my_room --stage alignment
    python tools/gate_check.py --scene scenes/my_room --stage all --json work/gates.json
    python tools/gate_check.py --scene scenes/my_room --stage part --part desk_area
"""
import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_POLICY = os.path.join(ROOT, "template", "gates.json")


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def find_part_reviews(reviews_dir, part=None):
    pat = os.path.join(reviews_dir, "part_*.json")
    out = []
    for p in sorted(glob.glob(pat)):
        if part and os.path.basename(p) != "part_%s.json" % part:
            continue
        out.append((p, load_json(p) or {}))
    return out


def count_severity(doc):
    counts = {"block": 0, "flag": 0, "note": 0}
    for f in doc.get("findings", []) or []:
        sev = f.get("severity", "note")
        counts[sev] = counts.get(sev, 0) + 1
    return counts


def gate_alignment(scene, pol):
    calib = load_json(os.path.join(scene, "work", "calibration.json"))
    reasons = []
    if not calib:
        return False, ["work/calibration.json 不存在"], {}
    up = calib.get("up") or {}
    if "rotation" not in up:
        reasons.append("calibration.up.rotation 缺失")
    if not up.get("source"):
        reasons.append("calibration.up.source 缺失（必须注明 geometry/agent-visual/human）")
    g = up.get("gate") or {}
    if not g:
        reasons.append("calibration.up.gate 缺失（没有跑过对齐闸门）")
    else:
        p = pol["alignment"]
        metrics = {k: g.get(k) for k in ("horizontal_planes", "vertical_planes",
                                         "horizontal_support", "mass_above_floor")}
        if not g.get("pass"):
            reasons.extend(g.get("reasons") or ["对齐闸门未通过"])
        if (g.get("horizontal_planes") or 0) < p["require_horizontal_planes_min"]:
            reasons.append("水平平面数不足")
        if (g.get("vertical_planes") or 0) < p["require_vertical_planes_min"]:
            reasons.append("垂直平面数不足（可能把墙当成了地面）")
        if (g.get("horizontal_support") or 0) < p["horizontal_support_min"]:
            reasons.append("水平平面支持度不足")
        above = g.get("mass_above_floor")
        if above is None or above < p["mass_above_floor_min"]:
            reasons.append("质量重心未落在地面平面上方（可能上下颠倒）")
        return not reasons, reasons, metrics
    return not reasons, reasons, {}


def gate_inventory(scene, pol):
    inv = load_json(os.path.join(scene, "work", "inventory.json"))
    if not inv:
        return False, ["work/inventory.json 不存在"], {}
    objs = inv.get("objects") or []
    p = pol["inventory"]
    reasons = []
    if len(objs) < p["min_objects"]:
        reasons.append("物件数为 %d，少于 %d" % (len(objs), p["min_objects"]))
    missing_zone = [o.get("id", "?") for o in objs if not o.get("zone")]
    if missing_zone and p["require_every_object_has_zone"]:
        reasons.append("%d 个物件缺少 zone：%s" % (len(missing_zone), ", ".join(missing_zone[:5])))
    low = sum(1 for o in objs if (o.get("confidence") or "high") == "low")
    ratio = (low / len(objs)) if objs else 0.0
    if ratio > p["max_low_confidence_ratio"]:
        reasons.append("低置信度物件占比 %.0f%% 超过 %.0f%%"
                       % (100 * ratio, 100 * p["max_low_confidence_ratio"]))
    metrics = {"objects": len(objs), "low_confidence": low, "low_ratio": round(ratio, 3),
               "artefacts": len(inv.get("artefacts") or [])}
    return not reasons, reasons, metrics


def gate_partition(scene, pol):
    """P2-D 闸门：inventory 每件恰好归属一个 part；seam 两侧 part 都存在；zone_frame 齐备。"""
    inv = load_json(os.path.join(scene, "work", "inventory.json"))
    part = load_json(os.path.join(scene, "work", "partition.json"))
    own = load_json(os.path.join(scene, "work", "ownership.json"))
    cfg = load_json(os.path.join(scene, "scene_config.json"))
    reasons = []
    if not inv:
        return False, ["work/inventory.json 不存在（P2-B 未完成）"], {}
    if not part:
        return False, ["work/partition.json 不存在"], {}
    if not own:
        reasons.append("work/ownership.json 不存在")
    if not cfg:
        return False, ["scene_config.json 不存在"], {}

    parts = part.get("parts") or []
    frames = (cfg.get("coordinate_system") or {}).get("zone_frames") or {}
    inv_ids = [o.get("id") for o in (inv.get("objects") or []) if o.get("id")]

    claimed, part_ids = [], set()
    for p in parts:
        pid = p.get("id")
        part_ids.add(pid)
        f = os.path.join(scene, p.get("file") or "")
        if not p.get("file") or not os.path.exists(f):
            reasons.append("%s 的 file 不存在：%s" % (pid, p.get("file")))
        if p.get("zone_frame") not in frames:
            reasons.append("%s 的 zone_frame %r 不在 scene_config.zone_frames" % (pid, p.get("zone_frame")))
        claimed.extend(p.get("objects") or [])

    for oid in sorted(set(claimed)):
        if claimed.count(oid) > 1:
            reasons.append("物件被多个 part 重复认领：%s" % oid)
    for oid in inv_ids:
        if oid not in claimed:
            reasons.append("inventory 物件无人认领：%s" % oid)
    for oid in claimed:
        if oid not in inv_ids:
            reasons.append("partition 里的物件不在 inventory：%s" % oid)

    owners = (own or {}).get("owners") or {}
    for pid in sorted(part_ids):
        if pid not in owners:
            reasons.append("ownership.json 缺少 owner：%s" % pid)


    seam_ids = []
    seam_path = os.path.join(scene, "parts", "seams.py")
    if os.path.exists(seam_path):
        ns = {}
        try:
            with open(seam_path, "r", encoding="utf-8") as f:
                exec(compile(f.read(), seam_path, "exec"), ns)
            seam_ids = list((ns.get("SEAMS") or {}).keys())
            for sid, s in (ns.get("SEAMS") or {}).items():
                for pid in (s.get("parts") or []):
                    if pid not in part_ids:
                        reasons.append("seam %s 引用了不存在的 part：%s" % (sid, pid))
        except Exception as e:
            reasons.append("parts/seams.py 无法执行：%s" % e)
    else:
        reasons.append("parts/seams.py 不存在")

    for s in (own or {}).get("seams") or []:
        if s.get("id") not in seam_ids:
            reasons.append("ownership 里的 seam %r 未在 parts/seams.py 定义" % s.get("id"))

    metrics = {"parts": len(part_ids), "objects": len(inv_ids),
               "seams": len(seam_ids), "zone_frames": len(frames)}
    return not reasons, reasons, metrics


def gate_part(scene, pol, part=None, key="part"):
    reviews = find_part_reviews(os.path.join(scene, "reviews"), part)
    if not reviews:
        return False, ["没有 part 评审产物（reviews/part_*.json）"], {}
    p = pol.get(key) or pol["part"]
    reasons, metrics = [], {}
    for path, doc in reviews:
        name = os.path.basename(path)
        counts = count_severity(doc)
        if doc.get("status") == "no_geometry":
            metrics[name] = {"status": "no_geometry", "counts": counts}
            continue
        m = doc.get("metrics") or {}
        med = m.get("model_to_ref_median_px")
        cov = m.get("coverage_2px_pct")
        metrics[name] = {"counts": counts,
                         "model_to_ref_median_px": med,
                         "coverage_2px_pct": cov,
                         "median_edge_px_ref_only": m.get("median_edge_px")}
        if med is None or cov is None:
            reasons.append("%s 缺少 metrics.model_to_ref_median_px / coverage_2px_pct"
                           "（旧口径评审需按 edge_compare 新指标重生成）" % name)
            continue
        if med > p["model_to_ref_median_px_max"]:
            reasons.append("%s 模型边->参考边中位误差 %.2fpx > %.2fpx"
                           % (name, med, p["model_to_ref_median_px_max"]))
        if cov < p["coverage_2px_min"]:
            reasons.append("%s 2px 内覆盖率 %.1f%% < %.1f%%"
                           % (name, cov, p["coverage_2px_min"]))
        if counts["block"] > p["block_max"]:
            reasons.append("%s 有 %d 个 block finding" % (name, counts["block"]))
    return not reasons, reasons, metrics


def gate_assemble(scene, pol):
    rep = load_json(os.path.join(scene, "work", "assemble_report.json"))
    if not rep:
        return False, ["work/assemble_report.json 不存在"], {}
    p = pol["assemble"]
    reasons = []
    failed = rep.get("failed") or []
    if len(failed) > p["load_failures_max"]:
        reasons.append("%d 个 part 装配失败：%s"
                       % (len(failed), ", ".join(str(f.get("file")) for f in failed[:5])))
    metrics = {"built": len(rep.get("built") or []), "failed": len(failed),
               "objects": rep.get("objects"), "device": rep.get("device")}
    return not reasons, reasons, metrics


def gate_audit(scene, pol, lens=None):
    reviews_dir = os.path.join(scene, "reviews")
    paths = sorted(glob.glob(os.path.join(reviews_dir, "audit_*.json")))
    if lens:
        paths = [p for p in paths if os.path.basename(p) == "audit_%s.json" % lens]
    if not paths:
        return False, ["没有 audit_*.json"], {}
    p = pol["audit"]
    reasons, metrics = [], {}
    for path in paths:
        doc = load_json(path) or {}
        name = os.path.basename(path)
        counts = count_severity(doc)
        metrics[name] = counts
        if counts["block"] > p["block_max"]:
            reasons.append("%s 有 %d 个 block finding" % (name, counts["block"]))
    return not reasons, reasons, metrics


def gate_converge(scene, pol):
    path = os.path.join(scene, "work", "metrics.jsonl")
    if not os.path.exists(path):
        return False, ["work/metrics.jsonl 不存在"], {}
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    if not rows:
        return False, ["metrics.jsonl 为空"], {}
    p = pol["converge"]
    waves = sorted({r.get("wave") for r in rows if r.get("wave") is not None})
    metrics = {"waves": len(waves), "rows": len(rows), "latest_wave": waves[-1] if waves else None}
    if len(waves) > p["max_waves"]:
        return False, ["迭代轮次 %d 超过上限 %d" % (len(waves), p["max_waves"])], metrics
    return True, [], metrics


GATES = {
    "alignment": lambda s, p, o: gate_alignment(s, p),
    "inventory": lambda s, p, o: gate_inventory(s, p),
    "partition": lambda s, p, o: gate_partition(s, p),
    "part": lambda s, p, o: gate_part(s, p, o.get("part")),
    "part_detail": lambda s, p, o: gate_part(s, p, o.get("part"), key="part_detail"),
    "assemble": lambda s, p, o: gate_assemble(s, p),
    "audit": lambda s, p, o: gate_audit(s, p, o.get("lens")),
    "converge": lambda s, p, o: gate_converge(s, p),
}


def main():
    ap = argparse.ArgumentParser(description="Stage gate checker.")
    ap.add_argument("--scene", required=True)
    ap.add_argument("--stage", required=True,
                    choices=list(GATES) + ["all"])
    ap.add_argument("--part", default=None)
    ap.add_argument("--lens", default=None)
    ap.add_argument("--policy", default=DEFAULT_POLICY)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    scene = os.path.abspath(args.scene)
    policy = load_json(args.policy) or {}
    stages = [s for s in GATES if s != "part_detail"] if args.stage == "all" else [args.stage]

    results, ok_all = {}, True
    for st in stages:
        ok, reasons, metrics = GATES[st](scene, policy, {"part": args.part, "lens": args.lens})
        ok_all &= ok
        results[st] = {"pass": ok, "reasons": reasons, "metrics": metrics}
        print("[%s] %s" % ("PASS" if ok else "FAIL", st))
        for r in reasons:
            print("   - %s" % r)

    if args.json:
        out = os.path.abspath(args.json)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"scene": scene, "pass": ok_all, "stages": results}, f,
                      ensure_ascii=False, indent=2)
        print("Report -> %s" % out)

    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
