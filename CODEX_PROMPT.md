## Codex 精细建模指导提示词

### 项目背景
- **项目**：SplatToMesh - 从3D高斯点云重建照片级Blender场景
- **当前阶段**：P3 playroom 高精度建模
- **已完成**：参数化粗模（位置、朝向、几何正确）、新测量数据应用、几何审计（0穿模）
- **现在需要**：升级部件为高精度细节模型

### 你的任务
使用 Blender Python + 参数化方式，对以下部件进行精细化建模：

#### 优先级 1（地面和软装）- 视觉重点
1. **地毯** (`floor_items.py` - `_striped_rug`)
   - 目标：10条竖条纹 + 金色包边 + 织物细节
   - 技术：细分网格、条纹UV分割、微纹理
   
2. **泡沫垫** (`floor_items.py` - `_foam_mat`)
   - 目标：8×4格子布局 + 字母浮雕 + 配色
   - 技术：字母几何、格子边界、光滑渐变

3. **豆袋** (`floor_items.py` - `_yellow_bag`, `_red_bag`)
   - 目标：有褶皱感的柔软形状
   - 技术：细分曲面 Lv2、微小扰动

4. **儿童椅** (`floor_items.py` - `_chair`)
   - 目标：圆角座垫 + 金属腿 + 布料纹理
   - 技术：细分、倒角、材质分离

#### 优先级 2（家具）
5. **衣柜** (`west_wall.py` - 衣柜部分)
   - 目标：4扇门 + 门缝线 + 把手沟槽
   - 技术：边细分、凹陷、高度细节

6. **婴儿车** (`west_wall.py` - 婴儿车部分)
   - 目标：4个轮毂细节 + 车架 + 推把
   - 技术：圆柱形、细节刻画

#### 优先级 3（架子和桌子）
7. **书架** (`north_wall.py`)
   - 目标：5层层板 + 木纹对齐 + 书脊厚度变化
   - 技术：细分、UV对齐、参数化书籍

8. **书桌** (`north_wall.py`)
   - 目标：圆角台面 + 金属腿 + 显示器
   - 技术：倒角、材质混合

### 技术规范

**使用 `_detail.py` 中的工具：**
```python
pbr(key, kind, blend=1.0, color=None)      # PBR材质（已有贴图）
subdiv(obj, levels=2)                       # Catmull-Clark细分
bevel(obj, width)                           # 边倒角
face_uv(obj, grain=None)                    # UV展开（木纹方向对齐）
rounded_boxes(name, bounds, mat, col, parent, radius, grain)  # 圆角盒体
tubes(name, paths, mat, col, parent, sides=10)  # 管道
add_rings(verts, faces, rings, caps=True, loop=False)  # 环形网格
```

**可用材质类型** (`_detail.pbr`参数)：
- `kind="wood"` - 白枫木纹 (2.5x重复，粗糙度 0.4-0.6)
- `kind="cloth"` - 双向织物 (15x重复，粗糙度 0.7-0.9)  
- `kind="metal"` - 金属 (12x重复，粗糙度 0.1-0.2)

**参数化约束：**
- 保持现有常量名称（TAB, CHAIR_A, RUG_QUAD 等）
- 不要改变物体位置/朝向（已验证正确）
- 不要改变集合层级结构
- 细分层级 Lv2 为标准（性能 vs 质量平衡）

### 文件位置
- 源代码：`scenes/playroom/parts/*.py`
- PBR贴图：`scenes/playroom/data/detail_pbr/`（已下载）
- 材质注册表：`scenes/playroom/parts/materials.py`
- 工具函数：`scenes/playroom/parts/_detail.py`

### 验收标准
1. **代码质量**
   - 编译无错（`assemble_scene.py --all` 通过）
   - 参数化设计保留（常量不变）
   - 注释清晰（中文）

2. **建模质量**（不需要验证渲染）
   - 顶点数合理（Lv2细分 ≤ 50K顶点/部件）
   - UV展开无重叠（face_uv 自动处理）
   - 几何拓扑正确（无孤立顶点/边）

3. **几何审计通过**
   - 运行 `bvh_audit.py --shrink 0.002` 无穿模

### 参考资源
- 参考照片：`renders/ref/ref_*.png`
- 旧代码（粗模）：`git show 6197e7c:scenes/playroom/parts/`
- Blender API：官方文档 bpy.ops.*, bmesh.*

### 交付物
1. 修改后的 `parts/*.py` 文件（带细节几何）
2. `scenes/playroom/work/assemble_report.json`（构建日志）
3. `scenes/playroom/work/audit_geometry.json`（审计结果）

**开始吧，从地毯和豆袋开始。**
