# playroom 重测 - Git Bash 执行指南

> 环境：本项目唯一解释器 `S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"`；
> 文中每个 `"$S2M310"` 都指它。禁止跨环境执行代码（AGENTS.md §3）。


**目的**: 在 Git Bash 中运行完整的 playroom 重测流程

---

## 快速开始

### 1. 打开 Git Bash

在项目根目录右键 → "Git Bash Here"

或者：
```bash
cd D:\Code\demoSplatToMesh
```

### 2. 运行脚本

```bash
bash scripts/remeasure_playroom_gitbash.sh
```

---

## 脚本会做什么

### 自动检查
- ✓ 验证项目目录
- ✓ 检查 s2m310 Python 环境
- ✓ 检查依赖（scipy, ultralytics）
- ✓ 检查深度图是否存在

### 交互式选择

如果**没有深度图**，脚本会询问：

```
选项 1: 使用 splat_analyzer 生成深度图
选项 2: 跳过分割，使用现有测量数据
选项 3: 手工创建掩膜
```

#### 选项 1 详解
如果你有 splat_analyzer 的输出：
```
请输入 splat_analyzer 路径: C:\path\to\splat_analyzer\out_medium
```

脚本会使用这些深度图进行完整的 3D 分割。

#### 选项 2 详解
直接跳到诊断步骤，使用现有的：
- `measure_mats.json`
- `measure_stroller.json`
- `measure_wardrobe.json`

适合只想看诊断报告的情况。

#### 选项 3 详解
脚本会退出，你可以手工创建掩膜后重新运行。

### 自动执行步骤

选择选项后，脚本会自动：

1. **备份旧数据**
   ```
   scenes/playroom/work/backup_<timestamp>/
   ```

2. **Phase 1 Step 1: 分割**（如果有深度图）
   ```
   生成: masks_seg/*.png
   生成: pts_seg/*.npy
   ```

3. **Phase 1 Step 2: 自动提取边界点**
   ```
   生成: footprint_boundary_points_new.json
   生成: reviews/evidence/boundary_preview/*.jpg
   ```

4. **Phase 1 Step 3: 平放物体测量**
   ```
   生成: measure_mats_new.json
   生成: reviews/evidence/measure_new/*.jpg
   ```

5. **Phase 1 Step 4: 立体物体测量**
   ```
   生成: measure_stroller_new.json
   生成: measure_wardrobe_new.json
   ```

6. **Phase 1 Step 5: 诊断**
   ```
   生成: measure_session.json
   显示: 通过/失败状态
   ```

7. **对比报告**
   ```
   显示: 新旧测量差异
   建议: 是否需要更新 parts/
   ```

---

## 预期输出

### 成功情况

```
================================================================================
Phase 1 完成
================================================================================

新旧测量对比:
--------------------------------------------------------------------------------

物体 1:
  旧尺寸: [2.609, 1.083] m
  新尺寸: [2.615, 1.088] m
  中心位移: [0.6, 0.5] cm
  旧 views_agree: True
  新 views_agree: True
  新诊断字段:
    meas_floor_wide ↔ meas_mats: 0.0025 m
  ✅ 无需更新

物体 2:
  旧尺寸: [1.738, 1.358] m
  新尺寸: [1.745, 1.365] m
  中心位移: [0.7, 0.4] cm
  旧 views_agree: True
  新 views_agree: True
  新诊断字段:
    meas_floor_wide ↔ meas_mats: 0.0018 m
  ✅ 无需更新

================================================================================
下一步:
1. 查看证据图确认测量正确
2. 根据对比报告决定是否更新 parts/*.py
3. 参考 REMEASURE_PLAYROOM_GUIDE.md 的 Phase 2
```

### 如果需要更新

```
物体 1:
  ...
  中心位移: [8.3, -6.2] cm
  ⚠️  建议更新 parts/floor.py
```

这时需要编辑 `scenes/playroom/parts/floor.py` 更新坐标。

---

## 故障排查

### 问题 1: 找不到 s2m310 Python

**症状**:
```
❌ 未找到 s2m310 Python: /c/Users/xxx/...
```

**解决**:
编辑脚本第 13 行，修改为正确路径：
```bash
S2M310_PYTHON="/c/Users/YOUR_USERNAME/miniconda3/envs/s2m310/python.exe"
```

### 问题 2: 缺少依赖

**症状**:
```
❌ 缺少依赖，正在安装...
```

**解决**:
脚本会自动安装，或手动：
```bash
conda activate s2m310
pip install scipy ultralytics
```

### 问题 3: 分割失败

**症状**:
```
❌ 分割失败
TypeError: ...
```

**解决**:
检查：
1. 深度图路径是否正确
2. 参考图是否存在
3. poses.json 格式是否正确

### 问题 4: Git Bash 中文乱码

**解决**:
```bash
# 在 Git Bash 中设置
export LANG=zh_CN.UTF-8
```

或在 Git Bash 的 Options → Text → Locale 设置为 zh_CN, UTF-8

---

## 文件位置

### 输入
- `scenes/playroom/data/splat.ply`
- `scenes/playroom/renders/ref/*.png`
- `scenes/playroom/work/poses.json`

### 输出
- `scenes/playroom/work/masks_seg/` - 掩膜
- `scenes/playroom/work/pts_seg/` - 点云
- `scenes/playroom/work/measure_*_new.json` - 新测量
- `scenes/playroom/work/measure_session.json` - 诊断
- `scenes/playroom/reviews/evidence/measure_new/` - 证据图

### 备份
- `scenes/playroom/work/backup_<timestamp>/` - 旧测量

---

## 完成后

### 1. 查看证据图

```bash
# 在 Windows 资源管理器中打开
explorer.exe scenes/playroom/reviews/evidence/measure_new
```

检查：
- 掩膜是否对齐
- 边界点是否合理
- 测量结果是否可信

### 2. 查看诊断报告

```bash
cat scenes/playroom/work/measure_session.json | python -m json.tool
```

### 3. 决定是否更新模型

如果中心位移 > 5cm，参考 `REMEASURE_PLAYROOM_GUIDE.md` 的 Phase 2 更新 `parts/*.py`

---

## 一键命令（如果确定要重测）

```bash
# Git Bash 中一键执行
cd /d/Code/demoSplatToMesh && bash scripts/remeasure_playroom_gitbash.sh
```

---

## 相关文档

- `REMEASURE_PLAYROOM_GUIDE.md` - 详细指南（包括 Phase 2）
- `REMEASURE_EXECUTION_FINAL_REPORT.md` - 执行报告和分析
- `SPEC_WORKFLOW_QUICK_START.txt` - 规格工具快速入门

---

**准备好了吗？运行**: `bash scripts/remeasure_playroom_gitbash.sh`
