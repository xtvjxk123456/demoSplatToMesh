# Splat-to-Model：Phase 2 半自动管线（opencode skills 版）

> 环境：本项目唯一解释器 `S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"`；
> 文中每个 `"$S2M310"` 都指它。禁止跨环境执行代码（AGENTS.md §3）。


> 起因：`hinderling/splat-to-model` 提供的是「方法论 + 5 个零散工具」，没有 agent 编排、没有示例 part、没有匹配机位渲染器。本计划把它补成一条以文件契约为骨架、多个 opencode skill 分工协作的半自动管线。

---

## 0. 范围

**做**：从「已有 3DGS 三件套（`splat.ply` / `points.ply` / `transforms.json`）」到「可在 Cycles 渲染、可动画、无穿模的 `scene.blend`」，以及之后的动画与交付。

**不做**：
- Phase 1 全部内容（采集、COLMAP 闭环 BA、3DGS 训练）。管线只吃 `data/` 目录，Phase 1 视为外部前置。
- 生成式自动建模（不训练模型、不调用图生 3D）。建模仍是人/LLM 在环。
- Web UI、多用户协作、云端调度。

**成功标准**：给定一个真实房间场景，能按阶段推进，每阶段有可机检的闸门；中断后能从 `state.json` 恢复；同一场景重跑结果可复现。

---

## 1. 环境事实与限制（已实测）

| 项 | 实测值 | 影响 |
|---|---|---|
| Blender | 5.2.2 LTS，build 2026-09-15，`C:\software\blender-5.2.2-windows-x64\blender.exe` | **< 5.3，无原生 3DGS `.ply` 导入** |
| Blender 内置 Python | 3.13.13，numpy 2.3.4 | 所有 `bpy` 脚本在此运行，不要再往这里装第三方包 |
| 系统 Python | numpy 2.4.6 | **缺 scipy、缺 Pillow**，`edge_compare.py` 会直接 ImportError |
| 工作目录 | `C:\code\splat_to_model`（空） | 全新搭建，无历史包袱 |

> 本表是 2026-12-03 立项时的 C 盘快照。本仓当前机（D 盘，RTX 5060）**只有一个环境**
> conda `s2m310`；「系统 Python」一行已失效，见 `AGENTS.md` §3 与 `docs/ENV_NOTES.md` §2。

### 1.1 Blender 5.2 没有 3DGS 导入，怎么办

先明确一点：**管线的自动化路径根本不加载 `splat.ply`**。`assemble_scene.py` / `bvh_audit.py` / `edge_compare.py` 都不碰它；`scene_config.json` 里的 `splat_preview` 块是可选的。

所以采用「降级但不阻塞」策略：

1. **参考图 = 原始拍摄照片**，不是重渲的 splat。照片与该帧位姿天然对齐，质量最高，也正好是 `edge_compare` 需要的 reference 侧。
2. **量化看几何**用 `ply_tomography.py`（点云切片/stats），不依赖 3D 渲染。
3. **肉眼看 splat** 移到 Blender 外的查看器（SuperSplat / antimatter15 的 web viewer / Brush 自带 viewer），需要并排看时把截图贴进评审材料。
4. 可选：后续找到与 5.2 兼容的第三方 3DGS 导入插件再补回 Blender 内并排查看。**不作为关键路径**，失败也不影响交付。
5. 如果哪天能拿到 5.3+ 离线包，只需恢复 `splat_preview` 与并排对照，其余不变。

> 这条要写进 `DEPLOY_NOTES.md` 式的说明里：**「Blender ≥5.3」不是本管线的硬要求，只是原始仓库的并排查看要求。**

### 1.2 依赖安装（M0 一次性，已落地）

**本项目只有一个 Python 环境：conda `s2m310`（Python 3.10）。禁止跨环境执行代码**
（2026-12-06 定；原因与踩坑详见 `docs/ENV_NOTES.md` §2）。**用脚本初始化，不手工敲命令**：

```bash
S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"
"$S2M310" tools/bootstrap_env.py                   # 在线：缺什么补什么（幂等）
"$S2M310" tools/bootstrap_env.py --check-only       # 只体检（退出码 0 才算可用）
"$S2M310" tools/bootstrap_env.py --wheels D:\wheels   # 离线：只从本地 wheel 目录装
```

脚本做的事：
- 自检/创建 conda `s2m310`（Python 3.10），按 `requirements.txt` 装依赖：
  numpy / scipy / pillow / numba / torch 2.7.1+cu128 / torchvision 0.22.1+cu128 /
  ultralytics / opencv-python（渲染、分割、测量、闸门同一个解释器）
- gsplat 1.5.3 不通过 pip 安装（Windows 无 cp310+cu128 wheel），按 ENV_NOTES §2.1 源码编译；
  脚本会打印可复现的 vcvars64 批处理
- 结束时真跑一次 CUDA kernel 并检查 `torchvision.ops.nms`（`is_available()` 可能是假阳性）
- 已废弃的 `.venv` / 系统 Python / conda `py310` 不再参与执行

Blender 侧不装包，只用 `bpy` + `mathutils` + 内置 numpy。

> 离线交付形态的结论：**不需要人工准备 conda pack**。bootstrap 支持 `--wheels` 模式，
> 交付清单里带上 wheels 目录即可；`skill` 负责调用它。

### 1.3 渲染路线（已定稿，替代原计划的「自己写光栅化」）

参考图属于「必须有、且必须可信」的一环，路线选择经过实测排除：

