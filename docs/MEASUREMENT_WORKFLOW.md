# 测量与建模改进方案（2026-12-05）

> 环境：本项目唯一解释器 `S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"`；
> 文中每个 `"$S2M310"` 都指它。禁止跨环境执行代码（AGENTS.md §3）。


## 概览

本次改进围绕**测量流程自动化和诊断**展开，目标是减少人工返工、提升数据一致性。

**新增工具：**
1. ✅ `footprint_z0.py` 增强输出（视图一致性诊断）
2. ✅ `measure_runner.py` —— 整合分割→拟合→验收的流程
3. ✅ `extract_boundary_points.py` —— 自动外边界提取
4. ✅ `measurement_spec_builder.py` —— 规格定义和任务规划

---

## 新工具详解

### 1. `measure_runner.py` —— 测量流程协调

**目的**：集中管理多个测量任务，自动跑完分割→拟合→诊断。

**工作流**：
```bash
# 定义任务：平放物体（地垫）+ 立体物体（衣柜、婴儿车）
"$S2M310" tools/measure_runner.py --scene scenes/playroom \
    --task flat:rug,mat \
    --task 3d:stroller,wardrobe \
    --run-audit \
    --verbose
```

**输出**：
- `work/measure_session.json` —— 总结报告（通过/失败/缺失产物）
- `work/measure_flat_*.json` —— 各任务的详细结果
- `reviews/evidence/measure/` —— 叠加证据图

**关键特性**：
- 自动检查上游产物（掩膜、点云）是否存在
- 记录每一步的成功/失败，给出具体诊断
- 返回非零退出码（如有失败），便于自动化脚本判断
- `--verify-only` 模式：只验证已有产物，不重新运行

**诊断输出示例**：
```json
{
  "summary": {
    "total": 3,
    "passed": 1,
    "failed": 1,
    "incomplete": 1
  },
  "diagnostics": [
    {"task": "flat_rug_mat", "issue": "Cross-view center delta 0.0847 m (threshold 0.05 m)"},
    {"task": "3d_stroller", "issue": "Skipped (no point clouds in work/pts_seg)"}
  ]
}
```

---

### 2. `extract_boundary_points.py` —— 自动外边界提取

**背景问题**：`footprint_z0.py` 的 `--boundary-points` 参数需要手工在图片里读像素，很低效且容易出错。

**解决方案**：自动从掩膜轮廓提取候选点（角、曲率变化点、极值），用户只需修正。

**用法**：
```bash
# 1. 自动提取候选点
"$S2M310" tools/extract_boundary_points.py \
    --masks scenes/playroom/work/masks_seg \
    --labels "rug,mat" \
    --out work/footprint_boundary_points.json \
    --preview-dir reviews/evidence/boundary_preview

# 2. 人工检查预览图、修改坐标（可选）
#    reviews/evidence/boundary_preview/*.jpg 中查看
#    编辑 work/footprint_boundary_points.json

# 3. 用修正后的点运行测量
"$S2M310" tools/footprint_z0.py \
    --masks scenes/playroom/work/masks_seg \
    --labels "rug,mat" \
    --boundary-points work/footprint_boundary_points.json \
    --out work/measure_mats.json \
    --evidence-dir reviews/evidence/measure
```

**输出格式**：
```json
{
  "000_rug.png": [[u1, v1], [u2, v2], [u3, v3], [u4, v4]],
  "001_mat.png": [[u1, v1], ...]
}
```

**关键改进**：
- 四个极值点（左右上下）
- 曲率变化点（掌握角的位置）
- 预览图中标注每个点，便于人工验证

---

### 3. `measurement_spec_builder.py` —— 规格定义

**背景问题**：测什么、用哪些机位、精度要求 —— 这些在开工前必须明确定义，而不是跑测量时发现。

**工作流**：
```bash
# 1. 生成默认规格模板
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom --generate-template
# → work/measurement_spec.json

# 2. 编辑规格（指定要测的物体、机位、精度阈值）
# （用文本编辑器修改 work/measurement_spec.json）

# 3. 验证规格合法性
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom \
    --spec work/measurement_spec.json --validate

# 4. 生成任务清单
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom \
    --spec work/measurement_spec.json --plan-tasks \
    --out work/measurement_plan.json
```

**规格 JSON 结构**：
```json
{
  "version": "measurement_spec/1",
  "objects": [
    {
      "id": "floor_mats",
      "names": ["floor_rug", "play_mat"],
      "category": "flat",
      "measurement_method": "footprint_z0",
      "required_cameras": ["meas_floor_wide"],
      "num_views_min": 2,
      "cross_view_center_tolerance_m": 0.05,
      "boundary_error_tolerance_m": 0.05
    },
    {
      "id": "west_wardrobe",
      "category": "3d",
      "measurement_method": "3view_landmarks",
      "required_cameras": ["meas_wardrobe_front", "meas_wardrobe_side"],
      "num_views_min": 3
    }
  ],
  "quality_gates": {
    "flat_objects": {
      "views_agree_m": 0.05,
      "boundary_status": "pass"
    }
  }
}
```

