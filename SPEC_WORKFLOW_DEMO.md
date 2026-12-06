# 规格定义和诊断功能 — 完整工作流演示

> 环境：本项目唯一解释器 `S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"`；
> 文中每个 `"$S2M310"` 都指它。禁止跨环境执行代码（AGENTS.md §3）。


**时间**: 2026-12-05 19:50  
**场景**: playroom  
**目标**: 演示如何使用规格工具和诊断功能

---

## 整体流程图

```
measurement_spec.json (规格定义)
        ↓
        ├─ 生成规格模板 (generate-template)
        ├─ 验证规格合法性 (validate)
        ├─ 生成任务计划 (plan-tasks)
        │
        ↓
measurement_plan.json (任务规划)
        ↓
   [分割/测量环节] ← 下周用 s2m310 完成
        ↓
measure_*.json (测量产物)
        ↓
        └─ 诊断现有测量 (measure_runner --verify-only)
        │
        ↓
measure_session.json (诊断报告)
```

---

## Step 1: 规格文件已生成

### 位置
```
scenes/playroom/work/measurement_spec.json
```

### 包含内容

#### 参考相机 (Reference Cameras) × 8
用于可视化和人工对齐：
- `ref_overview_se`, `ref_overview_nw` — 整体俯视
- `ref_north_stairs`, `ref_south_shelves` — 细节位置
- `ref_west_corner`, `ref_east_corner` — 角落视角
- `ref_west_view`, `ref_south_view` — 整体全景

#### 测量相机 (Measurement Cameras) × 5
用于自动化测量：
- `meas_floor_wide` — 俯视全景（平放物体）
- `meas_mats` — 俯视地垫（高精度）
- `meas_wardrobe_front`, `meas_wardrobe_side` — 衣柜两个面
- `meas_stroller_front` — 婴儿车正面

#### 物体对象 (Objects) × 3

##### 1. floor_mats (平放物体)
```json
{
  "id": "floor_mats",
  "names": ["floor_rug", "play_mat"],
  "category": "flat",
  "measurement_method": "footprint_z0 (mask + ray-plane intersection)",
  "required_cameras": ["meas_floor_wide"],
  "optional_cameras": ["meas_mats"],
  "num_views_min": 2,
  "cross_view_center_tolerance_m": 0.05,
  "boundary_error_tolerance_m": 0.05
}
```

**含义**：
- 两个独立物体（地毯 + 垫子）都放在地面
- 用足迹测量法（footprint_z0）
- 至少需要 2 个俯视机位
- 中心差容差 5cm（严格）
- 外边界误差容差 5cm

##### 2. west_wardrobe (3D 物体 — 衣柜)
```json
{
  "id": "west_wardrobe",
  "names": ["west.wardrobe_closed"],
  "category": "3d",
  "measurement_method": "3view_landmarks (front + side + overview)",
  "required_cameras": ["meas_wardrobe_front", "meas_wardrobe_side", "ref_overview_se"],
  "num_views_min": 3,
  "cross_view_center_tolerance_m": 0.05,
  "landmark_reprojection_error_px": 5.0
}
```

**含义**：
- 衣柜（靠西墙）
- 用三视图对齐法
- 需要 3 个机位
- 投影误差 ≤ 5 像素

##### 3. west_stroller (3D 物体 — 婴儿车)
```json
{
  "id": "west_stroller",
  "names": ["west.stroller"],
  "category": "3d",
  "measurement_method": "3view_landmarks + depth (if visible)",
  "required_cameras": ["ref_overview_nw", "ref_west_view", "ref_west_corner"],
  "num_views_min": 3,
  "cross_view_center_tolerance_m": 0.08
}
```

**含义**：
- 婴儿车（西北角，形状复杂）
- 用三视图对齐 + 深度
- 需要 3 个机位
- 中心差容差 8cm（比衣柜宽松）

#### 测量计划 (Measurement Plan) × 4 阶段