| 候选 | 实测结果 | 结论 |
|---|---|---|
| Blender 原生导入 | 5.2 无此能力；PLY 导入返回 `FINISHED` 却得到 0 面空壳 | 不可用 |
| Brush 自带渲染 | CLI 源码写死「only training is supported」 | 不可用 |
| gsplat PyPI 包 | 源码包，运行时需 nvcc，本机没有 | 不可用 |
| **gsplat 预编译 wheel + Python 3.10 环境** | 渲出真实场景，149 万高斯/900px 约 5 秒 | **主路线** |
| 自研 numba 光栅化 | 可用，但需自己保证 EWA/排序/近裁剪正确 | **降级兜底**（无 GPU 环境） |

**双渲染器一致性已验证**：同一 `(eye, target, fov, res)` 下，gsplat 渲染与 Blender 八面体代理渲染的构图、遮挡、色块位置一致 —— 这是 `edge_compare` 能成立的前提，已通过。

---

## 2. 设计原则

1. **文件即接口**。skill 之间不通过对话上下文传递状态，只通过磁盘产物。任何一步都可以单独重跑。
2. **确定性的事写工具，需判断的事才写 skill**。工具可回归测试，判断不可。凡是能用数值判定的，一律下沉到 `tools/`。
3. **builder 与 reviewer 必须不同上下文**。这是原仓库最硬的经验：刚建完的 agent 会护自己的假设。实现上用两个 opencode agent（reviewer 禁止写），而不是靠提示词自律。
4. **并行单位 = 一个 part 文件 = 一个 Blender collection = 一个 owner**。`ownership.json` 是这个三元组的唯一权威，所有「无主物体/穿模/修复分派」都靠它定位责任人。
5. **闸门必须机检**。每阶段结束由 `gate_check.py` 读 json 判 pass/fail，人只负责审「为什么没过」，不负责「过没过」。

---

## 3. 目录结构

```text
splat_to_model/
├── opencode.json                     # agents（builder / reviewer）+ permissions + skills 源
├── .gitignore                        # 场景数据/渲染出库，代码与契约入库
├── .gitattributes                    # 统一 LF + 图片二进制标记
├── .opencode/
│   └── skills/                       # 8 个 skill，每个一个目录 + SKILL.md
│       ├── s2m-run/
│       ├── s2m-intake/
│       ├── s2m-survey/
│       ├── s2m-refviews/
│       ├── s2m-partition/
│       ├── s2m-build/
│       ├── s2m-review/
│       └── s2m-assemble/
├── template/                         # 从上游仓库抄入（含修补）
│   ├── scene_helpers.py
│   ├── assemble_scene.py             # 补：--only / try-except / 失败报告
│   ├── edge_compare.py               # 补：batch 模式
│   ├── bvh_audit.py                  # 补：--json / owner / 同 collection 开关
│   └── ply_tomography.py
├── tools/                            # 新写
│   ├── matchcam_render.py            # 最大缺口：位姿 → 相机 → 渲图
│   ├── calib_verify.py               # 投影回归：验证相机内外参 < 1px
│   ├── refview_pick.py               # 按物体挑最佳参考帧
│   ├── batch_edge_compare.py         # 多机位循环 + 最差排名表
│   ├── seam_check.py                 # 缝线偏差（Blender 内）
│   ├── slab_overlay.py               # inventory bbox 叠到点云切片上查漏
│   ├── gate_check.py                 # 读 findings/metrics 判闸门
│   └── metrics_log.py                # 追加 metrics.jsonl
├── scenes/
│   └── <scene>/
│       ├── scene_config.json
│       ├── data/                     # splat.ply / points.ply / transforms.json / 原图
│       ├── parts/                    # 一区一 .py + seams.py + materials.py + _outline.md
│       ├── ref_views/                # index.json + <object_id>/<pose_id>.jpg
│       ├── work/                     # calibration / inventory / partition / ownership / poses / state / metrics.jsonl
│       ├── reviews/                  # audit_<lens>.json
│       └── renders/                  # survey / parts / assembly / converge / anim
└── docs/
    ├── PLAN.md                       # 本计划的仓库内权威副本
    └── ENV_NOTES.md                  # Blender 5.2 限制、依赖、已知差异
```

**入库边界**：`template/`、`tools/`、`.opencode/`、`docs/`、`opencode.json`，以及每个场景的 `scene_config.json`、`parts/`、`work/*.json`、`reviews/`（含证据小图）入库；`data/`、`renders/` 原始大图、`*.blend`、`*.ply` 出库。详见 §11。

---

## 4. 数据契约（所有 skill 都读写这些）

### 4.1 `scene_config.json`（沿用上游，扩展两处）

```json
{
  "scene_name": "my_room",
  "paths": {
    "splat_ply": "scenes/my_room/data/splat.ply",
    "sparse_points_ply": "scenes/my_room/data/points.ply",
    "transforms_json": "scenes/my_room/data/transforms.json",
    "parts_dir": "scenes/my_room/parts",
    "textures_dir": "scenes/my_room/textures",
    "output_blend": "scenes/my_room/scene.blend",
    "renders_dir": "scenes/my_room/renders"
  },
  "coordinate_system": {
    "ply_up_axis": "Y",
    "room_yaw_deg": 0.0,
    "support_datums_z": { "floor": 0.0, "ceiling": 2.6 },
    "zone_frames": { "room": { "origin": [0,0,0], "yaw_deg": 0, "roll_deg": 0, "pitch_deg": 0 } },
    "world_from_transforms": [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
  },
  "render": { "engine": "CYCLES", "device": "AUTO", "samples_preview": 16, "samples_hero": 64,
              "resolution": [1080,1080], "bounces": {}, "color_management": {"view_transform": "AgX"} }
}
```

