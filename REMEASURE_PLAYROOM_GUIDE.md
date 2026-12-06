# playroom 重新测量和建模 - 操作指南

> 环境：本项目唯一解释器 `S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"`；
> 文中每个 `"$S2M310"` 都指它。禁止跨环境执行代码（AGENTS.md §3）。


**目标**: 使用新的测量工具重新测量 playroom，并根据结果更新 3D 模型

**时间**: 预计 1-2 小时

---

## 前置条件

- [x] splat.ply 存在
- [x] 参考图存在 (8 张)
- [x] measurement_spec.json 存在
- [x] s2m310 环境存在
- [x] 旧测量已备份

---

## 执行步骤

### 阶段 1: 重新测量

#### Step 1: 激活环境并运行脚本

```bash
cd D:\Code\demoSplatToMesh

# 激活 s2m310 环境
conda activate s2m310

# 创建脚本目录（如果不存在）
mkdir -p scripts

# 运行完整测量流程
bash scripts/remeasure_playroom.sh
```

**预期输出**:
- `work/masks_seg/` - 分割掩膜
- `work/pts_seg/` - 点云数据
- `work/footprint_boundary_points_new.json` - 自动提取的边界点
- `work/measure_mats_new.json` - 地垫测量结果
- `work/measure_stroller_new.json` - 婴儿车测量结果
- `work/measure_wardrobe_new.json` - 衣柜测量结果
- `reviews/evidence/measure_new/` - 证据图

#### Step 2: 查看测量结果

```bash
# 查看诊断报告
cat scenes/playroom/work/measure_session.json | python -m json.tool

# 查看新的地垫测量
cat scenes/playroom/work/measure_mats_new.json | python -m json.tool | head -100

# 查看证据图
explorer.exe scenes\playroom\reviews\evidence\measure_new
```

**检查项**:
- [ ] `views_agree` 是否为 `true`
- [ ] `cross_view_deltas_m` 中心差是否 ≤ 5cm
- [ ] `boundary_checks` 是否通过
- [ ] 证据图是否显示良好对齐

---

### 阶段 2: 对比和更新模型

#### Step 1: 对比新旧测量

创建对比脚本：

```bash
python << 'PYTHON'
import json
from pathlib import Path

scene = Path("scenes/playroom/work")

# 读取旧测量
old_mats = json.load(open(scene / "measure_mats.json"))
# 读取新测量
new_mats = json.load(open(scene / "measure_mats_new.json"))

print("地垫测量对比")
print("=" * 80)

for i, (old_obj, new_obj) in enumerate(zip(old_mats.get("objects", []), new_mats.get("objects", []))):
    print(f"\n物体 {i+1}:")
    print(f"  旧尺寸: {old_obj.get('size_m')} m")
    print(f"  新尺寸: {new_obj.get('size_m')} m")
    print(f"  旧中心: {old_obj.get('center_xy')}")
    print(f"  新中心: {new_obj.get('center_xy')}")
    print(f"  旧 views_agree: {old_obj.get('views_agree')}")
    print(f"  新 views_agree: {new_obj.get('views_agree')}")
    
    if 'cross_view_deltas_m' in new_obj:
        print(f"  新诊断字段:")
        for v1, v2, delta in new_obj['cross_view_deltas_m']:
            print(f"    {v1} ↔ {v2}: {delta:.4f} m")

PYTHON
```

#### Step 2: 决定是否需要更新 parts/

**决策树**:

```
新测量与旧测量差异 > 5cm？
  ├─ Yes → 需要更新 parts/
  │   └─ 哪些参数需要改？
  │       ├─ 位置 (center_xy)
  │       ├─ 尺寸 (size_m)
  │       └─ 朝向 (angle_deg)
  │
  └─ No → 保持现有 parts/
      └─ 只更新测量文件即可
```

#### Step 3: 更新 parts/（如需要）

假设地垫的中心位置变化了 8cm，需要更新：

```bash
# 1. 查看当前 parts/ 中的地垫定义
cat scenes/playroom/parts/floor.py | grep -A 20 "def build_rug"

# 2. 根据新测量更新坐标
# 例如: 旧 center_xy = [-0.389, 0.524]
#       新 center_xy = [-0.420, 0.530]
#       差异 = [-0.031, 0.006] = 3.1cm (Y), 0.6cm (X)

# 3. 编辑 parts/floor.py
nano scenes/playroom/parts/floor.py
# 或用你喜欢的编辑器
```

