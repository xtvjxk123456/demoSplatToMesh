# 测量工作流速查表（Cheat Sheet）

> 环境：本项目唯一解释器 `S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"`；
> 文中每个 `"$S2M310"` 都指它。禁止跨环境执行代码（AGENTS.md §3）。


> 保存此文件到书签或桌面快捷方式，下次测量时参考。

## 一次性准备（新场景）

```bash
cd D:\Code\demoSplatToMesh

# 1. 生成规格模板
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom --generate-template

# 2. 编辑 work/measurement_spec.json（指定要测的物体、相机、精度）

# 3. 验证规格
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom --validate
```

---

## 完整测量流程（单次）

### 阶段 1：分割（产出：掩膜 + 点云）

```bash
# 激活 s2m310 环境（conda)
conda activate s2m310

# 运行分割
"$S2M310" tools/segment_objects.py \
    --ply scenes/playroom/data/splat.ply \
    --refs scenes/playroom/renders/ref/*.png \
    --dump-masks --dump-points \
    --out scenes/playroom/work
```

输出：
- `work/masks_seg/index.json` + `*.png`
- `work/pts_seg/index.json` + `*.npy`

### 阶段 2a：平放物体（足迹）

```bash
# 1. 自动提取边界候选点
"$S2M310" tools/extract_boundary_points.py \
    --masks scenes/playroom/work/masks_seg \
    --labels "rug,play_mat" \
    --out work/footprint_boundary_points.json \
    --preview-dir reviews/evidence/boundary_preview

# 2. 检查预览图 (reviews/evidence/boundary_preview/*.jpg)
#    如果对了，直接下一步；否则编辑 work/footprint_boundary_points.json

# 3. 运行测量
"$S2M310" tools/footprint_z0.py \
    --masks scenes/playroom/work/masks_seg \
    --labels "rug,play_mat" \
    --boundary-points work/footprint_boundary_points.json \
    --scene scenes/playroom \
    --out work/measure_mats.json \
    --evidence-dir reviews/evidence/measure
```

输出：
- `work/measure_mats.json` —— 测量结果 + 诊断
- `reviews/evidence/measure/*.jpg` —— 叠加证据图

**通过条件**：JSON 中所有物体的 `views_agree=true` 且 `boundary_status=pass`

### 阶段 2b：立体物体（点云 / 三视图）

```bash
# 方案 A：自动拟合 3D 包围盒
"$S2M310" tools/fit_object.py \
    --points scenes/playroom/work/pts_seg \
    --labels "stroller" \
    --scene scenes/playroom \
    --box3d \
    --out work/measure_stroller.json \
    --evidence-dir reviews/evidence/measure

# 方案 B：三视图对齐（更精确）
# 用 bbox_editor.py 在 Blender 中微调，或者人工在 3 张证据图上查看
```

输出：
- `work/measure_stroller.json` —— 包围盒 + 视图一致性检查
- `reviews/evidence/measure/*.jpg` —— 3 视图证据

**通过条件**：JSON 中 `max_cross_view_center_delta_m ≤ 0.05`

### 阶段 3：整体诊断

```bash
# 验证所有测量产物
"$S2M310" tools/measure_runner.py --scene scenes/playroom --verify-only

# 或者一条命令完整跑测 (如果未分割过)
"$S2M310" tools/measure_runner.py --scene scenes/playroom \
    --task flat:rug,play_mat \
    --task 3d:stroller \
    --verbose
```

输出：
- `work/measure_session.json` —— 总结报告（通过/失败/缺失）
- 控制台诊断信息

**预期**：所有任务 `status=passed`

---

## 返工流程（某物体失败）

```bash
# 1. 查看失败原因
cat work/measure_mats.json | python -m json.tool | grep -A 10 "views_agree"

# 2. 看证据图
# reviews/evidence/measure/rug-mat_meas_mats.jpg

# 3. 编辑边界点
nano work/footprint_boundary_points.json
# （找到失败物体对应的掩膜文件，调整坐标）

# 4. 重新测量
"$S2M310" tools/footprint_z0.py \
    --masks scenes/playroom/work/masks_seg \
    --labels "rug,play_mat" \
    --boundary-points work/footprint_boundary_points.json \
    --scene scenes/playroom \
    --out work/measure_mats.json \
    --evidence-dir reviews/evidence/measure

# 5. 验证
grep "views_agree" work/measure_mats.json
# 预期：所有物体 "views_agree": true
```

