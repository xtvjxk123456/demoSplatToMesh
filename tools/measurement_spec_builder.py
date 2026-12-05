r"""测量规格构建器：定义和验证测量任务的参数。

用途：在开始测量前，统一定义「要测什么物体、用哪些机位、要达到什么精度」，
避免到了测量阶段才发现流程/参数不一致。

规格 JSON 包含：
  - 物体列表（带分类标记：flat/立体、是否有遮挡）
  - 每个物体的参考图机位、候选测量机位
  - 测量方法（掩膜、3D 点云、三角测量）
  - 精度阈值（视图一致性容差、边界误差）
  - 产物清单（哪些文件必须有）

用法：
    # 生成默认规格（playroom）
    python tools/measurement_spec_builder.py --scene scenes/playroom --generate-template

    # 验证规格合法性
    python tools/measurement_spec_builder.py --scene scenes/playroom \
        --spec work/measurement_spec.json --validate

    # 生成任务清单
    python tools/measurement_spec_builder.py --scene scenes/playroom \
        --spec work/measurement_spec.json --plan-tasks --out work/measurement_plan.json
"""
import argparse
import json
import os
from pathlib import Path
from typing import Dict, List, Any


TEMPLATE = {
    "version": "measurement_spec/1",
    "scene": "playroom",
    "metadata": {
        "created": "2026-12-05",
        "purpose": "Systematize measurement procedure for all objects",
        "note": "Complete this spec before running segmentation and measurement"
    },
    "reference_cameras": [
        {"id": "ref_overview_se", "purpose": "整体俯视（东南角）"},
        {"id": "ref_overview_nw", "purpose": "整体俯视（西北角）"},
        {"id": "ref_north_stairs", "purpose": "北侧楼梯细节"},
        {"id": "ref_south_shelves", "purpose": "南侧书架细节"},
        {"id": "ref_west_corner", "purpose": "西侧衣柜细节"},
        {"id": "ref_east_corner", "purpose": "东侧细节"},
        {"id": "ref_west_view", "purpose": "西侧全景"},
        {"id": "ref_south_view", "purpose": "南侧全景"}
    ],
    "measurement_cameras": [
        {"id": "meas_floor_wide", "purpose": "俯视全景（平放物体）"},
        {"id": "meas_mats", "purpose": "俯视地垫"},
        {"id": "meas_wardrobe_front", "purpose": "衣柜正面"},
        {"id": "meas_wardrobe_side", "purpose": "衣柜侧面"},
        {"id": "meas_stroller_front", "purpose": "婴儿车正面"}
    ],
    "objects": [
        {
            "id": "floor_mats",
            "names": ["floor_rug", "play_mat"],
            "category": "flat",
            "placement": "z=0 on ground",
            "measurement_method": "footprint_z0 (mask + ray-plane intersection)",
            "required_cameras": ["meas_floor_wide"],
            "optional_cameras": ["meas_mats"],
            "num_views_min": 2,
            "cross_view_center_tolerance_m": 0.05,
            "boundary_error_tolerance_m": 0.05,
            "notes": "两个独立物体，须在 2 个俯视机位分别量并对齐"
        },
        {
            "id": "west_wardrobe",
            "names": ["west.wardrobe_closed"],
            "category": "3d",
            "placement": "standing against west wall",
            "measurement_method": "3view_landmarks (front + side + overview)",
            "required_cameras": ["meas_wardrobe_front", "meas_wardrobe_side", "ref_overview_se"],
            "optional_cameras": [],
            "num_views_min": 3,
            "cross_view_center_tolerance_m": 0.05,
            "landmark_reprojection_error_px": 5.0,
            "notes": "12 条 bbox 边投影到 3 机位并视觉对齐；用 triangulate_landmarks 验收"
        },
        {
            "id": "west_stroller",
            "names": ["west.stroller"],
            "category": "3d",
            "placement": "standing in northwest corner",
            "measurement_method": "3view_landmarks + depth (if visible)",
            "required_cameras": ["ref_overview_nw", "ref_west_view", "ref_west_corner"],
            "optional_cameras": [],
            "num_views_min": 3,
            "cross_view_center_tolerance_m": 0.08,
            "notes": "复杂形状，可用点云 + 深度验证；优先用三视图对齐"
        }
    ],
    "measurement_plan": {
        "phase_1_segmentation": {
            "description": "运行 segment_objects.py 得掩膜和点云",
            "inputs": ["splat.ply", "ref 参考图"],
            "outputs": ["masks_seg/index.json + *.png", "pts_seg/index.json + *.npy"],
            "tools": ["segment_objects.py"]
        },
        "phase_2_flat_objects": {
            "description": "平放物体足迹测量（使用 footprint_z0.py）",
            "objects": ["floor_mats"],
            "steps": [
                "1. extract_boundary_points.py 自动提取候选边界点",
                "2. 人工在小图上验证/修正边界点 (footprint_boundary_points.json)",
                "3. footprint_z0.py --boundary-points 运行测量 + 视图一致性检查",
                "4. measure_audit.py 验证投影落边（可选）"
            ],
            "outputs": ["work/measure_flat_*.json", "reviews/evidence/measure/*.jpg"]
        },
        "phase_3_3d_objects": {
            "description": "立体物体测量（点云 bbox 或三视图对齐）",
            "objects": ["west_wardrobe", "west_stroller"],
            "steps": [
                "1. fit_object.py --box3d 从点云拟合，输出 3 机位叠加证据",
                "2. 人工在 3 张证据图上查看 bbox 是否贴合，修正 bbox",
                "3. bbox_editor.py 在 Blender 中细调（可选）",
                "4. 运行 structure_check.py 对比模型剪影与参考边"
            ],
            "outputs": ["work/measure_3d_*.json", "reviews/evidence/measure/*.jpg"]
        },
        "phase_4_audit": {
            "description": "整体审计",
            "steps": [
                "1. measure_audit.py 对所有测量结果做投影机检",
                "2. measure_runner.py --verify-only 生成汇总报告",
                "3. 诊断缺失产物和不一致项，按优先级返工"
            ]
        }
    },
    "quality_gates": {
        "flat_objects": {
            "views_agree_m": 0.05,
            "boundary_status": "pass",
            "edge_hit_pct": 60.0
        },
        "3d_objects": {
            "cross_view_center_m": 0.05,
            "num_views_min": 3,
            "edge_hit_pct": 55.0
        }
    }
}