**更新示例**:

```python
# 旧代码 (parts/floor.py)
def build_rug(root, cfg):
    corners_xy = [
        [-1.028, -0.344],
        [-1.111, 1.392],
        [0.247, 1.436],
        [0.330, -0.300]
    ]
    # ...

# 新代码 (根据新测量 center_xy 和 size_m 调整)
def build_rug(root, cfg):
    # 新中心: [-0.420, 0.530]
    # 新尺寸: [1.358, 1.738]
    corners_xy = [
        [-1.059, -0.339],  # 调整后的坐标
        [-1.142, 1.399],
        [0.218, 1.443],
        [0.301, -0.293]
    ]
    # ...
```

#### Step 4: 重新装配场景

```bash
# 1. 重新装配
"$S2M310" tools/assemble_scene.py --scene scenes/playroom

# 2. 检查装配报告
cat scenes/playroom/work/assemble_report.json | python -m json.tool

# 3. 验证闸门
"$S2M310" tools/gate_check.py --scene scenes/playroom

# 4. 检查 BVH（碰撞检测）
"$S2M310" tools/bvh_audit.py --scene scenes/playroom
```

**预期结果**:
```
[PASS] alignment
[PASS] inventory
[PASS] partition
[PASS] part
[PASS] assemble
[PASS] audit
[PASS] converge
[PASS] shell
```

---

## 验收标准

### 测量阶段

- [ ] 所有物体的 `views_agree = true`
- [ ] `cross_view_deltas_m` 显示多视图中心差 ≤ 5cm
- [ ] 证据图显示掩膜、点云与参考图对齐良好
- [ ] 新诊断字段（`cross_view_deltas_m`, `boundary_checks`）正确输出

### 建模阶段

- [ ] 更新后的 parts/ 能正常装配
- [ ] 8 个闸门全部通过
- [ ] BVH audit 显示 0 相交
- [ ] scene.blend 能在 Blender 中正常打开

---

## 故障排查

### 分割失败

**症状**: `segment_objects.py` 报错

**检查**:
1. 是否在 s2m310 环境中？
2. `scipy` 是否安装？
3. GPU 是否可用？

**解决**:
```bash
conda activate s2m310
pip install scipy opencv-python
```

### 边界点提取失败

**症状**: `extract_boundary_points.py` 找不到候选点

**检查**:
1. 掩膜文件是否存在？
2. 标签是否正确？

**解决**:
- 检查 `work/masks_seg/index.json`
- 确认标签拼写正确

### 测量失败 (views_agree = false)

**症状**: 两视图中心差 > 5cm

**原因**:
- 掩膜分割不准确
- 边界点选择不当
- 物体实际位置在两个视图不一致（遮挡、反射）

**解决**:
1. 查看证据图，识别问题
2. 手工编辑 `footprint_boundary_points_new.json`
3. 重新运行 `footprint_z0.py`

---

## 文件清单

### 输入文件

| 文件 | 用途 |
|---|---|
| `data/splat.ply` | 3DGS 模型 |
| `renders/ref/*.png` | 参考图 (8 张) |
| `work/measurement_spec.json` | 测量规格 |
| `work/poses.json` | 相机参数 |

### 中间产物

| 文件 | 阶段 |
|---|---|
| `work/masks_seg/` | 分割 |
| `work/pts_seg/` | 分割 |
| `work/footprint_boundary_points_new.json` | 测量准备 |
| `work/measure_*_new.json` | 测量结果 |
| `reviews/evidence/measure_new/` | 证据图 |

### 最终输出

| 文件 | 用途 |
|---|---|
| `parts/*.py` (更新) | 模型定义 |
| `scene.blend` | Blender 场景 |
| `work/assemble_report.json` | 装配报告 |

---

## 下一步

完成后，建议：

1. **提交到 Git**
   ```bash
   git add scenes/playroom/work/measure_*_new.json
   git add scenes/playroom/parts/*.py  # 如果修改了
   git commit -m "feat(playroom): remeasure with new tools and update model"
   ```

2. **文档化变更**
   - 记录哪些参数改了、为什么改
   - 更新 `work/alignment_backlog.md` 或类似文档

3. **验证渲染**
   - 在 Blender 中打开 `scene.blend`
   - 检查物体位置是否合理
   - 渲染几帧测试

---

**开始时间**: _____________  
**完成时间**: _____________  
**验收人**: _____________