新增 `coordinate_system.world_from_transforms`：`transforms.json` 的世界坐标系 → Blender Z-up 世界 的 4×4。这是匹配机位正确性的根。

### 4.2 `work/calibration.json`

```json
{ "metric_scale_ok": true, "room_extent_m": [5.2, 3.8, 2.6],
  "floor_z": 0.012, "ceiling_z": 2.604, "room_yaw_deg": -0.7,
  "world_from_transforms": [[...]], "verified_at": "..." }
```

### 4.3 `work/inventory.json`

```json
{
  "zones": [{ "id": "main_desk", "support": { "type": "plane", "z": 0.75 } }],
  "objects": [{
    "id": "desk.monitor", "zone": "main_desk", "support": "desk_top",
    "bbox_m": [0.92, 0.41, 0.75, 1.48, 0.47, 1.19],
    "confidence": "high", "ref_poses": ["00012","00015"],
    "artefact_of": null, "notes": "底座有走线孔"
  }],
  "artefacts": [{ "id": "a.shadow1", "kind": "shadow", "zone": "room", "notes": "桌面投影，勿建模" }]
}
```

`kind ∈ {shadow, reflection, floater, unknown}`。**伪影必须显式登记**，否则后续 agent 会照着光影造几何。

### 4.4 `work/partition.json` + `work/ownership.json`

```json
// partition.json
{ "parts": [{ "id": "desk_area", "file": "parts/desk_area.py", "collection": "desk_area",
              "zone_frame": "main_desk", "objects": ["desk.monitor","desk.lamp"] }] }

// ownership.json —— 审计与修复分派的唯一权威
{ "owners": { "desk_area": ["Desk_Monitor_Shell","Desk_Monitor_Stand","Desk_Lamp"] },
  "unowned_policy": "block",
  "seams": [{ "id": "s.desk_to_wall", "parts": ["desk_area","wall_back"],
              "plane": { "point": [0,0,0.75], "normal": [0,1,0] }, "tol_mm": 2 }] }
```

### 4.5 `reviews/audit_<lens>.json`（统一 findings）

```json
{ "lens": "geometry", "generated_at": "...",
  "findings": [{
    "id": "f.geo.001", "severity": "block", "owner_part": "desk_area",
    "summary": "显示器后壳与墙上搁板相交",
    "evidence": ["renders/assembly/pose_00012.png","renders/converge/w2/pose_00012.png"],
    "metric": { "overlap_faces": 42 }, "fix_hint": "后壳 y+ 方向收 15mm 或搁板抬高 20mm"
  }] }
```

`severity ∈ {block, flag, note}`。**evidence 必填**——没有图的 finding 一律降级为 note，防止 reviewer 凭空发挥。

### 4.6 `work/state.json`（断点续跑）

```json
{ "scene": "my_room", "stage": "E", "wave": 2,
  "last_gate": { "name": "assemble", "pass": true, "metrics": { "load_failures": 0 } },
  "pending": { "block": 0, "flag": 11 }, "updated_at": "..." }
```

### 4.7 `work/poses.json`（固定机位集）

```json
{ "poses": [ { "id": "00012", "role": "hero", "objects": ["desk.monitor"] },
             { "id": "00040", "role": "check", "objects": ["*"] } ] }
```

**同一机位集贯穿所有迭代**——这是「收敛」可比的前提。

---

## 5. Phase 2 阶段规格

每个阶段：目的 / 输入 / 步骤 / 产出 / 闸门 / 自动化比例 / 对应 skill。

### P2-A 入场与标定 — `s2m-intake`

- **输入**：**只有一份 3DGS `.ply`**（项目硬约束：无 `transforms.json`、无原图、无 COLMAP 稀疏点云）
- **步骤**
  1. 校验文件确实是 3DGS 语义（`x/y/z`、`scale_*`、`opacity`、`rot_*`、`f_dc_*`），缺任一直接 fail；
     记录点数、SH 阶数、SH 系数排布。
  2. `ply_tomography.py stats` → 上轴、点数、XYZ 的 p01/p50/p99。
  3. 米制校验：用 p01/p99 反推净尺寸，与标准参照（门高 ~2.0m、桌面 0.75m）或实测比对，误差 >5% 直接 fail（整体缩放错是头号坑）。
  4. **定上方向**：`tools/detect_scale.py` 用迭代 RANSAC 找主导平面，把法向旋到 +Z（任意旋转，
     不是轴交换——实测地面法向与坐标轴差 22.9°）。判不准时工具**必须失败**，由人用
     `splat_preview.py --ortho-views` 出的三视图确认后，用 `--up-vector x,y,z` 指定。
  5. 定 `floor_z`（地面平面位置）、`ceiling_z`、`room_yaw_deg`（俯视切片拟合墙线）。
  6. 尺度：先量地面→天花的单位高度，再给 `2.4/2.6/2.8/3.0m` 对应的缩放候选，**人工选定**后回填。
     若天花未重建（实测 7k iteration 的 ply 只有 1 个平面），改用 footprint 宽度或已知物体尺寸作锚点，
     并如实记录"尺度来源+不确定度"。
  7. **没有** `transforms.json` 可解析：纯 ply 场景下 `world_from_transforms` 退化为
     `calibration.up.rotation`（ply 世界系 → 米制 Z-up）。
  8. 写 `scene_config.json` + `calibration.json`。
