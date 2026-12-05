# Playroom 整体对位欠账清单

> 生成自 `work/alignment_review.json` + `reviews/structure_objects.json`。
> AABB 来自 `scene.blend`，单位米；状态是逐件对位的结论，不是建模完成度。
> **注意**：源文件 `alignment_review.json` 的 `note` 字段已损坏为问号/乱码，本清单不复述；需要备注时重跑生成脚本或人工补。

## 0. 统计与结论

| 状态 | 数量 | 项 |
|---|---:|---|
| 未对位 pending | 20 | `floor`, `ceiling`, `north_wall`, `south_wall`, `west_wall`, `east_wall`, `skirting`, `cornice`, `stairs_enclosure`, `corridor`, `stairs`, `railing`, `desk`, `kids_shelves`, `main_door`, `hall_door`, `hall_curtain`, `kids_table`, `chair_a`, `chair_b` |
| 部分对位 partial | 6 | `bookcase`, `stroller`, `storage_door`, `foam_mat`, `yellow_bag`, `pendants` |
| 已核对 checked | 4 | `wardrobe`, `rug`, `letter_puzzle`, `block_box` |
| 明确偏移 offset | 1 | `storage_picture` |
| 不可判 unverified | 1 | `red_bag` |

**结论**：32 项里只有 4 项走到「已核对」，26 项还没对位。当前不能进单物体细节阶段；先把全局和壳体清零。

**必须插队的项**：`storage_picture` 是唯一明确 `offset`（66–73px），不按大小后置，先修或先确认是否属于参考图/模型不对应。

**已 checked ≠ 对得准**：`rug` / `wardrobe` 的 `structure_check` `boundary_ok` 只有 29.3% / 36.7%，低分可能来自白贴白/纹理（见 TASKS §K4），必须看叠加图，不能拿状态当结论。

## 1. 全局与壳体（先修）

### 1.1 全局参数

| 项 | 状态 | 模型范围 (m) | 尺寸 (m) | 结构旁证 | 修改入口 |
|---|---|---|---|---|---|
| `floor` | 未对位 | x -2.21..1.75<br>y -2.47..1.77<br>z -0.06..0.00 | 3.96 × 4.23 × 0.06 | — | `parts/shell.py + scene_config.json(floor_z)` |
| `ceiling` | 未对位 | x -2.21..1.75<br>y -1.73..1.77<br>z 2.45..2.77 | 3.96 × 3.49 × 0.32 | — | `parts/shell.py + scene_config.json(ceiling_z)` |
| `north_wall` | 未对位 | x -2.14..1.75<br>y 1.68..1.83<br>z 0.00..2.71 | 3.89 × 0.14 × 2.71 | — | `parts/shell.py + parts/seams.py(NORTH)` |
| `south_wall` | 未对位 | x 0.37..1.67<br>y -1.79..-1.70<br>z 0.00..2.71 | 1.30 × 0.09 × 2.71 | — | `parts/shell.py + parts/seams.py(SOUTH)` |
| `west_wall` | 未对位 | x -2.27..-2.14<br>y -1.64..1.77<br>z 0.00..2.71 | 0.13 × 3.41 × 2.71 | — | `parts/shell.py + parts/seams.py(WEST)` |
| `east_wall` | 未对位 | x 1.67..1.81<br>y -1.73..1.68<br>z 0.00..2.71 | 0.13 × 3.41 × 2.71 | — | `parts/shell.py + parts/seams.py(EAST)` |
| `skirting` | 未对位 | x -2.20..1.75<br>y -1.73..1.77<br>z 0.00..0.19 | 3.95 × 3.49 × 0.19 | — | `parts/shell.py` |
| `cornice` | 未对位 | x -2.21..1.75<br>y -1.73..1.77<br>z 2.62..2.71 | 3.96 × 3.49 × 0.09 | — | `parts/shell.py` |

### 1.2 壳体结构