---

## 添加新物体

```bash
# 1. 更新规格
nano work/measurement_spec.json
# （在 objects[] 末尾添加新条目，例如：）
# {
#   "id": "new_furniture",
#   "names": ["west.shelf"],
#   "category": "3d",
#   "measurement_method": "fit_object",
#   ...
# }

# 2. 验证规格
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom --validate

# 3. 分割（如果还未分割过）
"$S2M310" tools/segment_objects.py --dump-masks --dump-points ...

# 4. 测量
"$S2M310" tools/measure_runner.py --scene scenes/playroom --task 3d:new_furniture

# 5. 检查结果
"$S2M310" tools/measure_runner.py --scene scenes/playroom --verify-only
```

---

## 常用命令速查

| 任务 | 命令 |
|---|---|
| 生成规格模板 | `measurement_spec_builder.py --generate-template` |
| 验证规格有效 | `measurement_spec_builder.py --validate` |
| 分割一次 | `segment_objects.py --ply ... --dump-masks --dump-points` |
| 自动提取边界点 | `extract_boundary_points.py --masks ... --labels ...` |
| 测量平放物体 | `footprint_z0.py --masks ... --boundary-points ...` |
| 测量立体物体 | `fit_object.py --points ... --box3d ...` |
| 整体诊断 | `measure_runner.py --verify-only` |
| 只验证特定物体 | `measure_runner.py --task flat:rug,mat` |

---

## 诊断信息解读

### footprint_z0.py 输出

```
✓ views_agree=true          → 两视图中心差 ≤ 5cm，通过
✗ views_agree=false         → 两视图差 > 5cm，需编辑边界点
✓ boundary=pass             → 外边界点投影误差 ≤ 5cm，通过
✗ boundary=fail             → 外边界误差 > 5cm，需调点
⚠ boundary=unverified       → 无外边界参考点，跳过检查
```

### fit_object.py 输出

```
max_cross_view_center_delta_m < 0.05  → 通过
max_cross_view_center_delta_m ≥ 0.05  → 失败，需修调 bbox
```

### measure_runner.py 输出

```
✓ passed                    → 该任务所有物体通过
✗ failed                    → 至少一个物体未通过
⚠ incomplete                → 缺少输入产物（掩膜/点云）
```

---

## 文件位置速查

| 目的 | 路径 |
|---|---|
| 规格定义 | `scenes/playroom/work/measurement_spec.json` |
| 外边界点 | `scenes/playroom/work/footprint_boundary_points.json` |
| 足迹测量结果 | `scenes/playroom/work/measure_mats.json` |
| 3D 包围盒结果 | `scenes/playroom/work/measure_stroller.json` |
| 整体诊断报告 | `scenes/playroom/work/measure_session.json` |
| 边界点预览 | `scenes/playroom/reviews/evidence/boundary_preview/` |
| 测量叠加图 | `scenes/playroom/reviews/evidence/measure/` |

---

## 环境设置（首次）

```bash
# 1. 检查环境
"$S2M310" tools/bootstrap_env.py --check-only

# 2. 获得 s2m310 路径（用于分割/渲染）
where conda
# 然后用该路径激活：
conda activate s2m310
which python
# 记下路径，后续分割/渲染时用此 python

# 3. 获得 Blender 路径（用于装配/审计）
where blender
# 或在 ENV_NOTES.md 中查看
```

---

## 提交规范

```bash
# 编辑规格
git add work/measurement_spec.json
git commit -m "feat(measurement): update spec for new objects"

# 编辑边界点
git add work/footprint_boundary_points.json
git commit -m "fix(measurement): tune boundary points after verification"

# 完成测量
git add work/measure_*.json reviews/evidence/measure/*.jpg
git commit -m "feat(measure): complete measurements for <object_name>"

# 诊断报告
git add work/measure_session.json
git commit -m "docs(measurement): diagnostic report and pass/fail summary"
```

---

## 链接

- 📖 完整文档：`docs/MEASUREMENT_WORKFLOW.md`
- 📋 测量规程：`docs/AGENTS.md` §9–9.9
- 🔧 工具帮助：`"$S2M310" tools/<tool>.py --help`
- 🏠 环境设置：`docs/ENV_NOTES.md`

---

**打印此页或添加书签，下次测量时参考。**

**更新日期**：2026-12-05  
**新工具首次可用**：提交 92b8d52