def generate_template(scene_path):
    """生成默认规格。"""
    spec = TEMPLATE.copy()
    spec["scene"] = Path(scene_path).name
    return spec


def validate_spec(spec: Dict[str, Any]) -> List[str]:
    """验证规格的合法性。"""
    errors = []

    # 基础字段
    if spec.get("version") != "measurement_spec/1":
        errors.append(f"Invalid version: {spec.get('version')}")

    if "objects" not in spec:
        errors.append("Missing 'objects' field")
        return errors

    # 检查每个物体
    for obj in spec.get("objects", []):
        obj_id = obj.get("id", "?")

        if "category" not in obj:
            errors.append(f"{obj_id}: Missing 'category' (should be 'flat' or '3d')")
        elif obj["category"] not in ("flat", "3d"):
            errors.append(f"{obj_id}: Invalid category '{obj['category']}'")

        if "measurement_method" not in obj:
            errors.append(f"{obj_id}: Missing 'measurement_method'")

        if "required_cameras" not in obj or not obj["required_cameras"]:
            errors.append(f"{obj_id}: Missing 'required_cameras'")

        num_views = obj.get("num_views_min", 1)
        if num_views < 1:
            errors.append(f"{obj_id}: num_views_min should be >= 1")

        if obj["category"] == "flat" and not obj.get("measurement_method", "").startswith("footprint_z0"):
            errors.append(f"{obj_id}: flat objects should use 'footprint_z0' method (got '{obj.get('measurement_method')}')")

    return errors