| 项 | 状态 | 模型范围 (m) | 尺寸 (m) | 结构旁证 | 修改入口 |
|---|---|---|---|---|---|
| `stairs_enclosure` | 未对位 | x -1.80..0.43<br>y -2.47..-1.70<br>z 0.00..2.71 | 2.24 × 0.77 × 2.71 | — | `parts/shell.py + parts/seams.py` |
| `corridor` | 未对位 | x -3.41..-2.20<br>y -1.64..-1.10<br>z -0.06..2.61 | 1.21 × 0.54 × 2.67 | — | `parts/shell.py + parts/seams.py` |
| `stairs` | 未对位 | x -1.80..0.38<br>y -2.41..-1.61<br>z 0.00..2.20 | 2.18 × 0.80 × 2.20 | Stairs_Flight<br>bnd 36.6% / ref_exp 5.7% | `parts/stairs.py + parts/seams.py` |
| `railing` | 未对位 | x -1.78..0.34<br>y -1.75..-1.63<br>z 0.00..2.71 | 2.11 × 0.12 × 2.71 | — | `parts/stairs.py` |

## 2. 固定大件（第二优先级）

### 2.1 家具与门窗

| 项 | 状态 | 模型范围 (m) | 尺寸 (m) | 结构旁证 | 修改入口 |
|---|---|---|---|---|---|
| `bookcase` | 部分对位 | x -1.38..-0.33<br>y 1.45..1.73<br>z 0.00..2.45 | 1.04 × 0.28 × 2.45 | North_Bookcase<br>bnd 62.3% / ref_exp 46.5% | `parts/north_wall.py` |
| `desk` | 未对位 | x -0.35..0.86<br>y 1.13..1.71<br>z 0.00..1.64 | 1.20 × 0.57 × 1.64 | North_Desk<br>bnd 56.3% / ref_exp 41.0% | `parts/north_wall.py` |
| `kids_shelves` | 未对位 | x 0.91..1.64<br>y 1.54..1.68<br>z 0.31..1.24 | 0.72 × 0.15 × 0.93 | — | `parts/north_wall.py` |
| `main_door` | 未对位 | x 0.45..1.12<br>y -1.71..-1.62<br>z 0.02..1.98 | 0.68 × 0.09 × 1.96 | South_Door<br>bnd 56.3% / ref_exp 27.4% | `parts/south_wall.py` |
| `wardrobe` | 已核对 | x -2.17..-1.45<br>y 0.25..1.75<br>z 0.00..2.47 | 0.72 × 1.49 × 2.47 | West_Wardrobe<br>bnd 36.7% / ref_exp 11.9% | `parts/west_wall.py` |
| `stroller` | 部分对位 | x -2.09..-1.52<br>y -0.80..0.08<br>z 0.00..1.00 | 0.57 × 0.88 × 1.00 | West_Stroller<br>bnd 31.5% / ref_exp 8.7% | `parts/west_wall.py` |
| `hall_door` | 未对位 | x 1.71..1.79<br>y 0.40..1.56<br>z 0.00..2.44 | 0.07 × 1.16 × 2.44 | — | `parts/east_wall.py` |
| `hall_curtain` | 未对位 | x 1.62..1.67<br>y 0.60..1.46<br>z 0.10..2.04 | 0.05 × 0.86 × 1.94 | — | `parts/east_wall.py` |
| `storage_door` | 部分对位 | x 1.67..1.75<br>y -1.73..-0.96<br>z 0.00..2.04 | 0.08 × 0.77 × 2.04 | — | `parts/east_wall.py` |

### 2.2 地面与吊挂