- **产物**：`scene_config.json`、`work/calibration.json`
- **闸门**：尺寸误差 <5%；`floor_z` 与主导平面吻合；旋转矩阵正交且 det=+1；尺度来源已注明
- **自动化**：90%（上方向与尺度锚点需人确认一次）
- **skill**：`s2m-intake`

### P2-A2 对齐校正（人工可介入的一等步骤）— `s2m-align`

> 由来：实测 3DGS 模型可能是**倾斜的**，且同一份点云用不同子集做平面判定会命中不同的面
> （地面 vs 墙面）。所以"自动对齐"不能是一个不可推翻的结论，必须是「候选 + 机检 + 可人工覆盖」。

- **输入**：ply、`work/calibration.json`（草案）
- **步骤**
  1. `tools/orient_candidates.py` 生成候选朝向：迭代 RANSAC 的 top-K 平面法向 + 3 个轴对齐
     方案，去重后每个候选渲一张 **TOP + FRONT** 小图，写 `work/orientation_candidates.json`
     （候选 id → 旋转矩阵 → 来源平面 → 支持度）。
  2. **视觉自动选择**：agent 看候选图，按写死的判据挑一个——俯视图应为矩形墙围成的平面图、
     正视图墙应竖直、地面是底部一条密集带、物体应立在平面上。写入
     `calibration.up = {rotation, source:"agent-visual", confidence, reasoning,证据图}`。
  3. **几何自动兜底**：若某候选通过下面全部机检信号且唯一，可直接采用，`source:"geometry"`。
  4. **人工修正**：`tools/set_up.py --up-vector x,y,z`（或直接改 calibration.json），
     然后**只重渲三视图确认**，不重跑整条链。`source:"human"`。
- **机检闸门（必须全过，否则拒收该朝向）**
  - 至少 1 个强平面满足 `|n·up| > 0.95`（地面/天花），支持度 ≥ 5%
  - 至少 2 个强平面满足 `|n·up| < 0.2`（墙面）→ 这条能抓住"把墙当成了地面"
  - 质量重心应位于地面平面上方（抓住上下颠倒 180°）
  - 缩放后净高 ∈ [2.0, 3.5] m；footprint 短边 ≥ 0.8 × 净高
- **产物**：`work/orientation_candidates.json`、`calibration.up`（含 source 与证据）
- **闸门**：上述 4 条全过；`source` 必须明确（geometry / agent-visual / human）
- **自动化**：80%（视觉选择与人工确认各占一小部分）
- **skill**：`s2m-align`

### P2-B 测绘清点 — `s2m-survey`

- **输入**：calibration、点云
- **步骤**
  1. 按 0.1m 切 3~4 层俯视 slab（地面层 / 桌面层 / 架上层），叠成分区草图。
  2. 逐区清点 → `inventory.json`（见 4.3）。
  3. 显式登记 artefacts：阴影 / 玻璃反射 / floater。
  4. **漏检对账**：`slab_overlay.py` 把每个 object 的 `bbox_m` 投影叠到切片上，标出「有 footprint 但无归属」的区域；>5cm 的未覆盖区必须补或标 artefact。
  5. 置信度为 low 的对象，必须补近景参考帧（进 P2-C）。
- **产物**：`work/inventory.json`、`renders/survey/slab_*.png`、`renders/survey/overlay_*.png`
- **闸门**：slab 上所有 >5cm footprint 有归属或 artefact 标记；每个 object 有 `zone` 与 `support`
- **自动化**：40%（必须真看图）
- **skill**：`s2m-survey`

### P2-C 参考视图库 — `s2m-refviews`

这是整个管线的前置依赖，**优先做**，否则后续评审全靠瞎猜。

> **纯 ply 形态下的改写**：没有 `transforms.json`、没有原图，所以参考图**只能由 splat 自身渲染**。
> 「匹配机位」没有意义（无原始位姿可匹），改为**自定机位集**：机位一旦写入 `work/poses.json`
> 就冻结，后续模型渲染与 `edge_compare --batch` 必须用同一批机位。

- **输入**：`calibration.json`、`inventory.json`、`data/splat.ply`
- **步骤**
  1. 手写/生成 `work/poses.json`：覆盖每个 zone 的 1 张广角 + 1 张近景，外加 1 张俯视全景；
     每项含 `id / c2w(OpenGL) / fx,fy,cx,cy / width,height`（缺省由 fov 推导）。
  2. `splat_render_gpu.py --cameras work/poses.json --out-dir renders/ref --unit-scale <m>`：
     按米制渲参考图，coverage 过低的机位剔除并补拍。
  3. 每个 inventory object 至少要在一张参考图里可辨；不可辨的标 `needs_more_views`
     并在 P2-B 里降置信度。
  4. `edge_compare --batch`：用同一批机位比「模型渲染 vs splat 参考」，建立基线指标。
- **产物**：`work/poses.json`、`renders/ref/*.png`、`work/baseline.json`
- **闸门**：每个 object 至少 1 张可辨参考；机位集冻结后不可随手改（改了必须重跑基线）
- **自动化**：70%（机位挑选与可辨性判断要人/LLM 看图）
- **skill**：`s2m-refviews`
- **暂缓**（需要 `transforms.json` 才能成立，当前形态下不实现）：`refview_pick.py` 的挑帧打分、
  `matchcam_render.py` 的匹配相机、`calib_verify.py` 的重投影回归。

### P2-D 分区与契约 — `s2m-partition`

