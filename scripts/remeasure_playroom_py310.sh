#!/bin/bash
# ⚠ 已废弃（2026-12-06）：本项目单环境策略，只允许 conda s2m310 执行代码。
# 本脚本用的 conda py310（torch 2.4.1+cu124）在 RTX 5060（sm_120）上跑不了 CUDA 内核。
# 替代：scripts/remeasure_playroom_s2m310.sh
echo "错误：本项目禁止使用 conda py310（cu124 无 sm_120 内核）。" >&2
echo "请改用：bash scripts/remeasure_playroom_s2m310.sh" >&2
exit 1

# 使用 py310 环境（CUDA + gsplat）完成 playroom 完整重测
# 方案 A: 生成深度图 → 分割 → 测量 → 诊断

set -e

PY310_PYTHON="/c/Users/zxq/miniconda3/envs/py310/python.exe"
SCENE="scenes/playroom"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo "================================================================================"
echo "playroom 完整重测 - 使用 py310 环境 (CUDA)"
echo "================================================================================"
echo "开始时间: $(date)"
echo ""

# 验证环境
echo "验证 py310 环境..."
"$PY310_PYTHON" -c "import torch, gsplat; print('torch:', torch.__version__, '| CUDA:', torch.cuda.is_available(), '| gsplat:', gsplat.__version__)"
echo ""

# 备份旧数据
BACKUP_DIR="$SCENE/work/backup_$TIMESTAMP"
mkdir -p "$BACKUP_DIR"
cp "$SCENE/work/measure"*.json "$BACKUP_DIR/" 2>/dev/null && echo "✓ 旧测量已备份到: $BACKUP_DIR" || true
echo ""

# ============================================================================
# Step 1: 生成深度图
# ============================================================================

echo "================================================================================"
echo "Step 1: 生成深度图 (splat_render_gpu.py)"
echo "================================================================================"
echo ""

mkdir -p "$SCENE/work/depth_renders"

"$PY310_PYTHON" tools/splat_render_gpu.py \
    --ply "$SCENE/data/splat.ply" \
    --cameras "$SCENE/work/poses.json" \
    --out-dir "$SCENE/work/depth_renders" \
    --depth

if [ $? -eq 0 ]; then
    DEPTH_COUNT=$(ls "$SCENE/work/depth_renders/"*_depth.npy 2>/dev/null | wc -l)
    echo ""
    echo "✅ Step 1 完成: 生成了 $DEPTH_COUNT 个深度图"
else
    echo ""
    echo "❌ Step 1 失败: 深度图生成失败"
    exit 1
fi

echo ""

# ============================================================================
# Step 2: 分割
# ============================================================================

echo "================================================================================"
echo "Step 2: 分割 (segment_objects.py)"
echo "================================================================================"
echo ""

# 注意: segment_objects.py 需要 ultralytics，可能需要先安装
"$PY310_PYTHON" -c "import ultralytics" 2>/dev/null || {
    echo "安装 ultralytics..."
    "$PY310_PYTHON" -m pip install ultralytics scipy
}

"$PY310_PYTHON" tools/segment_objects.py \
    --poses "$SCENE/work/poses.json" \
    --renders-dir "$SCENE/work/depth_renders" \
    --depth-dir "$SCENE/work/depth_renders" \
    --scene "$SCENE" \
    --out "$SCENE/work" \
    --dump-masks "$SCENE/work/masks_seg" \
    --dump-points "$SCENE/work/pts_seg"

if [ $? -eq 0 ]; then
    MASK_COUNT=$(ls "$SCENE/work/masks_seg/"*.png 2>/dev/null | wc -l)
    PTS_COUNT=$(ls "$SCENE/work/pts_seg/"*.npy 2>/dev/null | wc -l)
    echo ""
    echo "✅ Step 2 完成: 掩膜 $MASK_COUNT 个, 点云 $PTS_COUNT 个"
else
    echo ""
    echo "❌ Step 2 失败: 分割失败"
    exit 1
fi

echo ""

# ============================================================================
# Step 3: 自动提取边界点
# ============================================================================

echo "================================================================================"
echo "Step 3: 自动提取边界点 (extract_boundary_points.py)"
echo "================================================================================"
echo ""

"$PY310_PYTHON" tools/extract_boundary_points.py \
    --masks "$SCENE/work/masks_seg" \
    --labels "rug,play_mat" \
    --out "$SCENE/work/footprint_boundary_points_new.json" \
    --preview-dir "$SCENE/reviews/evidence/boundary_preview" \
    --num-points 6

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ Step 3 完成: 边界点已提取"
    echo "   预览图: $SCENE/reviews/evidence/boundary_preview/"
else
    echo ""
    echo "⚠ Step 3 失败: 使用默认边界点"
fi

echo ""

# ============================================================================
# Step 4: 平放物体测量
# ============================================================================