| 项 | 状态 | 模型范围 (m) | 尺寸 (m) | 结构旁证 | 修改入口 |
|---|---|---|---|---|---|
| `rug` | 已核对 | x -1.30..0.69<br>y -0.19..1.23<br>z 0.00..0.01 | 2.00 × 1.43 × 0.01 | Floor_Mat*<br>bnd 29.3% / ref_exp 15.6% | `parts/floor_items.py` |
| `foam_mat` | 部分对位 | x 0.60..1.70<br>y -0.73..1.68<br>z 0.00..0.01 | 1.10 × 2.41 × 0.01 | Floor_Mat*<br>bnd 29.3% / ref_exp 15.6% | `parts/floor_items.py` |
| `kids_table` | 未对位 | x 0.96..1.52<br>y -0.33..0.13<br>z 0.00..0.54 | 0.56 × 0.46 × 0.54 | — | `parts/floor_items.py` |
| `pendants` | 部分对位 | x -0.46..-0.15<br>y -1.40..-0.94<br>z 2.16..2.45 | 0.31 × 0.46 × 0.29 | Floor_PendantLights<br>bnd 20.8% / ref_exp 33.1% | `parts/floor_items.py` |

## 3. 小件（后置；offset 插队）

### 3.1 装饰与小件

| 项 | 状态 | 模型范围 (m) | 尺寸 (m) | 结构旁证 | 修改入口 |
|---|---|---|---|---|---|
| `storage_picture` | 明确偏移 | x 1.66..1.69<br>y -1.52..-1.06<br>z 2.11..2.38 | 0.03 × 0.46 × 0.27 | — | `parts/east_wall.py` |
| `chair_a` | 未对位 | x 1.04..1.34<br>y -0.68..-0.37<br>z 0.00..0.56 | 0.31 × 0.31 × 0.56 | — | `parts/floor_items.py` |
| `chair_b` | 未对位 | x 1.05..1.36<br>y 0.19..0.50<br>z 0.00..0.56 | 0.31 × 0.31 × 0.56 | — | `parts/floor_items.py` |
| `yellow_bag` | 部分对位 | x -0.92..-0.26<br>y -1.61..-1.15<br>z 0.04..0.34 | 0.67 × 0.46 × 0.30 | — | `parts/floor_items.py` |
| `red_bag` | 不可判 | x 0.39..1.11<br>y 0.50..1.21<br>z 0.01..0.38 | 0.72 × 0.71 × 0.36 | — | `parts/floor_items.py` |
| `letter_puzzle` | 已核对 | x -1.16..-0.86<br>y -0.04..0.31<br>z 0.01..0.03 | 0.29 × 0.34 × 0.01 | — | `parts/floor_items.py` |
| `block_box` | 已核对 | x -0.69..-0.46<br>y 0.52..0.75<br>z 0.01..0.07 | 0.23 × 0.23 × 0.06 | — | `parts/floor_items.py` |

## 4. 检查顺序与验收（初稿）

1. **全局参数复核**：先用 8 机位整场景叠加看有没有系统性偏移。
   所有墙线整体偏 → 查 `room_yaw_deg`；所有高度整体偏 → 查 `unit_to_m`；
   地/顶整体不对 → 查 `floor_z` / `ceiling_z`。**全局错了不要逐件修。**
2. **壳体结构**：墙线、地脚线、门洞/窗洞、楼梯间、走廊。先保证房间是对的。
3. **固定大件**：只看中心位置、占地轮廓、高度；不看抽屉/贴纸/材质细节。
4. **小件**：等大件稳定后再做；`storage_picture` 的 offset 插队先修。

**整体对位闸门（初筛，待这轮数据定标）**
- 结构线：8 机位叠加无系统性偏移；墙/地/顶/门洞轮廓 ≤5px（约 3–5cm）。
- 大件：可见轮廓/占地与参考图重合，中心偏差 ≤5cm；无悬空、穿墙、明显错位。
- 小件：允许 `deferred`；低对比记 `unverified`，不判错也不判对。
- 不允许还有 `fix` / `offset` 未闭环；每项至少有 1 张证据图。

**这个阶段不要做**：逐件量细节尺寸、用单方向 `part` 中位数当对位证据、改 `parts/` 细节去掩盖全局偏移。

