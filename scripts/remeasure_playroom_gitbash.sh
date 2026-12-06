#!/bin/bash
# playroom 重测自动化脚本 (Git Bash 版本)
# 处理深度图缺失的情况

set -e

echo "================================================================================"
echo "playroom 重测准备检查"
echo "================================================================================"
echo ""

# 检查是否在项目根目录
if [ ! -f "scenes/playroom/scene_config.json" ]; then
    echo "❌ 请在项目根目录运行此脚本"
    exit 1
fi

# 配置
S2M310_PYTHON="/c/Users/zxq/miniconda3/envs/s2m310/python.exe"
SCENE="scenes/playroom"

# 检查 s2m310 Python
if [ ! -f "$S2M310_PYTHON" ]; then
    echo "❌ 未找到 s2m310 Python: $S2M310_PYTHON"
    echo "请修改脚本中的 S2M310_PYTHON 变量"
    exit 1
fi

echo "✓ s2m310 Python: $S2M310_PYTHON"

# 检查依赖
echo ""
echo "检查 Python 依赖..."
"$S2M310_PYTHON" -c "import scipy; import ultralytics; print('✓ 依赖已安装')" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "❌ 缺少依赖，正在安装..."
    "$S2M310_PYTHON" -m pip install scipy ultralytics
fi

echo ""
echo "检查深度图..."
if [ ! -d "$SCENE/work/depth" ] && [ ! -d "$SCENE/work/analyzer_output" ]; then
    echo "⚠️  警告: 未找到深度图"
    echo ""
    echo "segment_objects.py 需要深度图才能工作。"
    echo ""
    echo "选项 1: 使用 splat_analyzer 生成深度图"
    echo "  splat_analyzer 路径: _______________"
    echo ""
    echo "选项 2: 跳过分割，使用现有测量数据"
    echo "  当前有: measure_mats.json, measure_stroller.json, measure_wardrobe.json"
    echo ""
    echo "选项 3: 手工创建掩膜（适合少量物体）"
    echo ""
    read -p "请选择 [1/2/3]: " choice

    case $choice in
        1)
            echo ""
            read -p "请输入 splat_analyzer 路径: " ANALYZER_PATH
            if [ ! -d "$ANALYZER_PATH" ]; then
                echo "❌ 路径不存在"
                exit 1
            fi

            echo ""
            echo "使用 splat_analyzer 输出..."
            ANALYZER_ARG="--analyzer $ANALYZER_PATH"
            DEPTH_OK=true
            ;;
        2)
            echo ""
            echo "跳过分割，直接使用现有测量进行诊断..."
            SKIP_SEGMENT=true
            ;;
        3)
            echo ""
            echo "请手工创建掩膜文件到: $SCENE/work/masks_seg/"
            echo "文件格式: <idx>_<label>.png"
            echo "然后重新运行此脚本"
            exit 0
            ;;
        *)
            echo "❌ 无效选择"
            exit 1
            ;;
    esac
else
    echo "✓ 找到深度图数据"
    DEPTH_OK=true
fi

echo ""
echo "================================================================================"
echo "开始执行"
echo "================================================================================"
echo ""

# 备份旧数据
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="$SCENE/work/backup_$TIMESTAMP"

if [ -f "$SCENE/work/measure_mats.json" ]; then
    echo "备份旧测量数据..."
    mkdir -p "$BACKUP_DIR"
    cp "$SCENE/work/measure"*.json "$BACKUP_DIR/" 2>/dev/null || true
    echo "✓ 备份到: $BACKUP_DIR"
    echo ""
fi

# ============================================================================
# Phase 1: 重新测量
# ============================================================================