**好处**：
- 单一规格，全流程按此执行
- 易于复现（下次开工直接用此规格）
- 诊断工具可对照规格判定「有没有达标」

---

### 4. `footprint_z0.py` 增强输出

**改进内容**：
- 新增 `cross_view_deltas_m` —— 每对视图的中心差
- 新增 `boundary_checks[].distance_stats_m` —— 边界误差统计
- 新增诊断输出（命令行打印测量结论）

**新输出示例**：
```json
{
  "id": "obj0",
  "cross_view_deltas_m": [
    ["meas_floor_wide", "meas_mats", 0.0247]
  ],
  "views_agree": true,
  "boundary_checks": [
    {
      "file": "000_rug.png",
      "distance_stats_m": {
        "mean": 0.0084,
        "max": 0.0342
      },
      "within_tolerance": true
    }
  ]
}
```

**命令行诊断**：
```
📦 obj0 (meas_floor_wide, meas_mats)
   Size: 1.358 × 1.738 m (area 2.36 m²)
   Center: (-0.389, +0.524)
   Cross-view center deltas:
      ✓ meas_floor_wide ↔ meas_mats: 0.0247 m
   Boundary validation:
      ✓ meas_floor_wide: max 0.0342 m (mean 0.0084 m)
   Verdict: ✓ views_agree=true, boundary=pass
```

---

## 完整测量工作流（实操步骤）

### 阶段 0：准备规格

```bash
cd D:\Code\demoSplatToMesh

# 1. 生成规格模板
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom --generate-template

# 2. 检查并编辑 work/measurement_spec.json
#    - 确认要测的物体、机位、精度阈值
#    - 对于新物体，补充到 objects[] 数组

# 3. 验证
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom \
    --spec work/measurement_spec.json --validate

# 4. 生成任务清单
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom \
    --spec work/measurement_spec.json --plan-tasks \
    --out work/measurement_plan.json
```

### 阶段 1：分割

```bash
# 获取 s2m310 Python 路径（见 ENV_NOTES）
# 假设 conda env: s2m310 (python 3.10)

# Windows: 找到 conda 路径
where conda
# 然后激活环境
conda activate s2m310

# 分割图像 → 掩膜 + 点云
"$S2M310" tools/segment_objects.py \
    --ply scenes/playroom/data/splat.ply \
    --refs scenes/playroom/renders/ref/*.png \
    --dump-masks --dump-points \
    --out scenes/playroom/work
```

### 阶段 2：平放物体测量

```bash
# 1. 自动提取边界候选点
"$S2M310" tools/extract_boundary_points.py \
    --masks scenes/playroom/work/masks_seg \
    --labels "rug,play_mat" \
    --out work/footprint_boundary_points.json \
    --preview-dir reviews/evidence/boundary_preview

# 2. 检查预览图 (reviews/evidence/boundary_preview/*.jpg)
#    如无需修改，直接下一步；否则编辑 JSON

# 3. 运行足迹测量
"$S2M310" tools/footprint_z0.py \
    --masks scenes/playroom/work/masks_seg \
    --labels "rug,play_mat" \
    --boundary-points work/footprint_boundary_points.json \
    --scene scenes/playroom \
    --out work/measure_mats.json \
    --evidence-dir reviews/evidence/measure
```

### 阶段 3：立体物体测量

```bash
# 方案 A：用点云 + 3D 包围盒
"$S2M310" tools/fit_object.py \
    --points scenes/playroom/work/pts_seg \
    --labels "stroller" \
    --scene scenes/playroom \
    --box3d \
    --out work/measure_stroller_box3d.json \
    --evidence-dir reviews/evidence/measure

# 方案 B：用三视图对齐（更精确）
# （需人工在 3 张证据图上查看 bbox 是否贴合）
# 可用 bbox_editor.py 在 Blender 中细调
```

### 阶段 4：验收和诊断

```bash
# 单次运行总结
"$S2M310" tools/measure_runner.py --scene scenes/playroom --verify-only

# 或者运行完整测量流程
"$S2M310" tools/measure_runner.py --scene scenes/playroom \
    --task flat:rug,mat \
    --task 3d:stroller \
    --verbose

# 查看报告
cat work/measure_session.json | python -m json.tool
```

---

## 诊断和返工清单

### 常见问题 & 解决方案