- **输入**：inventory、点云、slab
- **步骤**
  1. 按支撑面聚类 → `zone_frames`（origin + yaw/roll/pitch），写回 `scene_config.json`。
  2. 一区 = 一个 `parts/<zone>.py` = 一个 collection 名，写 `partition.json`。
  3. 找跨区接缝 → `parts/seams.py` 常量（如 `SEAM_DESK_TO_WALL_POINT`），双方 import。
  4. 建 `parts/materials.py` 材质登记表，避免同名不同参。
  5. 写 `ownership.json`（初版只含预期 object 名，随建模更新）。
- **产物**：`zone_frames`、`work/partition.json`、`parts/seams.py`、`parts/materials.py`、`work/ownership.json`
- **闸门**：inventory 每个 object 恰属一个 zone（无重复/无遗漏）；每个 seam 两侧 parts 都存在；`zone_frames` 矩阵可复现（同输入同输出）
- **自动化**：50%
- **skill**：`s2m-partition`

### P2-E 单件建模循环 — `s2m-build` + `s2m-review --lens part`

- **输入**：ref_views、zone_frame、seams、materials
- **每 part 一个 builder 会话，内部循环**
  1. **先做 bbox 3 视角对位**：正面/侧面/总览三张参考图，同一个 bbox 的 12 条边都贴合才进建模；
     见 `AGENTS.md §9.9`。没过不改 `parts/`。
  2. 读 ref_views → 写 `parts/_outline_<zone>.md`：真实子部件清单 + **明确丢弃的 artefacts 清单**。
  3. 写 `build(root, cfg)`，用 `make_zone_root(..., frame_name)` 挂父级。
  4. `assemble_scene.py --only <zone> --out work/preview_<zone>.blend` → 渲 2~3 个机位 → `edge_compare`。
  5. 交 reviewer（新上下文、禁写）→ `reviews/part_<zone>.json`。
  6. 改 → 重渲 → 循环。
- **产物**：`parts/<zone>.py`、`work/preview_<zone>.blend`、`renders/parts/<zone>/`、`reviews/part_<zone>.json`
- **闸门**：`median_edge_err ≤ 1.5px`、`match ≥ 85%`、`block = 0`、outline 里每个 artefact 都有「不建模」的记录
- **自动化**：30%（主要人力）
- **skill**：`s2m-build`（builder）、`s2m-review`（reviewer）

### P2-F 拼装与缝合 — `s2m-assemble`

- **步骤**
  1. `assemble_scene.py --all`：**每个模块 try/except 隔离**，失败写 `work/assemble_report.json` 并继续。
  2. 渲 8~12 个跨区全局机位。
  3. `seam_check.py`：对每个 seam，测两侧 mesh 顶点到 seam 平面的最大偏差，超 `tol_mm` 报 finding。
  4. `bvh_audit.py --json` 生成初版 geometry findings（作为 P2-G 的输入之一）。
- **产物**：`scene.blend`、`renders/assembly/*.png`、`work/assemble_report.json`
- **闸门**：load_failures = 0；seam 偏差 ≤ 2mm；跨 collection 穿模 0 处（≥8 面片）
- **自动化**：80%
- **skill**：`s2m-assemble`

### P2-G 四类审计 — `s2m-review --lens <lens>`

四路并行、全只读、各开新上下文：

| lens | 手段 | 关键指标 |
|---|---|---|
| `geometry` | `bvh_audit` + 悬空端点 + 无主物体（对 `ownership.json`）+ 悬浮物（bbox 底面距支撑面 >2cm） | overlap_faces、unowned_count、floating_count |
| `lighting` | 同机位比中性面 `R/G`、`B/G`、亮度 `p05/p50/p95`；灯具位置与 `visible_glossy` 核对 | Δ(R/G)、Δ(B/G)、Δp50 |
| `mechanical` | 活动件 pivot 轴对齐；转动后重跑 BVH 查开合干涉；端口/接口位置 | axis_err_deg、interference_faces |
| `realism` | 材质登记核对（谁没加 `add_micro_imperfection`）、缺件、缺贴纸/划痕/灰尘层 | missing_materials、missing_decals |

- **产物**：`reviews/audit_<lens>.json`
- **闸门**：`block = 0`；flag 数必须进 `metrics.jsonl` 以观察趋势
- **自动化**：60%（判读靠 LLM 看图，指标靠脚本）
- **skill**：`s2m-review`

### P2-H 修复波与收敛 — `s2m-converge`

- **步骤**
  1. 汇总全部 findings，**按 `owner_part` 分组**（保证并行修复的文件不相交）。
  2. 分派给对应 builder，附 evidence 图与 `fix_hint`（不许它自己重新诊断）。
  3. 重拼装 → 复跑对应 lens + 同机位复渲。
  4. `metrics.jsonl` 记录每轮：`match%`、`median_px`、block/flag 数、Δ色。
  5. `gate_check.py` 判定收敛：block=0 且关键指标连续 2 轮不劣化 → 停。
- **产物**：`work/metrics.jsonl`、`renders/converge/w<k>/*`
- **闸门**：block=0；连续 2 轮无劣化；最长 6 轮强制停（防止无限打磨）
- **自动化**：70%
- **skill**：`s2m-run`（分派）+ `s2m-build`

---

## 6. Phase 3 / Phase 4

### Phase 3 动画与交付

1. 相机路径：`pivot` 空物体 + 路径样条；新相机段先渲 **2 帧 sanity check**（原始 hero 机位 + 新暴露机位）再批量。
2. **bounce parity**：动画脚本的 `max/diffuse/glossy/transmission/transparent` 必须与静帧一致，否则内景变暗、透明件浑浊。
3. 交付：`scene.blend`（贴图已 pack）+ 渲染序列 + 资产清单（object → part → source ref）+ 复现说明。
4. 产物与闸门：`renders/anim/`、`work/delivery_manifest.json`；闸门 = 首/中/尾帧与静帧同机位亮度差 <3%。