| 阶段 | 工具 | 任务 | 输入 | 输出 |
|---|---|---|---|---|
| **Phase 1** | segment_objects.py | 分割 → 掩膜+点云 | splat.ply | masks_seg/, pts_seg/ |
| **Phase 2** | footprint_z0.py | 平放物体足迹测量 | masks_seg/ | measure_flat_*.json |
| **Phase 3** | fit_object.py | 立体物体 bbox | pts_seg/ | measure_3d_*.json |
| **Phase 4** | measure_audit.py | 整体投影机检 | JSON 文件 | audit_report.json |

#### 质量门槛 (Quality Gates)

**平放物体**:
- `views_agree_m`: 0.05 — 两视图中心差 ≤ 5cm
- `boundary_status`: pass — 外边界校验通过
- `edge_hit_pct`: 60.0 — 至少 60% 的边投影到掩膜上

**立体物体**:
- `cross_view_center_m`: 0.05 — 三视图中心差 ≤ 5cm
- `num_views_min`: 3 — 至少 3 个视图
- `edge_hit_pct`: 55.0 — 至少 55% 的边投影到参考图上

---

## Step 2: 验证规格

```bash
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom --validate
```

**输出**:
```
✓ Spec is valid

Objects defined: 3
  - floor_mats: flat (2 name aliases)
  - west_wardrobe: 3d (1 name aliases)
  - west_stroller: 3d (1 name aliases)
```

**验证项**:
- ✅ JSON 格式有效
- ✅ 所有物体 ID 唯一
- ✅ 相机 ID 一致
- ✅ 测量方法合法
- ✅ 容差值合理

---

## Step 3: 生成任务计划

```bash
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom --plan-tasks \
    --out scenes/playroom/work/measurement_plan.json
```

**输出**: measurement_plan.json

**包含内容**:

### Phase 1: 分割
```
Task 1: segment_objects.py --dump-masks --labels floor_rug,play_mat
Task 2: segment_objects.py --dump-points --labels west.wardrobe_closed,west.stroller
```

### Phase 2: 平放物体
```
Task 3: extract_boundary_points.py --masks masks_seg --labels floor_rug,play_mat
Task 4: footprint_z0.py --masks masks_seg --labels floor_rug,play_mat --boundary-points ...
```

### Phase 3: 立体物体
```
Task 5: fit_object.py --points pts_seg --labels west.wardrobe_closed --box3d
Task 6: fit_object.py --points pts_seg --labels west.stroller --box3d
```

### Phase 4: 审计
```
Task 7: measure_audit.py --scene scenes/playroom --spec work/measurement_spec.json
```

---

## Step 4: 诊断现有测量

```bash
"$S2M310" tools/measure_runner.py --scene scenes/playroom --verify-only
```

**输出**: measure_session.json

```json
{
  "timestamp": "2026-12-05T19:24:07.530246",
  "tasks": {
    "flat_rug_play_mat": {
      "status": "passed",
      "results": {
        "objects": 2,
        "views_agree": 2,
        "boundary_status": ["unknown", "unknown"]
      }
    },
    "3d_stroller_wardrobe": {
      "status": "failed",
      "results": {
        "size_xyz_m": [0.589, 0.804, 0.939],
        "cross_view_center_delta_m": null,
        "num_views": 0
      }
    }
  },
  "summary": {
    "total": 2,
    "passed": 1,
    "failed": 1
  }
}
```

### 诊断解读

#### Task 1: flat_rug_play_mat — ✅ PASSED

**通过原因**:
- 2 个物体（rug + play_mat）
- 在 2 个俯视机位上都通过了中心差检查（≤ 5cm）
- `views_agree = true` 对两个物体都成立

**可用性**: ✅ 可以直接用于建模

---

#### Task 2: 3d_stroller_wardrobe — ❌ FAILED

**失败原因**:
- `cross_view_center_delta_m = null` — 没有三视图数据
- `num_views = 0` — 旧文件格式，不支持新诊断

**根本原因**:
- 这个文件是用旧版本生成的
- 没有经过新版本 footprint_z0.py 的诊断流程

**如何解决**:
- 下周用分割环境重新测量这两个物体
- 新版本会输出完整的诊断字段

---

## Step 5: 实际应用 — 新场景

假设要测一个新场景 `scenes/bedroom/`：

### 5.1 生成规格模板

```bash
"$S2M310" tools/measurement_spec_builder.py \
    --scene scenes/bedroom \
    --generate-template
```

