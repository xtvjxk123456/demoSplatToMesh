#!/bin/bash
# Phase 1 后续步骤 - 自动化脚本
# 在分割完成后自动执行

set -e

S2M310_PYTHON="/c/Users/zxq/miniconda3/envs/s2m310/python.exe"
SCENE="scenes/playroom"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo "================================================================================"
echo "Phase 1 Steps 1.2-1.5: 测量和诊断"
echo "================================================================================"
echo "开始时间: $(date)"
echo ""

# ============================================================================
# Step 1.2: 自动提取边界点
# ============================================================================

echo "Step 1.2: 自动提取边界点"
echo "--------------------------------------------------------------------------------"

"$S2M310_PYTHON" tools/extract_boundary_points.py \
    --masks "$SCENE/work/masks_seg" \
    --labels "rug,play_mat" \
    --out "$SCENE/work/footprint_boundary_points_new.json" \
    --preview-dir "$SCENE/reviews/evidence/boundary_preview" \
    --num-points 6

if [ $? -eq 0 ]; then
    echo "✅ 边界点提取完成"
    echo "   输出: $SCENE/work/footprint_boundary_points_new.json"
    echo "   预览: $SCENE/reviews/evidence/boundary_preview/"
else
    echo "❌ 边界点提取失败"
    exit 1
fi

echo ""

# ============================================================================
# Step 1.3: 平放物体测量
# ============================================================================

echo "Step 1.3: 平放物体测量 (footprint_z0.py)"
echo "--------------------------------------------------------------------------------"

"$S2M310_PYTHON" tools/footprint_z0.py \
    --masks "$SCENE/work/masks_seg" \
    --labels "rug,play_mat" \
    --boundary-points "$SCENE/work/footprint_boundary_points_new.json" \
    --scene "$SCENE" \
    --out "$SCENE/work/measure_mats_new.json" \
    --evidence-dir "$SCENE/reviews/evidence/measure_new"

if [ $? -eq 0 ]; then
    echo "✅ 平放物体测量完成"
    echo "   输出: $SCENE/work/measure_mats_new.json"

    # 显示关键信息
    echo ""
    echo "测量结果预览:"
    "$S2M310_PYTHON" -c "
import json
with open('$SCENE/work/measure_mats_new.json', encoding='utf-8') as f:
    data = json.load(f)
    for obj in data.get('objects', []):
        print(f\"  - {obj['id']}: size={obj['size_m']}, views_agree={obj['views_agree']}\")
" 2>/dev/null || echo "   (无法解析 JSON)"
else
    echo "❌ 平放物体测量失败"
    exit 1
fi

echo ""

# ============================================================================
# Step 1.4: 立体物体测量
# ============================================================================

echo "Step 1.4: 立体物体测量 (fit_object.py)"
echo "--------------------------------------------------------------------------------"

# 婴儿车
echo "测量 stroller..."
"$S2M310_PYTHON" tools/fit_object.py \
    --points "$SCENE/work/pts_seg" \
    --labels "stroller" \
    --scene "$SCENE" \
    --box3d \
    --out "$SCENE/work/measure_stroller_new.json" \
    --evidence-dir "$SCENE/reviews/evidence/measure_new"

if [ $? -eq 0 ]; then
    echo "✅ stroller 测量完成"
else
    echo "⚠️ stroller 测量失败（继续）"
fi

echo ""

# 衣柜
echo "测量 wardrobe..."
"$S2M310_PYTHON" tools/fit_object.py \
    --points "$SCENE/work/pts_seg" \
    --labels "wardrobe" \
    --scene "$SCENE" \
    --box3d \
    --out "$SCENE/work/measure_wardrobe_new.json" \
    --evidence-dir "$SCENE/reviews/evidence/measure_new"

if [ $? -eq 0 ]; then
    echo "✅ wardrobe 测量完成"
else
    echo "⚠️ wardrobe 测量失败（继续）"
fi

echo ""

# ============================================================================
# Step 1.5: 诊断新测量
# ============================================================================

echo "Step 1.5: 诊断新测量 (measure_runner.py)"
echo "--------------------------------------------------------------------------------"

"$S2M310_PYTHON" tools/measure_runner.py \
    --scene "$SCENE" \
    --verify-only

echo ""
echo "✅ Phase 1 完成"
echo ""
echo "结束时间: $(date)"
echo ""

# ============================================================================
# 生成对比报告
# ============================================================================

echo "================================================================================"
echo "生成新旧测量对比报告"
echo "================================================================================"

"$S2M310_PYTHON" << 'PYTHON'
import json
from pathlib import Path
import sys

scene = Path("scenes/playroom/work")

print("\n对比报告")
print("=" * 80)

# 地垫
try:
    old_mats = json.load(open(scene / "measure_mats.json", encoding='utf-8'))
    new_mats = json.load(open(scene / "measure_mats_new.json", encoding='utf-8'))

    print("\n地垫 (rug + play_mat):")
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
                print(f"    {v1} ↔ {v2}: {d:.4f} m = {d*100:.1f} cm")

        # 判断是否需要更新
        if abs(delta[0]) > 5 or abs(delta[1]) > 5:
            print(f"  ⚠️ 中心位移 > 5cm，建议更新 parts/floor.py")
        else:
            print(f"  ✅ 中心位移 < 5cm，无需更新")

except Exception as e:
    print(f"\n地垫对比失败: {e}")

print("\n" + "=" * 80)
print("\n下一步建议:")
print("1. 查看证据图: scenes/playroom/reviews/evidence/measure_new/")
print("2. 查看诊断报告: scenes/playroom/work/measure_session.json")
print("3. 如需更新模型，参考 REMEASURE_PLAYROOM_GUIDE.md 的 Phase 2")
print("")

PYTHON

echo "================================================================================"
echo "Phase 1 完成，准备进入 Phase 2"
echo "================================================================================"