## 5. 本轮机检基线（2026-12-05，16 samples EEVEE）

> 单方向 `model→ref` 中位数 + 2px 覆盖率，只做趋势，不能当整体对位验收（见 TASKS §K4）。
> `ref→model` 是反方向中位数：数值大说明参考图里有很多边没有被模型解释（缺内容/纹理/对位）。

| 机位 | model→ref 中位 | 2px 覆盖 | ref→model 中位 | 参考边 | 模型边 |
|---|---:|---:|---:|---:|---:|
| `ref_north_stairs` | 2.00 | 63.1% | 6.33 | 52667 | 18200 |
| `ref_north_door` | 2.00 | 50.2% | 9.00 | 35130 | 12526 |
| `ref_south_desk` | 3.61 | 38.7% | 9.22 | 24223 | 12115 |
| `ref_south_shelves` | 7.81 | 24.6% | 28.00 | 10137 | 6037 |
| `ref_west_corner` | 4.12 | 30.1% | 20.52 | 29864 | 11101 |
| `ref_east_window` | 9.00 | 17.7% | 30.00 | 12850 | 2880 |
| `ref_overview_se` | 2.24 | 48.7% | 12.37 | 40438 | 13580 |
| `ref_overview_nw` | 3.00 | 36.3% | 20.02 | 38501 | 10495 |

**读法**：

- 8 张整体 `model→ref` 中位 **3.30px**、2px 覆盖中位 **37.5%**。
- 最差 `ref_east_window` **9.00px / 17.7%**，其次 `ref_south_shelves` **7.81px / 24.6%**；
  这两个机位正好对应东墙门/窗帘、南墙书架，与清单里的 `pending` / `partial` 吻合。
- `ref→model` 中位 **6.3–30px**，说明参考图的边大量没被模型解释；这与 26 项未对位/部分对位一致。
- 这组数字**只用于同一批机位的前后对比**；不要拿 3.30px 证明“整体对好了”。

## 6. 结构线机检（2026-12-05，第一版 8 条）

> 工具 `tools/measure_audit.py`，spec `work/spec_alignment.json`，结果 `work/alignment_probe.json`。
> 判据：投影线 ≥60% 落在参考边 4px 内算 PASS；低对比（grad<0.06）记 `unverified`，不判对错。
> **0 FAIL 不等于全对**：只说明这 8 条线没有明确落在空处。

| 结构线 | 结论 | 有效机位 | hit / 中位 | 读法 |
|---|---|---|---|---|
| `floor.south` | PASS | `ref_south_desk` | 100% / 0.0px | 门右侧段落边；单机位 |
| `floor.north` | unverified | `ref_north_stairs`, `ref_overview_se` | 27.5%/14.2px, 23.8%/11.0px | 低对比；可能偏 11–14px，需看图 |
| `floor.east` | PASS | `ref_overview_nw` | 99.6% / 0.0px | 两门之间段；单机位 |
| `floor.west` | PASS | `ref_west_corner` | 100% / 1.0px | 婴儿车南侧短段；单机位 |
| `door.east.south` | unverified | `ref_east_window` 99.8%/1.0px；`ref_north_door` 0%/21.4px | 两机位矛盾 | 东窗图强证据但对比低；需确认哪张是门边 |
| `door.east.north` | verified（门厅侧复核） | `ref_north_door` 21.9%/15.8px；`meas_hall_side` y≈1.42 | 门厅侧主群中位 1.42m，模型 1.44m，差 ≤2cm；保留 1.44 |
| `opening.west.head` | unverified | `ref_west_corner` | 13.1% / 15.2px | 可能偏 15px，或暗走廊无可见边 |
| `stair.edge` | PASS | `ref_south_desk`, `ref_west_corner`, `ref_overview_nw` | 88.2/90.7/98.8%，0–1px | 三机位一致，最可信 |

**读法**：