### Phase 4 复用

1. 把本次 part 抽成模板；`zone_frames` / `seams` 从场景数据里剥离成可继承基类。
2. 回归：用上一个场景重跑 `gate_check` 与工具测试，确认改动没退化。
3. 闸门：旧场景测试用例全绿。

---

## 7. skill 设计（8 个）

### 7.1 形态

按 opencode 规范：`.opencode/skills/<id>/SKILL.md`，frontmatter 至少给 `description`（否则模型看不到），支持文件（`scripts/`、`references/`、`schemas/`）与 `SKILL.md` 同目录，路径相对 `SKILL.md` 解析。

```markdown
---
name: S2M Intake
description: 校验 3DGS 三件套并完成米制标定与坐标基准，产出 calibration.json
---

## 何时用
场景目录刚建好、data/ 三件套齐全时。

## 步骤
1. ...
## 闸门
- ...
## 禁止
- 不要修改 parts/ 或渲染。
```

`metadata.opencode/autoinvoke: false` 用于**不该被自动想到**的 skill（如 `s2m-run` 只由人显式调用），避免编排器被误触发。

### 7.2 清单

| id | 触发时机 | 写权限 | 产出 |
|---|---|---|---|
| `s2m-run` | 人显式调用 | 仅 `work/state.json` | 状态推进 + 分派建议 |
| `s2m-intake` | 新场景 | `scene_config`、`work/calibration` | 标定 |
| `s2m-survey` | 标定通过 | `work/inventory`、`renders/survey` | 清点 |
| `s2m-refviews` | inventory 就绪 | `ref_views/`、`work/camera_map` | 视图库 |
| `s2m-partition` | 视图库通过 | `zone_frames`、`partition`、`ownership`、`seams` | 分区契约 |
| `s2m-build` | 分区就绪（一 zone 一会话） | 自己的 `parts/<zone>.py` + `renders/parts/<zone>` | 几何 |
| `s2m-review` | 有渲染产物 | 只写 `reviews/*.json`（其余 deny） | findings |
| `s2m-assemble` | 所有 part 达闸门 | `scene.blend`、`renders/assembly` | 合并 |

### 7.3 builder / reviewer 的上下文隔离

在 `opencode.json` 的 `agents` 下定义两个 agent（具体字段以 V2 schema 为准）：

- `s2m-builder`：可写 `parts/` 与自己的渲染目录。
- `s2m-reviewer`：**拒绝 edit/write**，只能读渲染与点云、写单一 `reviews/*.json`；由 `s2m-review` skill 指定其角色。
- 二者**不复用同一个会话**：reviewer 每次从空上下文开始，只拿到证据清单与 schema。这是「新鲜眼睛」的机械保证。

### 7.4 交接契约（skill 之间只认文件）

```text
intake    → calibration.json ──┐
survey    → inventory.json ────┤
refviews  → ref_views/index.json + camera_map.json
partition → partition.json + ownership.json + seams.py + materials.py
build     → parts/*.py + renders/parts/*
assemble  → scene.blend + assemble_report.json
review    → reviews/audit_*.json
run       → state.json（唯一可变的状态指针）
```

每个 skill 开头必须做「上游产物存在性 + schema 校验」，缺失就 fail-fast 并提示该跑哪个 skill。**skill 之间绝不互相调用**。

---

## 8. 工具实现要点

### 8.1 复用并修补上游

| 文件 | 补什么 | 原因 |
|---|---|---|
| `assemble_scene.py` | `--only <zone>`、`--all`、每模块 try/except、`--report json` | P2-E 需要单区预览 blend；一个 part 崩不能拖垮全场景 |
| `bvh_audit.py` | `--json out`、finding 里带 `owner_part`、`--include-same-collection` | 直接产出 findings schema，省一层转换 |
| `edge_compare.py` | `--batch poses.json`、输出最差 top-N 表 | 单张图看不出趋势，需要排名 |
| `scene_helpers.py` | 不动（已经够用） | — |
| `ply_tomography.py` | 不动 + 加 `--json` 便于解析 | — |

### 8.2 新写工具（约 700~900 行）

| 工具 | 运行环境 | 关键点 |
|---|---|---|
| `matchcam_render.py` | Blender `-b --python` | **暂缓**：依赖 `transforms.json` 的原始位姿，纯 ply 形态用不上（见 P2-C） |
| `splat_render_gpu.py` | conda `s2m310`（torch+gsplat） | **参考图主路线**；COLMAP 相机约定；`--ply-up` 必须显式；不传 backgrounds，用 alpha 自合成 |
| `splat_render.py` | `s2m310`（numba CPU） | 无 GPU 时的兜底；含解析自检（投影/单高斯峰值/遮挡顺序） |
| `blender_cam_render.py` | Blender `-b --python` | 用同一组相机参数在 Blender 里渲代理图，做双渲染器一致性交叉验证 |
| `splat_preview.py` | Blender `-b --python` | 3DGS ply → 八面体代理 + 俯视正交图，用于粗对齐 |
| `calib_verify.py` | `s2m310` | **暂缓**：3D→2D 重投影回归需要原图对应点，纯 ply 形态无参考像素 |
| `refview_pick.py` | `s2m310` | **暂缓**：挑帧需要原图；改用自定机位集 `work/poses.json` |
| `batch_edge_compare.py` | `s2m310` | **不需要**：`template/edge_compare.py` 已内建 `--batch` |
| `seam_check.py` | Blender `-b --python` | 顶点到 seam 平面的有符号距离；分 side A/B 统计 |
| `slab_overlay.py` | `s2m310` | bbox 投影到 XY 切片，覆盖检测 |
| `gate_check.py` | `s2m310` | 阈值策略集中在 `gates.json`（一处改，全部生效） |
| `metrics_log.py` | `s2m310` | 追加 jsonl，去重 key = (wave, stage, lens, metric) |