echo "================================================================================"
echo "Step 4: 平放物体测量 (footprint_z0.py)"
echo "================================================================================"
echo ""

BOUNDARY_ARG=""
if [ -f "$SCENE/work/footprint_boundary_points_new.json" ]; then
    BOUNDARY_ARG="--boundary-points $SCENE/work/footprint_boundary_points_new.json"
fi

"$PY310_PYTHON" tools/footprint_z0.py \
    --masks "$SCENE/work/masks_seg" \
    --labels "rug,play_mat" \
    $BOUNDARY_ARG \
    --scene "$SCENE" \
    --out "$SCENE/work/measure_mats_new.json" \
    --evidence-dir "$SCENE/reviews/evidence/measure_new"

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ Step 4 完成: 平放物体测量完成"
else
    echo ""
    echo "❌ Step 4 失败: 平放物体测量失败"
fi

echo ""

# ============================================================================
# Step 5: 立体物体测量
# ============================================================================

echo "================================================================================"
echo "Step 5: 立体物体测量 (fit_object.py)"
echo "================================================================================"
echo ""

echo "测量 stroller..."
"$PY310_PYTHON" tools/fit_object.py \
    --points "$SCENE/work/pts_seg" \
    --labels "stroller" \
    --scene "$SCENE" \
    --box3d \
    --out "$SCENE/work/measure_stroller_new.json" \
    --evidence-dir "$SCENE/reviews/evidence/measure_new" || echo "⚠ stroller 测量失败"

echo ""

echo "测量 wardrobe..."
"$PY310_PYTHON" tools/fit_object.py \
    --points "$SCENE/work/pts_seg" \
    --labels "wardrobe" \
    --scene "$SCENE" \
    --box3d \
    --out "$SCENE/work/measure_wardrobe_new.json" \
    --evidence-dir "$SCENE/reviews/evidence/measure_new" || echo "⚠ wardrobe 测量失败"

echo ""
echo "✅ Step 5 完成"
echo ""

# ============================================================================
# Step 6: 诊断
# ============================================================================

echo "================================================================================"
echo "Step 6: 诊断新测量 (measure_runner.py)"
echo "================================================================================"
echo ""

"$PY310_PYTHON" tools/measure_runner.py \
    --scene "$SCENE" \
    --verify-only

echo ""

# ============================================================================
# Step 7: 对比报告
# ============================================================================

echo "================================================================================"
echo "Step 7: 新旧测量对比"
echo "================================================================================"
echo ""

"$PY310_PYTHON" << 'PYTHON'
import json
from pathlib import Path

scene = Path("scenes/playroom/work")

try:
    if (scene / "measure_mats.json").exists() and (scene / "measure_mats_new.json").exists():
        old_mats = json.load(open(scene / "measure_mats.json", encoding='utf-8'))
        new_mats = json.load(open(scene / "measure_mats_new.json", encoding='utf-8'))

        print("地垫测量对比:")
        print("-" * 80)

        for i, (old_obj, new_obj) in enumerate(zip(
            old_mats.get("objects", []),
            new_mats.get("objects", [])
        )):
            print(f"\n物体 {i+1}:")
            print(f"  旧尺寸: {old_obj.get('size_m')} m")
            print(f"  新尺寸: {new_obj.get('size_m')} m")

            old_center = old_obj.get('center_xy', [0, 0])
            new_center = new_obj.get('center_xy', [0, 0])
            delta = [(new_center[0] - old_center[0]) * 100,
                     (new_center[1] - old_center[1]) * 100]
            print(f"  中心位移: [{delta[0]:.1f}, {delta[1]:.1f}] cm")

            print(f"  旧 views_agree: {old_obj.get('views_agree')}")
            print(f"  新 views_agree: {new_obj.get('views_agree')}")

            if 'cross_view_deltas_m' in new_obj and new_obj['cross_view_deltas_m']:
                print(f"  新诊断字段:")
                for v1, v2, d in new_obj['cross_view_deltas_m']:
                    print(f"    {v1} <-> {v2}: {d:.4f} m = {d*100:.1f} cm")

            # 判断是否需要更新
            if abs(delta[0]) > 5 or abs(delta[1]) > 5:
                print(f"  ⚠ 建议更新 parts/floor.py")
            else:
                print(f"  ✅ 无需更新")
    else:
        print("跳过对比（缺少文件）")

except Exception as e:
    print(f"对比失败: {e}")

PYTHON

echo ""
echo "================================================================================"
echo "完成"
echo "================================================================================"
echo "结束时间: $(date)"
echo ""
echo "查看结果:"
echo "  诊断报告: $SCENE/work/measure_session.json"
echo "  证据图: $SCENE/reviews/evidence/measure_new/"
echo "  旧数据备份: $BACKUP_DIR/"
echo ""
echo "下一步: 参考 REMEASURE_PLAYROOM_GUIDE.md 的 Phase 2 更新模型"
echo ""
