#!/bin/bash
# playroom 重新测量和建模 - 完整流程脚本
# 使用方法（本项目单环境策略：只用 conda s2m310，不要先 conda activate 别的环境）:
#   bash scripts/remeasure_playroom.sh

set -e  # 遇到错误立即退出

# 项目唯一解释器（AGENTS.md §3）；本机路径，换机只改这一行
S2M310_PYTHON="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"
[ -x "$S2M310_PYTHON" ] || {
    echo "❌ 未找到项目解释器: $S2M310_PYTHON（见 AGENTS.md §3）" >&2
    exit 3
}
"$S2M310_PYTHON" tools/bootstrap_env.py --require >/dev/null || {
    echo "❌ 项目环境不满足要求，先跑: \"$S2M310_PYTHON\" tools/bootstrap_env.py --check-only" >&2
    exit 3
}

SCENE="scenes/playroom"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo "================================================================================"
echo "playroom 重新测量和建模 - 完整流程"
echo "================================================================================"
echo "时间: $TIMESTAMP"
echo ""

# ============================================================================
# 阶段 1: 重新测量
# ============================================================================

echo "阶段 1: 重新测量"
echo "================================================================================"

# Step 1.1: 生成分割数据
echo ""
echo "Step 1.1: 生成分割数据..."
echo "命令: segment_objects.py --dump-masks --dump-points"
echo ""

"$S2M310_PYTHON" tools/segment_objects.py \
    --ply $SCENE/data/splat.ply \
    --refs $SCENE/renders/ref/*.png \
    --dump-masks --dump-points \
    --out $SCENE/work

if [ $? -eq 0 ]; then
    echo "✅ 分割完成"

    # 统计结果
    MASK_COUNT=$(ls $SCENE/work/masks_seg/*.png 2>/dev/null | wc -l)
    PTS_COUNT=$(ls $SCENE/work/pts_seg/*.npy 2>/dev/null | wc -l)
    echo "   掩膜: $MASK_COUNT 个"
    echo "   点云: $PTS_COUNT 个"
else
    echo "❌ 分割失败"
    exit 1
fi

# Step 1.2: 自动提取边界点
echo ""
echo "Step 1.2: 自动提取边界点..."
echo "命令: extract_boundary_points.py"
echo ""

"$S2M310_PYTHON" tools/extract_boundary_points.py \
    --masks $SCENE/work/masks_seg \
    --labels "rug,play_mat" \
    --out $SCENE/work/footprint_boundary_points_new.json \
    --preview-dir $SCENE/reviews/evidence/boundary_preview

if [ $? -eq 0 ]; then
    echo "✅ 边界点提取完成"
    echo "   预览图: $SCENE/reviews/evidence/boundary_preview/"
    echo "   边界点: $SCENE/work/footprint_boundary_points_new.json"
else
    echo "❌ 边界点提取失败"
    exit 1
fi

# Step 1.3: 平放物体测量
echo ""
echo "Step 1.3: 平放物体测量..."
echo "命令: footprint_z0.py"
echo ""

"$S2M310_PYTHON" tools/footprint_z0.py \
    --masks $SCENE/work/masks_seg \
    --labels "rug,play_mat" \
    --boundary-points $SCENE/work/footprint_boundary_points_new.json \
    --scene $SCENE \
    --out $SCENE/work/measure_mats_new.json \
    --evidence-dir $SCENE/reviews/evidence/measure_new

if [ $? -eq 0 ]; then
    echo "✅ 平放物体测量完成"
    echo "   测量结果: $SCENE/work/measure_mats_new.json"
else
    echo "❌ 平放物体测量失败"
    exit 1
fi

# Step 1.4: 立体物体测量
echo ""
echo "Step 1.4: 立体物体测量..."
echo "命令: fit_object.py --box3d"
echo ""

# 婴儿车
"$S2M310_PYTHON" tools/fit_object.py \
    --points $SCENE/work/pts_seg \
    --labels "stroller" \
    --scene $SCENE \
    --box3d \
    --out $SCENE/work/measure_stroller_new.json \
    --evidence-dir $SCENE/reviews/evidence/measure_new

if [ $? -eq 0 ]; then
    echo "✅ 婴儿车测量完成"
else
    echo "⚠️ 婴儿车测量失败（继续）"
fi

# 衣柜
"$S2M310_PYTHON" tools/fit_object.py \
    --points $SCENE/work/pts_seg \
    --labels "wardrobe" \
    --scene $SCENE \
    --box3d \
    --out $SCENE/work/measure_wardrobe_new.json \
    --evidence-dir $SCENE/reviews/evidence/measure_new

if [ $? -eq 0 ]; then
    echo "✅ 衣柜测量完成"
else
    echo "⚠️ 衣柜测量失败（继续）"
fi

# Step 1.5: 诊断新测量
echo ""
echo "Step 1.5: 诊断新测量..."
echo "命令: measure_runner.py --verify-only"
echo ""

"$S2M310_PYTHON" tools/measure_runner.py \
    --scene $SCENE \
    --verify-only

echo ""
echo "✅ 阶段 1 完成: 重新测量"
echo ""

# ============================================================================
# 阶段 2: 根据新测量调整模型
# ============================================================================

echo "阶段 2: 根据新测量调整模型并重新装配"
echo "================================================================================"
echo ""
echo "⚠️ 注意: 阶段 2 需要人工检查测量结果并决定如何调整 parts/*.py"
echo ""
echo "建议步骤:"
echo "1. 查看新的测量结果:"
echo "   - cat $SCENE/work/measure_mats_new.json"
echo "   - cat $SCENE/work/measure_stroller_new.json"
echo "   - cat $SCENE/work/measure_wardrobe_new.json"
echo ""
echo "2. 查看诊断报告:"
echo "   - cat $SCENE/work/measure_session.json | python -m json.tool"
echo ""
echo "3. 查看证据图:"
echo "   - $SCENE/reviews/evidence/measure_new/"
echo ""
echo "4. 对比新旧测量差异:"
echo "   - 旧: $SCENE/work/backup_$TIMESTAMP/"
echo "   - 新: $SCENE/work/measure_*_new.json"
echo ""
echo "5. 根据差异更新 parts/*.py 中的参数"
echo ""
echo "6. 重新装配:"
echo "   python tools/assemble_scene.py --scene $SCENE"
echo ""
echo "7. 验证闸门:"
echo "   python tools/gate_check.py --scene $SCENE"
echo ""

echo "================================================================================"
echo "脚本执行完毕"
echo "================================================================================"