---

## 9. 实施里程碑

| 里程碑 | 内容 | 验收 | 估时 |
|---|---|---|---|
| **M0** 骨架 | `git init -b main` + `.gitignore`/`.gitattributes`、`docs/PLAN.md` 落地、目录骨架、`opencode.json`、依赖安装、抄 5 个工具 + 3 处修补、`gate_check`/`metrics_log` 空实现、首个提交 | 仓库能干净 `git status`；`blender -b --python assemble_scene.py` 能跑通空场景；`python -c "import scipy,PIL"` 通过 | 0.5~1 天 |
| **M1** 相机（最大风险，先做） | `matchcam_render` + `calib_verify` + 一张真图对渲图的重投影回归 | 选定 pose 的 median 投影误差 <1px | 1~2 天 |
| **M2** 参考与清点 | `refview_pick`、`slab_overlay`、intake/survey 两个 skill 的正文 | 小场景跑完 A→C，所有 object 有 ≥3 参考帧 | 1~2 天 |
| **M3** 分区 + 单件闭环 | partition/ownership、`--only` 装配、batch edge compare、build/review 两个 skill | 2 个 part 各自达 `match ≥85%` 且 block=0 | 2~3 天 |
| **M4** 拼装 + 审计 + 收敛 | assemble/multi-lens review/converge、`seam_check`、闸门联调 | 全场景 block=0，指标 2 轮不劣化 | 2~3 天 |
| **M5** 封装与动画 | 8 个 SKILL.md 定稿、`s2m-run` 状态机、Phase 3 相机路径 | 从 `state.json` 恢复能跑完整轮 | 1~2 天 |

**顺序原则**：先做「能验对错」的（相机投影 → 边缘指标），再做「靠判断」的（清点、建模、审计）。反了会一直在盲区里调。

---

## 10. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| `transforms.json` 坐标系/内参搞错 | 所有对齐指标全废，且看起来「差不多」 | `calib_verify` 重投影回归，<1px 才放行；先于一切建模 |
| Blender 5.2 无 3DGS 导入 | 无法在 Blender 内并排看 | 参考图用原图 + 外部 viewer + 点云切片；写进 ENV_NOTES，不阻塞 |
| 缺 scipy/Pillow | `edge_compare` 直接崩 | M0 装好并写进 setup 脚本 |
| `edge_compare` 假边（木纹/反光/贴纸） | match% 虚高或虚低 | 阈值可调 + 只在材质干净度相近时横向比较；指标当趋势不当精度 |
| LLM 看图判断不稳 | findings 忽多忽少、爱编 | evidence 必填；无图降级 note；同一 lens 双 reviewer 交叉；schema 强校验 |
| 多 part 并发写冲突 | 合并丢改动 | 一区一文件 + `ownership.json` + 修复波按 owner 分组，文件集天然不相交 |
| 场景大导致渲染/装配过慢 | 迭代轮次被算力拖死 | `--only` 单区预览、`samples_preview=16`、只渲 `poses.json` 里的固定集 |
| 无许可证参考 | 不能直接商用搬运 | 只借鉴方法；代码自己重写（本计划的 tools 均为原创） |
| 误把 `*.ply` / `*.blend` 提交进 git | 仓库瞬间膨胀到 GB 级，且无法轻易瘦身 | `.gitignore` + `.gitattributes` 双保险；M5 加 `check_repo.py` 入库前体检 |
| 渲染证据不入库 | PR 评审只能读文字，findings 无法核实 | `reviews/evidence/*.jpg`（≤800px / <200KB）入库，与原图路径并列记录 |

---

## 11. Git 管理

### 11.1 仓库形态

- 单仓库，`git init -b main`（本机 git 2.54.0，已配置 user `w002` / `xtvjxk123456maya@163.com`；`init.defaultBranch` 未设，所以必须显式 `-b main`）。
- **trunk-based**：`main` 始终可跑；长工作走短分支，合并即删。
- 原则：**代码与契约入库，大件与渲染出库**。

> 注意：上游仓库的 `.gitignore` 把整个 `scenes/*` 忽略掉，那是「模板仓库」的做法。**对本项目是错的**——`parts/*.py`、`work/*.json`、`reviews/*.json` 才是真正产出，必须版本化。

### 11.2 `.gitignore`

```gitignore
# 大件二进制
*.ply
*.blend
*.blend1
*.mp4
*.mov
*.mkv
*.exr
*.npz

# 场景：只忽略数据与产物，保留代码与契约
scenes/*/data/
scenes/*/renders/
scenes/*/ref_views/*.jpg
scenes/*/work/preview_*.blend
scenes/*/work/state.json        # 机器状态指针，频繁变动，不入库

# Python
__pycache__/
*.pyc
*.pyo
.venv/
*.log

# OS
.DS_Store
```

保留入库的场景内容：`scene_config.json`、`parts/*.py`、`parts/seams.py`、`parts/materials.py`、`work/calibration.json`、`work/inventory.json`、`work/partition.json`、`work/ownership.json`、`work/poses.json`、`work/camera_map.json`、`work/assets.lock.json`、`work/metrics.jsonl`、`ref_views/index.json`、`reviews/*.json`、`reviews/evidence/*.jpg`。