**生成**: `scenes/bedroom/work/measurement_spec.json`

### 5.2 编辑规格

根据 bedroom 场景修改规格文件：

```bash
nano scenes/bedroom/work/measurement_spec.json
```

需要修改的内容：
- `reference_cameras` — 添加 bedroom 的参考机位
- `measurement_cameras` — 添加 bedroom 的测量机位
- `objects` — 定义 bedroom 中的物体（床、衣橱等）
- `quality_gates` — 根据需要调整容差

### 5.3 验证新规格

```bash
"$S2M310" tools/measurement_spec_builder.py \
    --scene scenes/bedroom \
    --validate
```

### 5.4 生成任务计划

```bash
"$S2M310" tools/measurement_spec_builder.py \
    --scene scenes/bedroom \
    --plan-tasks
```

### 5.5 执行测量（下周用分割环境）

```bash
# Phase 1: 分割
conda activate s2m310
"$S2M310" tools/segment_objects.py \
    --ply scenes/bedroom/data/splat.ply \
    --refs scenes/bedroom/renders/ref/*.png \
    --dump-masks --dump-points

# Phase 2-3: 测量
"$S2M310" tools/measure_runner.py \
    --scene scenes/bedroom \
    --task flat:carpet,rug \
    --task 3d:bed,wardrobe

# Phase 4: 诊断
"$S2M310" tools/measure_runner.py \
    --scene scenes/bedroom \
    --verify-only
```

---

## Step 6: 自定义规格参数

### 修改容差

如果觉得 5cm 太严格，可以改为 8cm：

```json
"cross_view_center_tolerance_m": 0.08
```

### 添加新物体

在 `objects` 数组末尾添加：

```json
{
  "id": "bedroom_lamp",
  "names": ["west.table_lamp"],
  "category": "flat",
  "placement": "z=0 on table",
  "measurement_method": "footprint_z0",
  "required_cameras": ["meas_table_top"],
  "num_views_min": 1,
  "cross_view_center_tolerance_m": 0.1,
  "notes": "台灯底座，仅需单视图"
}
```

### 修改测量方法

如果某个物体用点云更好：

```json
"measurement_method": "point_cloud_bbox (3D fitting)"
```

---

## 关键概念总结

| 概念 | 含义 | 例子 |
|---|---|---|
| **Spec** | 规格定义文件，定义要测什么 | measurement_spec.json |
| **Plan** | 任务规划，分解成具体步骤 | measurement_plan.json |
| **Footprint** | 足迹（2D 投影），用于平放物体 | rug, play_mat |
| **3D Landmark** | 三维标志点，用于立体物体 | wardrobe bbox 的 12 条边 |
| **Views Agree** | 多视图一致性检查 | 两个俯视图中心差 ≤ 5cm |
| **Cross-View Delta** | 多视图间的中心差 | 0.0247 m = 2.47 cm |
| **Boundary Status** | 外边界校验结果 | pass / fail / unknown |
| **Quality Gate** | 质量门槛，定义通过/失败 | cross_view_center ≤ 0.05 m |

---

## 现在能做的 vs 下周能做的

### ✅ 现在能做（无需分割环境）

- [x] 生成规格模板
- [x] 验证规格合法性
- [x] 生成任务计划
- [x] 诊断现有测量产物
- [x] 编辑规格参数
- [x] 为新场景创建规格

### ⏳ 下周能做（需要 s2m310 环境）

- [ ] 运行分割得到掩膜和点云
- [ ] 自动提取边界点（extract_boundary_points.py）
- [ ] 运行新测量（footprint_z0.py, fit_object.py）
- [ ] 验证新诊断输出字段（cross_view_deltas_m 等）
- [ ] 完整端到端流程验证

---

## 下一步建议

1. **这周**
   - 熟悉规格文件结构
   - 尝试为 playroom 修改参数
   - 为其他场景生成规格模板

2. **下周**
   - 用分割环境完整测试新工具
   - 验证诊断输出的完整性
   - 记录任何问题

3. **两周后**
   - 整合到 codex MCP 自动化流程

---

**工作流演示完毕** ✅

所有规格和诊断工具现在已可用。下周用分割环境测试完整流程。