- 4 条 PASS（南/东/西墙地交线 + 楼梯斜边）说明**没有明显的全局系统性偏移**。
- 但 `floor.south/east/west` 都只有 1 个有效机位，按项目“两机位一致”标准还不够，只能算初步信号；
  `stair.edge` 是三机位一致，可信度最高。
- 4 条 `unverified` 不是“对”，是“看不清/没证据”：北墙地交线、东门洞两边、西洞口顶。
  其中 `door.east.north` 已用门厅侧机位 `meas_hall_side` 复核：主群中位 1.42m vs 模型 1.44m，
  差 ≤2cm，保留 1.44（见 `work/measure_east_door_north.json`）。
  不能拿它们当通过，也不能判错。
- 下一步只看两张局部图，一次一个特征：
  1. `reviews/evidence/alignment/probe_crop/door_east_north_ref_north_door.jpg`（东门洞北边，最可疑）
  2. `reviews/evidence/alignment/probe_crop/floor_north_ref_north_stairs.jpg`（北墙地交线）

## 7. bbox 草模（2026-12-05）

> 工具 `tools/bbox_blockout.py`：从 `inventory.json` 的 `bbox_m` 一物一方块，挂 `SCENE_ROOT`（yaw=-1.2°），
> 输出 `blockout.blend` + `work/blockout_report.json`。盒子按 confidence 上色（绿=high、黄=medium、红=low）。
> 盒子只用于整体位置/体积对位，不是交付几何。

- 盒子数：26；8 机位渲染（16 samples EEVEE）。
- 图：`reviews/evidence/blockout/blockout_sheet_1_structures.jpg`、`_2_overviews.jpg`
  （左=参考+边，中=草模+边，右=黄色≤1px）。
- 报告：`work/blockout_report.json`。

**初步差异（先只列可能是真错的；范围定义不同的另列）**

| 项 | 差异 | 判断 |
|---|---|---|
| 西墙 | 清单 x=-2.10，当前 `seams.WEST_WALL_X=-2.177`，草模偏东 7.7cm | 清单是旧值，应改清单 |
| 衣柜 | 宽/深差 3.8 / 14.2cm，中心差 7.5 / 6.3cm | 可能真错，优先看 |
| 婴儿车 | y 中心差 12.4cm，高差 5cm | 可能真错，优先看 |
| 门厅门 | 宽差 34cm、高差 17cm | 清单旧值，优先看 |
| 泡沫垫 | x 中心差 1.64m | 清单与模型不是同一块/范围，先确认对象 |

**不算错的（范围定义不同）**：地板/南墙（清单写全宽，模型按楼梯间分段）、书桌（清单只写台面以上）、
吊灯（清单单个，模型含多个）。

**下一步**：按 8 机位图逐项确认；先修差异最大的 3 个（衣柜、婴儿车、门厅门），改的是 bbox/清单，
不动 `parts/`。

## 8. 证据与重跑

- 对位三联图（参考+边 / 模型+边 / 黄色≤1px）：
  `reviews/evidence/alignment/align_sheet_1_structures.jpg`（楼梯、北门、南桌、南书架）
  `reviews/evidence/alignment/align_sheet_2_overviews.jpg`（西角、东窗、东南、西北）
- 参考图：`scenes/playroom/renders/ref/<pose>.png`（8 张，900×900）
- 模型图：`%TEMP%/opencode/model_align/<pose>.png`（本轮重渲，16 samples）
- 边叠加：`scenes/playroom/renders/edges/all/<pose>_edges.jpg`
- 结构证据：`scenes/playroom/reviews/evidence/structure/`
- 对位清单：`scenes/playroom/work/alignment_review.json`（本清单的数据源）

重渲模型图：
```powershell
& "D:\software\blender-5.3.0-windows-x64\blender.exe" -b scenes/playroom/scene.blend --python tools/blender_cam_render.py -- --cameras scenes/playroom/work/poses.json --out-dir "$env:TEMP\opencode\model_align" --samples 16
```