if [ "$SKIP_SEGMENT" != "true" ]; then
    echo "================================================================================"
    echo "Phase 1 Step 1: 分割"
    echo "================================================================================"
    echo ""

    if [ -n "$ANALYZER_ARG" ]; then
        # 使用 analyzer 输出
        "$S2M310_PYTHON" tools/segment_objects.py \
            $ANALYZER_ARG \
            --scene "$SCENE" \
            --out "$SCENE/work" \
            --dump-masks "$SCENE/work/masks_seg" \
            --dump-points "$SCENE/work/pts_seg"
    else
        # 使用 poses + renders（如果有深度图）
        "$S2M310_PYTHON" tools/segment_objects.py \
            --poses "$SCENE/work/poses.json" \
            --renders-dir "$SCENE/renders/ref" \
            --depth-dir "$SCENE/work/depth" \
            --scene "$SCENE" \
            --out "$SCENE/work" \
            --dump-masks "$SCENE/work/masks_seg" \
            --dump-points "$SCENE/work/pts_seg"
    fi

    if [ $? -eq 0 ]; then
        echo ""
        echo "✅ 分割完成"
        MASK_COUNT=$(ls "$SCENE/work/masks_seg/"*.png 2>/dev/null | wc -l)
        PTS_COUNT=$(ls "$SCENE/work/pts_seg/"*.npy 2>/dev/null | wc -l)
        echo "   掩膜: $MASK_COUNT 个"
        echo "   点云: $PTS_COUNT 个"
    else
        echo ""
        echo "❌ 分割失败"
        exit 1
    fi

    echo ""

    # ============================================================================
    # Step 1.2: 自动提取边界点
    # ============================================================================

    echo "================================================================================"
    echo "Phase 1 Step 2: 自动提取边界点"
    echo "================================================================================"
    echo ""

    "$S2M310_PYTHON" tools/extract_boundary_points.py \
        --masks "$SCENE/work/masks_seg" \
        --labels "rug,play_mat" \
        --out "$SCENE/work/footprint_boundary_points_new.json" \
        --preview-dir "$SCENE/reviews/evidence/boundary_preview" \
        --num-points 6

    if [ $? -eq 0 ]; then
        echo ""
        echo "✅ 边界点提取完成"
        echo "   输出: footprint_boundary_points_new.json"
        echo "   预览: reviews/evidence/boundary_preview/"
    else
        echo ""
        echo "⚠️  边界点提取失败，使用默认边界点"
    fi

    echo ""

    # ============================================================================
    # Step 1.3: 平放物体测量
    # ============================================================================

    echo "================================================================================"
    echo "Phase 1 Step 3: 平放物体测量"
    echo "================================================================================"
    echo ""

    BOUNDARY_ARG=""
    if [ -f "$SCENE/work/footprint_boundary_points_new.json" ]; then
        BOUNDARY_ARG="--boundary-points $SCENE/work/footprint_boundary_points_new.json"
    fi

    "$S2M310_PYTHON" tools/footprint_z0.py \
        --masks "$SCENE/work/masks_seg" \
        --labels "rug,play_mat" \
        $BOUNDARY_ARG \
        --scene "$SCENE" \
        --out "$SCENE/work/measure_mats_new.json" \
        --evidence-dir "$SCENE/reviews/evidence/measure_new"

    if [ $? -eq 0 ]; then
        echo ""
        echo "✅ 平放物体测量完成"
        echo "   输出: measure_mats_new.json"
    else
        echo ""
        echo "❌ 平放物体测量失败"
    fi

    echo ""

    # ============================================================================
    # Step 1.4: 立体物体测量
    # ============================================================================

    echo "================================================================================"
    echo "Phase 1 Step 4: 立体物体测量"
    echo "================================================================================"
    echo ""

    echo "测量 stroller..."
    "$S2M310_PYTHON" tools/fit_object.py \
        --points "$SCENE/work/pts_seg" \
        --labels "stroller" \
        --scene "$SCENE" \
        --box3d \
        --out "$SCENE/work/measure_stroller_new.json" \
        --evidence-dir "$SCENE/reviews/evidence/measure_new" || echo "⚠️  stroller 测量失败"

    echo ""

    echo "测量 wardrobe..."
    "$S2M310_PYTHON" tools/fit_object.py \
        --points "$SCENE/work/pts_seg" \
        --labels "wardrobe" \
        --scene "$SCENE" \
        --box3d \
        --out "$SCENE/work/measure_wardrobe_new.json" \
        --evidence-dir "$SCENE/reviews/evidence/measure_new" || echo "⚠️  wardrobe 测量失败"

    echo ""
fi

# ============================================================================
# Step 1.5: 诊断
# ============================================================================

echo "================================================================================"
echo "Phase 1 Step 5: 诊断新测量"
echo "================================================================================"
echo ""

"$S2M310_PYTHON" tools/measure_runner.py \
    --scene "$SCENE" \
    --verify-only

echo ""
echo "✅ Phase 1 完成"
echo ""

# ============================================================================
# 对比报告
# ============================================================================

echo "================================================================================"
echo "新旧测量对比"
echo "================================================================================"
echo ""

"$S2M310_PYTHON" << 'PYTHON'
import json
from pathlib import Path
import sys

scene = Path("scenes/playroom/work")

try:
    # 地垫对比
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
                    print(f"    {v1} ↔ {v2}: {d:.4f} m")

            # 判断是否需要更新
            if abs(delta[0]) > 5 or abs(delta[1]) > 5:
                print(f"  ⚠️  建议更新 parts/floor.py")
            else:
                print(f"  ✅ 无需更新")
    else:
        print("跳过对比（缺少新或旧测量文件）")

except Exception as e:
    print(f"对比失败: {e}")

print("\n" + "=" * 80)
print("\n查看详细结果:")
print(f"  - 诊断报告: {scene}/measure_session.json")
print(f"  - 证据图: {scene.parent}/reviews/evidence/measure_new/")
print(f"  - 旧数据备份: {scene}/backup_*/")
print("")

PYTHON

echo "================================================================================"
echo "Phase 1 完成"
echo "================================================================================"
echo ""
echo "下一步:"
echo "1. 查看证据图确认测量正确"
echo "2. 根据对比报告决定是否更新 parts/*.py"
echo "3. 参考 REMEASURE_PLAYROOM_GUIDE.md 的 Phase 2"
echo ""