空目录用 `.gitkeep` 占位：`scenes/<name>/{parts,work,reviews}`、`docs/`。

### 11.3 `.gitattributes`

```gitattributes
* text=auto eol=lf
*.py  text eol=lf
*.md  text eol=lf
*.json text eol=lf
*.png binary
*.jpg binary
```

Windows 上统一 LF，避免 Blender 脚本因 CRLF 产生的 diff 噪音。

### 11.4 不用 Git LFS

大件全部不入库，所以**不需要 LFS**。取而代之：`work/assets.lock.json` 记录外部资产的指纹与来源：

```json
{ "assets": [{ "path": "scenes/my_room/data/splat.ply", "bytes": 1832451200,
               "sha256": "…", "produced_by": "brush 0.3 / train run 2026-12-01",
               "source_images": "capture_2026-11-28 (4123 frames)" }] }
```

这样换机、重跑、追溯都能对上，仓库也不被撑爆。若将来确实要版本化 splat，再单独引入 LFS（`git lfs track "*.ply"`），不改其他约定。

### 11.5 分支与标签

| 用途 | 命名 | 生命周期 |
|---|---|---|
| 主干 | `main` | 常驻，随时能跑 M0 |
| 里程碑 | `m1-matchcam`、`m3-part-loop` | 完成且闸门绿 → squash 合并，打 tag `m1` |
| 单场景 | `scene/<name>` | 场景收尾后合并 |
| 修复波 | `wave/<k>` | 收敛后合并 |

每次闸门通过打一个 tag：`gate-<stage>`（如 `gate-refviews`、`gate-audit-w2`）。标签是「这版通过了什么检查」的可追溯锚点，比 commit message 可靠。

### 11.6 提交粒度与信息

Conventional Commits，scope 用阶段 id：

```text
chore(repo): init with gitignore + gitattributes
feat(tools): matchcam_render + calib_verify, projection median 0.4px
fix(assemble): isolate per-module failures, add --only filter
feat(skills): s2m-refviews with pick-score constraints
docs(plan): sync docs/PLAN.md from working draft
```

- 一个提交只做一件事；**工具修补与 skill 正文分开提**。
- 提交前跑 `"$S2M310" tools/gate_check.py --stage <stage>`（M4 起），闸门不过不提交。
- 禁止提交 `*.ply` / `*.blend`；`.gitattributes` + `.gitignore` 双保险还不够，M5 加 `tools/check_repo.py` 做入库前体检（>5MB 拒、大件拒、`work/*.json` schema 校验）。

### 11.7 让证据可评审

findings 引用 `renders/...png`，但 renders 不入库 → PR 里看不到图，评审退化成读文字。折中：

- reviewer 出 finding 时，同时写 `reviews/evidence/<finding_id>.jpg`：**长边 800px、<200KB**，此目录入库。
- `findings[].evidence` 同时记录两个路径：本地原图（大）+ 入库小图。
- 这样每个 block finding 在 git 历史里都有可点开的证据，代价是每个几百 KB。

### 11.8 计划文本同步

`docs/PLAN.md` 作为仓库内权威版本，plan 目录那份视为草稿。执行的第一步就是把它复制进仓库并纳入首个提交——否则「计划在仓库外」，git 管理就断了一环。

---

## 12. 当前进度

| 阶段 | 状态 | 说明 |
|---|---|---|
| git 仓库 | ✅ 完成 | `git init -b main`，首个提交 `9ae7ecd` |
| `.gitignore` / `.gitattributes` | ✅ 完成 | 入库边界已用 `git check-ignore` 实测 |
| `docs/PLAN.md` | ✅ 完成 | 仓库内权威版本 |
| `docs/ENV_NOTES.md` | ✅ 完成 | Blender 5.2 限制、双环境、gsplat 坑、ply 约定 |
| `AGENTS.md` | ✅ 完成 | 硬约束与已确立决定，供后续会话直接读 |
| 渲染链路（M1 前置） | ✅ 完成 | gsplat 出图 + 双渲染器构图一致性已验证 |
| `tools/` | 🟡 部分 | ply_io / preview / render_gpu / render_cpu / blender_cam_render / detect_scale / bootstrap_env；缺 refview、gate、metrics、matchcam |
| P2-A 标定 | 🟡 部分 | 上方向（任意旋转）与尺度候选已实现；夹具天花板缺失，尺度仍待人工锚点 |
| 目录骨架 | ⬜ 未开始 | `template/`、`.opencode/skills/`、`scenes/<name>/…` |
| 上游 5 工具抄入 + 修补 | ⬜ 未开始 | assemble/bvh/edge_compare/ply_tomography/scene_helpers |
| `opencode.json` + 8 个 skill | ⬜ 未开始 | 依赖前两项 |
| M2 参考与清点 | ⬜ 未开始 | refview_pick、slab_overlay |
| M3–M5 | ⬜ 未开始 | 见 §9 |

---

## 13. 待确认

1. **目标场景**是什么（室内工位 / 展厅 / 单件产品）？这决定 inventory 粒度与 zone 数量，也决定 `match ≥85%` 这类阈值是否合理。
2. `s2m-build` 是否要一次开多个 zone 并行？我建议**先串行 2 个 zone 验证闭环**，再开并行，否则问题会互相掩盖。
3. 是否需要 `s2m-run` 真做成自动调度（读 state 自动派下一 skill），还是保持「人按阶段点名」？后者更稳，前者更像管线。

默认按 1=未知先做通用骨架、2=先串行、3=人点名、后期再自动化推进。