def plan_tasks(spec: Dict[str, Any]) -> Dict[str, Any]:
    """根据规格生成任务清单。"""
    plan = {
        "version": "measurement_plan/1",
        "timestamp": "2026-12-05",
        "scene": spec.get("scene", "unknown"),
        "tasks": []
    }

    # 分割任务
    flat_labels = []
    point_labels = []
    for obj in spec.get("objects", []):
        names = obj.get("names", [])
        if obj["category"] == "flat":
            flat_labels.extend(names)
        else:
            point_labels.extend(names)

    if flat_labels:
        plan["tasks"].append({
            "phase": 1,
            "tool": "segment_objects.py",
            "command": f"segment_objects.py --ply splat.ply --dump-masks --labels {','.join(flat_labels)}"
        })

    if point_labels:
        plan["tasks"].append({
            "phase": 1,
            "tool": "segment_objects.py",
            "command": f"segment_objects.py --ply splat.ply --dump-points --labels {','.join(point_labels)}"
        })

    # 平放物体测量
    if flat_labels:
        plan["tasks"].append({
            "phase": 2,
            "tool": "extract_boundary_points.py",
            "command": f"extract_boundary_points.py --masks masks_seg --labels {','.join(flat_labels)} --out footprint_boundary_points.json"
        })
        plan["tasks"].append({
            "phase": 2,
            "tool": "footprint_z0.py",
            "command": f"footprint_z0.py --masks masks_seg --labels {','.join(flat_labels)} --boundary-points footprint_boundary_points.json"
        })

    # 立体物体测量
    for obj in spec.get("objects", []):
        if obj["category"] == "3d":
            names_str = ",".join(obj.get("names", []))
            plan["tasks"].append({
                "phase": 3,
                "tool": "fit_object.py",
                "object": obj["id"],
                "command": f"fit_object.py --points pts_seg --labels {names_str} --box3d --out measure_{obj['id']}.json"
            })

    # 审计
    plan["tasks"].append({
        "phase": 4,
        "tool": "measure_audit.py",
        "command": "measure_audit.py --scene scenes/playroom --spec work/measurement_spec.json (需 --spec 文件)"
    })

    return plan


def main():
    import sys
    import io
    # Fix encoding on Windows
    if sys.platform == "win32":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", default="scenes/playroom")
    ap.add_argument("--spec", default=None, help="现有规格文件（用于验证/规划）")
    ap.add_argument("--generate-template", action="store_true", help="生成默认模板")
    ap.add_argument("--validate", action="store_true", help="验证规格合法性")
    ap.add_argument("--plan-tasks", action="store_true", help="生成任务清单")
    ap.add_argument("--out", default=None, help="输出文件（plan-tasks 时用）")
    args = ap.parse_args()

    scene = Path(args.scene)

    if args.generate_template:
        spec = generate_template(scene)
        out_path = scene / "work" / "measurement_spec.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
        print(f"✓ Template generated: {out_path}")
        print(f"\n编辑此文件，然后运行：")
        print(f"  python tools/measurement_spec_builder.py --scene {scene} --validate")
        return 0

    if not args.spec:
        # 尝试找默认位置
        args.spec = scene / "work" / "measurement_spec.json"

    spec_path = Path(args.spec)
    if not spec_path.exists():
        print(f"✗ Spec file not found: {spec_path}")
        print(f"  Run with --generate-template first")
        return 1

    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)

    if args.validate:
        print(f"Validating: {spec_path}")
        errors = validate_spec(spec)
        if errors:
            print(f"\n✗ Found {len(errors)} error(s):")
            for err in errors:
                print(f"  - {err}")
            return 1
        else:
            print(f"✓ Spec is valid")
            print(f"\nObjects defined: {len(spec['objects'])}")
            for obj in spec["objects"]:
                print(f"  - {obj['id']}: {obj['category']} ({len(obj.get('names', []))} name aliases)")
            return 0

    if args.plan_tasks:
        print(f"Generating task plan from: {spec_path}")
        plan = plan_tasks(spec)
        out_path = Path(args.out or (spec_path.parent / "measurement_plan.json"))
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
        print(f"\n✓ Task plan saved: {out_path}")
        print(f"\nPhases: {len(set(t['phase'] for t in plan['tasks']))}")
        for phase in sorted(set(t["phase"] for t in plan["tasks"])):
            tasks = [t for t in plan["tasks"] if t["phase"] == phase]
            print(f"  Phase {phase}: {len(tasks)} tasks")
        return 0

    print("Use --generate-template, --validate, or --plan-tasks")
    return 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
