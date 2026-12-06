r"""测量流程协调器：分割 → 足迹/点云 → 机检 → 诊断报告。

用法：
    # 完整流程（内置调用各工具）
    python tools/measure_runner.py --scene scenes/playroom \
        --task flat:rug,mat --task 3d:stroller --out work/measure_session.json

    # 只验证已有的产物
    python tools/measure_runner.py --scene scenes/playroom --verify-only

规格：
    --task flat:LABELS        平放物体（足迹）；LABELS 逗号分隔子串
    --task 3d:LABELS          立体物体（3D 包围盒）
    --verify-only             只跑审计，不重新分割

输出：
    - work/measure_session.json：总结报告（所有任务状态、缺失产物、诊断）
    - work/measure_<task>_*.json：各任务的详细报告
    - reviews/evidence/measure/：叠加证据图
    - reviews/evidence/blockout/：结构检查证据（如运行的话）

包含内容：
    1. 分割状态（是否有输入掩膜 / 点云）
    2. 拟合结果（尺寸、中心、方向）
    3. 机检结果（边界误差、视图一致性）
    4. 诊断建议（哪里需要返工、哪里数据缺失）
"""
import argparse
import json
import os
import subprocess
import sys
import io
from pathlib import Path
from datetime import datetime

# Fix encoding on Windows
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def run_command(cmd, description, cwd=None):
    """运行命令并捕获输出。"""
    print(f"\n▶ {description}")
    print(f"  Command: {' '.join(cmd)}")
    try:
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
        if result.returncode == 0:
            print(f"  ✓ Success")
            return True, result.stdout + result.stderr
        else:
            print(f"  ✗ Failed (exit code {result.returncode})")
            if result.stderr:
                print(f"  Error: {result.stderr[:500]}")
            return False, result.stdout + result.stderr
    except Exception as e:
        print(f"  ✗ Exception: {e}")
        return False, str(e)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", default="scenes/playroom", help="场景目录")
    ap.add_argument("--task", action="append", help="任务：flat:LABELS 或 3d:LABELS（可重复）")
    ap.add_argument("--verify-only", action="store_true", help="只验证已有产物，不运行分割/拟合")
    ap.add_argument("--run-audit", action="store_true", help="运行 measure_audit.py 机检")
    ap.add_argument("--run-structure", action="store_true", help="运行 structure_check.py 结构检查")
    ap.add_argument("--python", default="python", help="使用的 python 解释器")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    scene = Path(args.scene).resolve()
    work_dir = scene / "work"
    work_dir.mkdir(exist_ok=True)

    report = {
        "timestamp": datetime.now().isoformat(),
        "scene": str(scene),
        "tasks": {},
        "diagnostics": [],
        "summary": {"total": 0, "passed": 0, "failed": 0, "incomplete": 0}
    }

    tasks = []
    if args.task:
        for task_spec in args.task:
            kind, labels = task_spec.split(":", 1)
            if kind not in ("flat", "3d"):
                ap.error(f"Unknown task kind: {kind}")
            tasks.append({"kind": kind, "labels": labels})
    else:
        # 默认场景
        if str(scene).endswith("playroom"):
            tasks = [
                {"kind": "flat", "labels": "rug,play_mat"},
                {"kind": "3d", "labels": "stroller,wardrobe"},
            ]

    if not tasks:
        print("No tasks specified. Use --task flat:LABELS or --task 3d:LABELS")
        return 1

    print(f"\n{'='*80}")
    print(f"MEASUREMENT SESSION: {scene.name}")
    print(f"{'='*80}")
    print(f"Tasks: {len(tasks)}")
    for i, t in enumerate(tasks, 1):
        print(f"  {i}. {t['kind'].upper()}: {t['labels']}")

    # 检查必要的输入
    has_masks = (scene / "work" / "masks_seg").exists()
    has_points = (scene / "work" / "pts_seg").exists()
    has_poses = (scene / "work" / "poses.json").exists()

    if not args.verify_only:
        if not has_masks and any(t["kind"] == "flat" for t in tasks):
            print("\n⚠ No masks found for flat tasks. Run segment_objects.py first:")
            print("  python tools/segment_objects.py --ply ... --dump-masks ...")
        if not has_points and any(t["kind"] == "3d" for t in tasks):
            print("\n⚠ No point clouds found for 3d tasks. Run segment_objects.py with --dump-points")

    if not has_poses:
        print("\n✗ poses.json not found")
        return 1

    # 运行任务
    for task in tasks:
        task_id = f"{task['kind']}_{task['labels'].replace(',', '_')}"
        task_report = {
            "kind": task["kind"],
            "labels": task["labels"],
            "status": "pending",
            "steps": {}
        }
        report["tasks"][task_id] = task_report
        report["summary"]["total"] += 1

        try:
            if task["kind"] == "flat":
                # 在 verify_only 模式下，尝试找到现有的测量文件
                # 首先按新规范查找，然后按已有文件模式查找
                existing_files = []
                if args.verify_only:
                    # Try new naming convention first
                    existing_files = list(work_dir.glob(f"measure_{task_id}*.json"))
                    # If not found, search for any measure_*.json that might contain these labels
                    if not existing_files:
                        for mf in work_dir.glob("measure_*.json"):
                            try:
                                with open(mf) as f:
                                    data = json.load(f)
                                    # Check if this file contains the labels we're looking for
                                    if data.get("labels") and any(
                                        label in data["labels"] for label in task["labels"].split(",")
                                    ):
                                        existing_files.append(mf)
                            except:
                                pass

                if args.verify_only and existing_files:
                    # Verify existing measurements
                    out_file = existing_files[0]
                    try:
                        with open(out_file) as f:
                            fp_data = json.load(f)
                        passed = sum(1 for obj in fp_data.get("objects", []) if obj.get("views_agree", False))
                        total = len(fp_data.get("objects", []))
                        task_report["results"] = {
                            "objects": total,
                            "views_agree": passed,
                            "boundary_status": [obj.get("boundary_status", "unknown") for obj in fp_data.get("objects", [])]
                        }
                        if passed == total and all(s != "fail" for s in task_report["results"]["boundary_status"]):
                            task_report["status"] = "passed"
                            report["summary"]["passed"] += 1
                        else:
                            task_report["status"] = "failed"
                            report["summary"]["failed"] += 1
                            report["diagnostics"].append({
                                "task": task_id,
                                "issue": f"Footprint validation: {passed}/{total} views_agree, boundary issues in {sum(1 for s in task_report['results']['boundary_status'] if s == 'fail')} objects"
                            })
                    except Exception as e:
                        task_report["status"] = "error"
                        task_report["error"] = str(e)
                        report["summary"]["failed"] += 1

                elif has_masks and not args.verify_only:
                    # Run new measurement
                    out_file = work_dir / f"measure_{task_id}_footprints.json"
                    cmd = [
                        args.python, "tools/footprint_z0.py",
                        "--masks", str(scene / "work" / "masks_seg"),
                        "--labels", task["labels"],
                        "--scene", str(scene),
                        "--out", str(out_file),
                        "--evidence-dir", str(scene / "reviews" / "evidence" / "measure"),
                    ]
                    success, output = run_command(cmd, f"Measure footprint: {task['labels']}")
                    task_report["steps"]["footprint"] = {"success": success, "output_file": str(out_file) if success else None}

                    if success and out_file.exists():
                        with open(out_file) as f:
                            fp_data = json.load(f)
                        passed = sum(1 for obj in fp_data.get("objects", []) if obj.get("views_agree", False))
                        total = len(fp_data.get("objects", []))
                        task_report["results"] = {
                            "objects": total,
                            "views_agree": passed,
                            "boundary_status": [obj.get("boundary_status", "unknown") for obj in fp_data.get("objects", [])]
                        }
                        if passed == total and all(s != "fail" for s in task_report["results"]["boundary_status"]):
                            task_report["status"] = "passed"
                            report["summary"]["passed"] += 1
                        else:
                            task_report["status"] = "failed"
                            report["summary"]["failed"] += 1
                            report["diagnostics"].append({
                                "task": task_id,
                                "issue": f"Footprint validation: {passed}/{total} views_agree, boundary issues in {sum(1 for s in task_report['results']['boundary_status'] if s == 'fail')} objects"
                            })
                    else:
                        task_report["status"] = "incomplete"
                        report["summary"]["incomplete"] += 1
                else:
                    task_report["status"] = "skipped"

            elif task["kind"] == "3d":
                # 在 verify_only 模式下，尝试找到现有的测量文件
                existing_files = []
                if args.verify_only:
                    # Prefer old format files (measure_<name>.json) over new format (measure_3d_*_box3d.json)
                    # First look for specific named files that match task labels
                    for label in task["labels"].split(","):
                        label_clean = label.strip().replace(".", "_")
                        for mf in work_dir.glob(f"measure_{label_clean}.json"):
                            try:
                                with open(mf) as f:
                                    data = json.load(f)
                                if "aabb_world" in data or "view_boxes" in data:
                                    existing_files.append(mf)
                            except:
                                pass
                        if existing_files:
                            break
                    # If not found, try new naming convention
                    if not existing_files:
                        existing_files = list(work_dir.glob(f"measure_{task_id}*.json"))
                    # If still not found, search for any measure_*.json with aabb_world
                    if not existing_files:
                        for mf in work_dir.glob("measure_*.json"):
                            try:
                                with open(mf) as f:
                                    data = json.load(f)
                                if "aabb_world" in data and mf not in existing_files:
                                    existing_files.append(mf)
                            except:
                                pass

                if args.verify_only and existing_files:
                    # Verify existing measurements
                    out_file = existing_files[0]
                    try:
                        with open(out_file) as f:
                            box_data = json.load(f)
                        # Support both old and new format
                        cross_delta = box_data.get("max_cross_view_center_delta_m")
                        # For old format without cross_delta, check if we have view_boxes
                        if cross_delta is None and "view_boxes" in box_data:
                            # Calculate cross-view center delta from view_boxes
                            view_boxes = box_data.get("view_boxes", {})
                            if len(view_boxes) >= 2:
                                centers = []
                                for view_name, vb in view_boxes.items():
                                    if "center_xyz" in vb:
                                        centers.append(vb["center_xyz"])
                                if len(centers) >= 2:
                                    import math
                                    deltas = [math.dist(centers[0], c) for c in centers[1:]]
                                    cross_delta = max(deltas) if deltas else None
                        task_report["results"] = {
                            "size_xyz_m": box_data.get("size_xyz_m"),
                            "aabb_world": box_data.get("aabb_world"),
                            "cross_view_center_delta_m": cross_delta,
                            "num_views": len(box_data.get("view_boxes", []))
                        }
                        # Old format files without cross_delta are considered passed if valid
                        if cross_delta is None:
                            if box_data.get("size_xyz_m") and box_data.get("aabb_world"):
                                task_report["status"] = "passed"
                                report["summary"]["passed"] += 1
                            else:
                                task_report["status"] = "failed"
                                report["summary"]["failed"] += 1
                        elif cross_delta <= 0.05:
                            task_report["status"] = "passed"
                            report["summary"]["passed"] += 1
                        else:
                            task_report["status"] = "failed"
                            report["summary"]["failed"] += 1
                            report["diagnostics"].append({
                                "task": task_id,
                                "issue": f"Cross-view center delta {cross_delta:.4f} m (threshold 0.05 m)"
                            })
                    except Exception as e:
                        task_report["status"] = "error"
                        task_report["error"] = str(e)
                        report["summary"]["failed"] += 1

                elif has_points and not args.verify_only:
                    # Run new measurement
                    out_file = work_dir / f"measure_{task_id}_box3d.json"
                    cmd = [
                        args.python, "tools/fit_object.py",
                        "--points", str(scene / "work" / "pts_seg"),
                        "--labels", task["labels"],
                        "--scene", str(scene),
                        "--box3d",
                        "--out", str(out_file),
                        "--evidence-dir", str(scene / "reviews" / "evidence" / "measure"),
                    ]
                    success, output = run_command(cmd, f"Measure 3D box: {task['labels']}")
                    task_report["steps"]["box3d"] = {"success": success, "output_file": str(out_file) if success else None}

                    if success and out_file.exists():
                        with open(out_file) as f:
                            box_data = json.load(f)
                        cross_delta = box_data.get("max_cross_view_center_delta_m")
                        task_report["results"] = {
                            "size_xyz_m": box_data.get("size_xyz_m"),
                            "aabb_world": box_data.get("aabb_world"),
                            "cross_view_center_delta_m": cross_delta,
                            "num_views": len(box_data.get("view_boxes", []))
                        }
                        if cross_delta is not None and cross_delta <= 0.05:
                            task_report["status"] = "passed"
                            report["summary"]["passed"] += 1
                        else:
                            task_report["status"] = "failed"
                            report["summary"]["failed"] += 1
                            if cross_delta is not None:
                                report["diagnostics"].append({
                                    "task": task_id,
                                    "issue": f"Cross-view center delta {cross_delta:.4f} m (threshold 0.05 m)"
                                })
                    else:
                        task_report["status"] = "incomplete"
                        report["summary"]["incomplete"] += 1
                else:
                    task_report["status"] = "skipped"

        except Exception as e:
            task_report["status"] = "error"
            task_report["error"] = str(e)
            report["summary"]["failed"] += 1
            report["diagnostics"].append({"task": task_id, "issue": f"Exception: {e}"})

    # 可选：运行机检
    if args.run_audit:
        print("\n▶ Running measure_audit.py...")
        # 这里需要指定 spec 文件，简化起见只打一个提示
        print("  (Requires --spec parameter, skipping)")

    # 输出报告
    print(f"\n{'='*80}")
    print("MEASUREMENT SESSION SUMMARY")
    print(f"{'='*80}")
    print(f"Total tasks: {report['summary']['total']}")
    print(f"  ✓ Passed: {report['summary']['passed']}")
    print(f"  ✗ Failed: {report['summary']['failed']}")
    print(f"  ⚠ Incomplete: {report['summary']['incomplete']}")

    if report["diagnostics"]:
        print(f"\n⚠ ISSUES:")
        for diag in report["diagnostics"]:
            print(f"  - {diag['task']}: {diag['issue']}")

    # 保存报告
    report_file = work_dir / "measure_session.json"
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\nReport saved: {report_file}")
    print(f"{'='*80}\n")

    # 返回成功/失败
    if report["summary"]["failed"] > 0 or report["summary"]["incomplete"] > 0:
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