| 问题 | 诊断 | 解决方案 |
|---|---|---|
| `views_agree=false` | 两视图中心差 > 5cm | 重新检查掩膜分割或边界点；可能是某视图分割漏掉了部分 |
| `boundary_status=fail` | 外边界点投影误差 > 5cm | 编辑 `footprint_boundary_points.json`，调整该视图的候选点 |
| 无掩膜/点云 | `segments: []` | 运行 `segment_objects.py`；检查标签是否拼写错误 |
| 点云稀疏 | `points_used < 100` | 该物体在该视图可能被遮挡；换视角或用 `--zmax` 手工裁剪 |
| 中心漂移 | `cross_view_center_delta_m` 长期偏大 | 可能是相机位姿有问题；检查 `poses.json` |

### 返工流程

```bash
# 1. 查看最新的测量结果
cat work/measure_mats.json | python -m json.tool | head -100

# 2. 定位失败的物体
#    例如 "obj0" 的 views_agree=false

# 3. 检查证据图
#    reviews/evidence/measure/rug-mat_meas_mats.jpg
#    （看掩膜轮廓和拟合框是否对齐）

# 4. 编辑边界点
#    work/footprint_boundary_points.json
#    移动对应文件的点坐标

# 5. 重新运行
"$S2M310" tools/footprint_z0.py ...  # 同上

# 6. 迭代到 views_agree=true
```

---

## 与现有工具的集成

| 现有工具 | 整合位置 | 备注 |
|---|---|---|
| `segment_objects.py` | 阶段 1 | 输出 `masks_seg/` + `pts_seg/` |
| `footprint_z0.py` | 阶段 2 | 增强诊断输出 |
| `fit_object.py` | 阶段 3 | 现有功能不变 |
| `measure_audit.py` | 阶段 4（可选） | 投影落边检查；需 `--spec` |
| `structure_check.py` | 阶段 4（可选） | 渲出剪影对比参考边 |
| `bbox_editor.py` | 交互调整 | Blender 中微调 bbox |

---

## 配置文件清单

### 输入（需要提前准备）

| 文件 | 源头 | 用途 |
|---|---|---|
| `scenes/<scene>/work/poses.json` | 阶段-1（已有） | 相机参数（内参+外参） |
| `scenes/<scene>/work/measurement_spec.json` | 本工具生成 | 测量规格 |
| `scenes/<scene>/data/splat.ply` | 外部（训练输出） | 3DGS 模型 |
| `scenes/<scene>/renders/ref/*.png` | 参考渲染 | 要比对的参考图 |

### 中间产物（自动生成）

| 文件 | 生成工具 | 用途 |
|---|---|---|
| `work/masks_seg/index.json` + `*.png` | `segment_objects.py` | 分割掩膜 |
| `work/pts_seg/index.json` + `*.npy` | `segment_objects.py` | 分割点云 |
| `work/footprint_boundary_points.json` | `extract_boundary_points.py` | 边界点候选（人工修改） |
| `work/measure_*.json` | `footprint_z0.py` / `fit_object.py` | 测量结果 |
| `work/measure_session.json` | `measure_runner.py` | 整体诊断报告 |

### 证据文件（质量管理）

| 目录 | 内容 | 保留方式 |
|---|---|---|
| `reviews/evidence/measure/` | 测量叠加图（掩膜+拟合框） | 入库 |
| `reviews/evidence/boundary_preview/` | 外边界点预览 | 入库 |
| `reviews/evidence/blockout/` | 结构检查证据（模型剪影 vs 参考边） | 入库 |

---

## Git 提交规范

```bash
# 测量规格定义
git add work/measurement_spec.json
git commit -m "feat(measurement): define spec for playroom objects"

# 边界点标注
git add work/footprint_boundary_points.json
git commit -m "fix(measurement): tune boundary points for mats and rugs"

# 测量产物
git add work/measure_*.json reviews/evidence/measure/*.jpg
git commit -m "feat(measure): complete footprint and bbox measurements"

# 诊断报告
git add work/measure_session.json
git commit -m "docs(measurement): diagnostic report and pass/fail summary"
```

---

## 下一步：自动化与 Codex 集成

这套工具为 codex MCP 代理提供了**可验证的测量产物**，从而能做到：

1. **自主收敛**：codex 看到 `views_agree=false`，自动调整 bbox，重新渲出，循环验证
2. **可审计**：每次修改都留下证据图 + 诊断数据
3. **并行化**：多个物体的测量任务可并行派发给 codex

建议后续：
- [ ] `measure_runner.py` 加 `--codex-tasks` 模式，自动生成派发给 codex 的任务包
- [ ] `measure_audit.py` 和 `structure_check.py` 集成到 runner 的诊断链路
- [ ] 定期回顾指标趋势（`work/metrics.jsonl` 完整化）

---

## 参考

- 测量规程细节：`docs/AGENTS.md` §9–9.9
- 工具使用：各工具的 `--help` 或 docstring
- 阶段规格：`docs/PLAN.md` §2–3
- 已确定决策：`docs/HANDOFF.md` §3
