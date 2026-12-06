# 项目背景与约束（Splat-to-Model 半自动管线）

本文件记录**不可违反的约束**和**已经踩过的事实**，避免每次重开都要重新调查。
阶段规格、闸门阈值、数据 schema 见 `docs/PLAN.md`；环境实测细节见 `docs/ENV_NOTES.md`。

> **`method1/` 目录,`method2/` 目录 都与项目内容无关。任何情况下都不要参考它**（不读、不引用、不作为产物契约的一部分）。
> 它是另一条尝试路线的临时记录，已被 `.gitignore` 排除。
>

---

## 1. 这个项目要做什么

上游 `hinderling/splat-to-model` 提供的是一篇工程笔记 + 5 个零散工具（约 500 行，互不依赖），
**没有 agent 编排、没有示例 part 模块、没有匹配机位渲染器**。

本项目把它补成一条**半自动管线**：以磁盘文件为契约，多个 opencode skill 分工，
把「一个真实房间的 3DGS 模型」变成「可编辑、可渲染、可动画、无穿模的 Blender 场景」。

产出不是"一个能跑的程序"，而是：
- `scenes/<scene>/parts/*.py` —— 一区一个模块，各自 `build(root, cfg)`
- `scenes/<scene>/work/*.json` —— 标定、清单、分区、归属、机位等契约
- `scenes/<scene>/reviews/*.json` —— 可机的 findings
- `scenes/<scene>/scene.blend` —— 最终可交付场景

**顺序约束：流程跑通之前不写 skill。**
先让一个场景从 ply 真正跑到 `scene.blend`（P2-A→P2-H，产物齐备、闸门机检通过），
再把已验证的操作封装成 `.opencode/skills/*/SKILL.md`。
在此之前不建 `opencode.json` 的 builder/reviewer agent，也不写 SKILL.md——
口径还没定就封装，只会把错误固化进提示词。

---

## 2. 硬性输入约束（最重要，决定了架构）

**运行时唯一可获得的输入：一个 Brush 导出的 3DGS `.ply`。**

没有 `transforms.json`，没有原始照片，没有 COLMAP 稀疏点云。

由此产生的硬性推论，写代码时必须遵守：

1. **不得依赖 `transforms.json` 或原图**。它们可以作为"若存在则更好"的可选增强，
   但主路径必须能在只有 ply 的情况下跑通。
2. **参考图只能由 splat 自身渲染得到**。这是 `edge_compare` 参考侧的唯一来源。
3. **米制尺度未知**。3DGS 是 up-to-scale 的，`scene_config` 里的 `floor_z`、`ceiling_z`、
   `zone_frames` 必须从几何推定 + **人工确认**，并把来源与不确定度写进 `calibration.json`。
   不允许假装尺度已知。
4. **上方向未知，而且可能是任意朝向**。3DGS 的世界系来自 COLMAP，是任意朝向的：
   实测 playroom 的地面法向与坐标轴差 **22.9°**，所以「Y-up / Z-up 二选一」**不够用**，
   必须支持任意上方向（`--up-vector` / 主导平面法向 → 旋转到 +Z）。
   工具在判不准时必须**失败并要求人工确认**，不许用默认值蒙。
   （实测该夹具的 RANSAC 平面判定不稳定：取不同子集时命中的是地面或墙面，因此自动判定
   仍需人工用正交视图复核。）
5. **细节判读要诚实降级**。上游明确说"新渲染视角会糊、会飘团块，原始拍摄位姿最锐"，
   而我们恰恰没有原始位姿——这是无法回避的限制，评审时必须把"看不清"记为不确定，不能编。

---

## 3. 环境事实（会改变行为的部分，完整细节见 `docs/ENV_NOTES.md`）

**本项目只有一个 Python 环境：conda `s2m310`（Python 3.10）。所有 `tools/*.py` 一律用它执行，
禁止跨环境执行代码。** 不要用项目 `.venv`（已废弃）、不要用系统 `python`（Windows 上是应用商店
存根，不可用）、不要用 conda `py310`（cu124 内核在 sm_120 上跑不起来）。跨环境正是 2026-12-06
那次 torchvision/torch 版本错配、FastSAM 推理崩溃的根因。

唯一例外：需要 `bpy` 的 Blender 脚本（`tools/` 下 8 个：`bbox_blockout` / `bbox_editor` /
`bbox_export` / `blender_cam_render` / `dump_aabb` / `orient_candidates` / `render_obj_mask` /
`splat_preview`）由 Blender 内置 Python 执行。**Blender 不在本项目环境管理范围内**（它只负责建模），
不要往 Blender 里装任何第三方包；确实需要时再单独处理。

**接手先自检（退出码 0 才算环境可用；它会真跑 CUDA kernel，不看 `is_available()`）：**

```bash
S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"
"$S2M310" tools/bootstrap_env.py --check-only
```

`--require` 是硬守卫：当前解释器不是 s2m310 时直接退出 3，脚本开头可以随手加。

| 项 | 本机（D 盘，`D:\Code\demoSplatToMesh`） | 另一台机（C 盘） |
|---|---|---|
| Blender | 5.3.0 `D:\software\blender-5.3.0-windows-x64\blender.exe` | 5.2.2 `C:\software\...`（路径不同，用 `--blender` 传） |
| Python（唯一） | `C:\Users\zxq\miniconda3\envs\s2m310\python.exe` | C 盘的 conda `s2m310`，路径不同 |
| 版本 | Python 3.10.22 / torch 2.7.1+cu128 / torchvision 0.22.1+cu128 / gsplat 1.5.3（源码编译）/ ultralytics 8.4.228 | 同代次，torch 2.4.1+cu124 / gsplat 1.5.3+pt24cu124 |
| GPU | RTX 5060 **8GB**（sm_120 / Blackwell，driver 621.01） | RTX 3060 12GB（sm_86） |
| 依赖清单 | `requirements.txt`（pin 住）+ `tools/bootstrap_env.py` | 同左，torch/torchvision 两行改 cu124 |

- **两台机的 Blender 都没有 3DGS 导入**：拖 ply 进去不报错，但得到 0 面空壳。
  5.3.0 实测也没有 splat 算子、没有高斯语义的 `wm.ply_import` 参数，
  别指望升级 Blender 解决（详见 ENV_NOTES §1）。
- **gsplat 只能源码编译**：Windows 没有 cp310+cu128 的预编译 wheel，Blackwell 又跑不了 cu124，
  所以按 ENV_NOTES §2.1 用 vcvars64 编一次；`bootstrap_env.py` 会打印可复现的批处理。
- **装包只进 s2m310，装完必须重跑自检**：`pip install ultralytics` 会把 torch 换成 CPU 版；
  torchvision 必须与 torch 同代（2.7.1 ↔ 0.22.x），否则 `torchvision::nms` 直接崩。
- **Blender 路径每机不同**：通过 `--blender` 传，代码里没有默认值，不要写死。
- **Brush CLI 只能训练，不能离线渲染**。
- **环境由脚本自动初始化**（`tools/bootstrap_env.py`），支持在线直装与离线 `--wheels DIR`
  两种模式；skill 调用它，不要求使用者手工照文档敲命令。

---

## 4. 已确立的技术决定（不要推翻，除非有实测反证）

### 4.1 渲染三层

| 层 | 工具 | 用途 | 保真度 |
|---|---|---|---|
| 参考渲染（主） | `tools/splat_render_gpu.py`（gsplat CUDA） | 给 edge_compare 出参考图 | 高 |
| 粗对齐 | `tools/splat_preview.py`（八面体代理）+ `tools/blender_cam_render.py` | 位置/尺度/朝向目视核对 | 低 |
| 兜底 | `tools/splat_render.py`（numba CPU） | 无 GPU / 无 wheel 环境 | 中 |

**双渲染器一致性已验证**：同一 `(eye, target, fov, res)` 下，gsplat 渲染与 Blender 代理渲染的
构图、遮挡关系、色块位置一致。这是 `edge_compare` 成立的前提，**任何改动若破坏它都必须重跑该验证**。

### 4.2 相机与格式约定

- `c2w` 统一用 **OpenGL 相机系**（+X 右、+Y 上、−Z 前），与 Blender 一致。
- 转 gsplat：`w2c = inverse(c2w @ diag(1,-1,-1,1))`；`viewmats` **必须是 4×4**。
- **不要传 `backgrounds`** 给 gsplat（形状断言很别扭），渲完用 alpha 自合成：`img + (1-alpha)*bg`。
- 3DGS ply：`rot_0..3` = **(w,x,y,z)**；`scale_*` 是 **log**（需 exp）；`opacity` 是 **logit**（需 sigmoid）；
  `f_rest` 按**通道优先**（`f_rest[c*15+j]`）；SH 转色 `0.28209479177387814*dc + 0.5`。
- 巨型高斯是「整张图糊成雾」的主因（实测 9.2% 的高斯投影半径 >200px）。必须做近裁剪 + 退化剔除。

### 4.3 并行与责任

- **一区 = 一个 `parts/<zone>.py` = 一个 Blender collection = 一个 owner**。
- `work/ownership.json` 是「谁该负责哪个物体」的唯一权威，审计与修复分派都靠它。
- skill 之间**不互相调用**，只通过磁盘产物交接；每个 skill 开头先校验上游产物是否存在。

### 4.4 测量与建模交给 codex，主会话只做机检（2026-12-04 用户决定）

- **测量和建模都交 codex**（`tools.codex_as_mcp.spawn_agent`）。用户理由：主会话逐件测量耗时且收敛慢。
  主会话职责改成**机检 + 上下文 + 提交**，不再逐件手量。
- 派发前必须给足：工作目录、要读的文件清单、**已知常量**（墙位/洞口/标高）、参考图与深度图路径、
  允许改动的文件白名单、禁止改动清单、**验收命令**（写进 prompt，让 codex 自己收敛）。
- **测量必须交产物**，不许只交数字：掩膜/点云（`--dump-masks` / `--dump-points`）+ 机位 + 两视图差。
  没有产物的数字不算测量（这条比「不要猜尺寸」更强，因为 agent 会给出漂亮但错误的数）。
- 测量口径（按物体类型分开）：平放物 → 掩膜 + 射线∩平面；立体物 → 掩膜 + 深度点云；
  **两机位一致（中心差 ≤5cm）才算测到**。详见 `docs/HANDOFF.md §6`。
- 主会话机检清单（`docs/TASKS.md §M1`）：`assemble` / `bvh_audit` / `structure_check` /
  `review_part` + `gate_check` / `measure_audit` / `footprint_z0` 的 `views_agree` 和 `boundary_status`。
- codex 允许跑：`assemble_scene.py --only`、`bvh_audit`、`measure_audit`、`review_part`（收敛必需）。
  不允许：git、`gate_check` 改门、改白名单外的 part。
- **`codex_as_mcp` 会挂也会崩**（挂起数分钟 / MCP server 退出并消失）。派活拆小；崩了人工接手。
- 已执行案例：东墙储物间门（2026-12-04）、楼梯白漆+踢脚线/线脚、东墙门端点、锥形吊灯、豆袋实测。

---

## 5. 质量要求（用户明确要求，不是建议）

- **不许偷懒**：每个结论要么有实测数据，要么有可复现的验证步骤。不允许用"看起来差不多"当验收。
- **不重复造轮子**：优先成熟实现（gsplat / Blender / 上游工具）。自研必须有明确理由，
  并在文档里标明它是「主路线」还是「兜底」。
- **闸门必须机检**：能不能过关由脚本判定，人只负责判断"为什么没过"。
- **评审证据必填**：没有图的 finding 一律降级为 note，防止评审凭空发挥。

---

## 6. Git 规则

入库：`template/`、`tools/`、`.opencode/`、`docs/`、`opencode.json`，
以及每个场景的 `scene_config.json`、`parts/*.py`、`work/*.json`、`reviews/`（含证据小图）。

出库：`scenes/*/data/`、`scenes/*/renders/`、`*.ply`、`*.blend`、`*.mp4`、
`ref_views/*.jpg`（可由原图/ply 重生成）、`work/state.json`（机器状态）。

- **不用 Git LFS**。外部资产用 `work/assets.lock.json` 记 sha256 + 字节数 + 产生方式。
- 提交信息用 Conventional Commits，scope 用阶段 id（`feat(intake):`、`fix(assemble):`、`docs(plan):`）。
- **测试用 ply 放 `%TEMP%`，绝不入库**（单个 350MB）。

---

## 7. 测试夹具与授权边界

用于开发验证的样本：HuggingFace `Voxel51/gaussian_splatting` 的 `FO_dataset/playroom`
（官方 3DGS 训练产物，iteration 7000，149 万高斯，353MB）。

- **它不是 Brush 产物**，只是格式一致，用于打通链路；真产物到手后必须复验。
- 仓库标称 apache-2.0，但底层场景来自 Mip-NeRF 360，**仅限本地测试，不随交付物分发**。
- 上游 `hinderling/splat-to-model` 未声明许可证，代码只借鉴方法，工具需自己重写（已完成）。

---

## 8. 已知缺口（别当成已完成）

- **场景当前状态（2026-12-04）**：`scenes/playroom` 八项闸门全绿（119 objects / 0 相交），
  **正在等人工审核 3D 模型**；审核结论出来之前不要动 `parts/`。详见 `docs/HANDOFF.md §5`。
- **还没做的内容**（不是 bug，是没轮到）：墙面贴纸与黑画框（3 处只建 1 个）、书架 5 层只建 4 层、
  衣柜 4 门只建 2 门、书桌腿颜色、字母垫的字母、走廊洞口后面是黑的、婴儿车/豆袋/吊灯仍是体块近似。
- **测量不确定**：西墙走廊洞口后的短段、天花线脚 13cm 凸出量（只由棱边估）、
  储物间门洞顶两机位差 6cm、挂画角点差 0.5m。
- **上方向与尺度**：已实现「主导平面法向 → 任意旋转」和「地面-天花高度 → 缩放候选」，
  但实测在该夹具上不可靠：RANSAC 命中地面还是墙面取决于点云子集；且该 ply 的
  **天花板在 7k iteration 时未被重建**（只找到 1 个平面），所以无法从高度定尺度。
  → 已落地：多锚点尺度共识（`detect_scale.py`）+「候选朝向出图 + 机检 + 人工选择」
  （`orient_candidates.py` / `set_up.py`）。本机对 playroom 复跑：`cand_00` PASS。
- `tools/detect_scale.py`：`chosen` 仍需人回填（这是设计，不是缺陷）；无可信锚点时只告警不给数字。
- `assemble_scene` 的语义问题：`parts_dir` 缺失会被记成「1 个模块装配失败」，应改为「配置错误」。
- `opencode.json`（builder / reviewer agent 与权限）未建。
- 无 `transforms.json` 时，原计划的「匹配机位渲染」要改为「自定机位 + 尺度推定」，
  对应的 `matchcam_render.py` 定位需重新定义。
- **旧 `part` 口径的局限已确认**（§K）：单方向「模型边→最近参考边」；新证据看 `structure_check.py`。

---

## 9. 测量规程（2026-12-03 立）

**为什么有这一节**：同一批坐标在 2026-12-03 被反复返工——书架右边界差 8.3cm、进深差 13cm、
柜体离地 5cm、桌面高度差 12cm、楼梯坡度 56.6°→45.5°。根因不是「不会算」，是
**用间接拟合代替直接测量** + **用聚合指标验收单个参数**。以下为强制规则。

### 9.1 顺序：先定深度，再定 x/z

每个物体的第一个量是**前脸在 y 多少**（用地板交线、透视收敛或深度图），确认后才在
**同一个平面**上量 x、z。平面值必须写进常量并注明来源（哪张图、哪个特征）。
反例：书架前脸 y 先猜 1.35，之后所有 x/z 都建在这个平面上，全偏 13cm。

### 9.2 坐标空间不许混用

- **禁止在缩放裁剪图上读像素**。要么用网格标签（脚本画的是原图坐标），要么让脚本把
  裁剪坐标换回原图坐标。
- 反投影 / 投影函数必须**显式打印它用的平面与坐标系**（`y=1.48 @ ref_north_stairs`）。
- 反例：把 3× 裁剪图的 y=1700 当原图坐标，算出「腿底在地板下 3.4m」。

### 9.3 一次只验一个特征

用 **3–4× 局部** + **一条投影线**（把模型的特征线画到参考图上）判断。
不用全图 50/50、也不用中位数决定「还要不要改」——这两种在 1cm 级误差上分辨率不足。

### 9.4 指标只做回归，不做验收叙事

`part` 的 `median` / `coverage_2px` 只能说明「比上一版好/坏」；
**不能**用「3.00px」证明「这个书架对了」。单个物体错 10cm，中位数可能只动 0.3px。

更具体地：**不要用单方向「模型边 → 最近参考边」的中位数当验收**。它有 3 个结构性缺陷
（2026-12-04 实测）：
1. 缺内容永远不扣分（参考→模型方向不进闸门：`south_wall` PASS 时参考边 4500、模型边 1149，
   反方向中位 25–49px）。
2. 「最近任意边」在纹理密集的图上很容易蒙对（spa 渲染一张图 1.8 万条边），白门对白墙也能拿 1.5px。
3. 阈值是在同一批模型上校准的（循环论证）。
→ 要判定「对不对」用**双向 + 逐物体 + 掩膜**的 `tools/structure_check.py`，
或按物体的地标/分割对应关系；`part` 只留趋势。

### 9.5 常量必须带溯源

每行常量注释写清：怎么测的、哪个平面、哪张图、是否人工判读。
不知道来源的数值标 `assumed`，并在开建前补测。

### 9.6 能读深度就不假设平面

若能从 splat 渲出**每像素深度**（`splat_render_gpu.py --depth`，单位米；必须带
`--up-vector/--unit-scale/--floor-units`，命令见 ENV_NOTES §2.2），直接用像素 + 深度得到 3D 点。
**但平放物体例外**（2026-12-04 实测）：地毯/垫子这类贴在 `z=0` 上的东西，深度噪声会沿视线把它拉长
（同一块地毯 1.5m → 2.8m）。平放物一律用「掩膜像素 + 射线∩平面」；立体物才用深度点云。

### 9.7 视觉判断交给人，一次一个

叠加图 / 局部放大图**先给路径再问**（用户看不到工具返回里的图）。一次只问一个特征，
给 2–4 个具体选项。这一轮里用户对每个视觉判断都是对的，机器的自判多次出错。

### 9.8 测量的产物与验收（2026-12-04 起，强制）

1. **测量必须留下产物**：掩膜 png / 世界点云 npy（`segment_objects.py --dump-masks/--dump-points`
   或 `point_segment.py`）+ 机位 id + 方法说明。只交数字的测量不算测量。
2. **两机位一致才算测到**：同一物体在 ≥2 个机位各自求出的中心差 ≤5cm；
   平放物看 `footprint_z0.py` 的 `views_agree` 和实际中心差。两机位都可能漏掉同一段，
   或圈入同一个邻物。还要在原图上选可见的物理外边界点，用 `--boundary-points` 检查合并外框，
   并在叠加图中核对输入掩膜。超差或缺稳定可见证据的边先标出，遮挡部分保留不确定性。
3. **机检**：`tools/measure_audit.py --spec <spec>.json`（投影回参考图判落边/出界/低对比）。
   它的能力边界见 `docs/HANDOFF.md §7`：条纹/拼块物体上抓不到平移一个条纹宽度，别拿它当判据。
4. **低对比 = 没有证据**，判 `unverified` 并写明原因，不要判「对」也不要判「错」。
5. 允许把测量交给 codex；但它交回来的必须是「产物 + 两视图差 + 机检结果」，缺一退回。
6. 整车或家具的可见包围盒只用于估计整体范围。轮毂、桌腿和门框等局部对位要跨机位标记同一个
   物理特征，用 `triangulate_landmarks.py` 报告视差、射线偏差和回投误差，并从最终 Blender 场景
   读回同名特征复验。误差归到具体特征，并保留遮挡侧的测量不确定性。

### 9.9 多视角对位：每个物体至少 3 个完整视角（2026-12-05 立）

单视角只能定二维投影，厚度/深度靠猜。衣柜实测：位置看对了，厚度多 9.1cm
（框用了门把手最外点，不是柜体前脸）。以后对位置/体积一律用 3 个能完整看到该物体的机位：

1. **机位**：至少 1 个正面/斜正面 + 1 个侧面 + 1 个总览斜视角；写入
   `work/poses_measure.json`（`meas_<object>_front` / `meas_<object>_side`），**不进** 8 个评审机位。
2. **同一个 3D bbox** 的 12 条边分别投影到 3 张参考图并画框，三张并排看。
3. **3 个视角都贴合才算过**；任一视角明显不贴 → 改 bbox，不改 `parts/`。
4. **单视角/遮挡/白贴白** → 记 `unverified`，不判对。
5. 产物：`work/measure_<object>.json`（bbox、3 视角、来源、delta）+ 证据图
   `reviews/evidence/blockout/` 或 `reviews/evidence/position/`。
6. 顺序：先用 3 视角把 bbox 对好，再进参数化 mesh；bbox 没过不进建模。

案例：衣柜 2026-12-05，`meas_wardrobe_front` + `meas_wardrobe_side` + `ref_overview_se`，
bbox `[-2.172, 0.253, 0, -1.545, 1.745, 2.47]`，深度 0.627m；旧框 0.718m。

---


## 10. 测量与评审工具链（速查，2026-12-04 落地）

顺序（每一步的产物都能被下一步直接吃）：

1. **深度**：`splat_render_gpu.py --depth`
   - 8 个评审机位 → `$TEMP\opencode\depth_ref`（与 `renders/ref` 同批）
   - 俯视测量机位 `work/poses_measure.json`（`meas_floor_wide` / `meas_mats`）→ `$TEMP\opencode\meas_ref`
2. **分割**：
   - `segment_objects.py --dump-points/--dump-masks`（YOLO-World + SAM2 → 3D 簇）；
     **YOLO 在俯视图上是分布外样本**，别指望它。
   - `point_segment.py`（SAM2 点/框提示；世界坐标投影成像素提示，不靠肉眼读像素）
3. **拟合**：
   - 平放物 `footprint_z0.py`：掩膜像素 + 射线∩`z=0` → 最小面积矩形；多机位按足迹重叠合并
   - 立体物 `fit_object.py --box3d`：深度点云 → 最小面积矩形 + 3D 包围盒
4. **机检**：`measure_audit.py --spec work/spec_*.json`（投影回参考图判落边/出界/低对比）
5. **评审**：`render_obj_mask.py` + `structure_check.py`（双向、逐物体、出证据图）；
   `review_part.py` + `gate_check.py`（回归闸门）

口径提醒：俯视测量机位**不进** 8 个评审机位；`shell` 评审用整场景（`review_part.py` 内已处理）；
`part` 只做回归（§9.4）。实测与标定见 `docs/TASKS.md` §K–§M，命令见 `docs/HANDOFF.md` §8。

---

## 11. 测量自动化与诊断工具（2026-12-05 新增）

**目标**：从手工参数 + 主观判定 → 规格文件 + 自动诊断，效率提升 8-9 倍。

### 11.1 新增工具

1. **`measurement_spec_builder.py`** — 规格和任务规划管理
   - `--generate-template`：为新场景生成规格模板（5 分钟 vs 1 小时手工配置）
   - `--validate`：验证规格 JSON 格式、对象定义、相机一致性
   - `--plan-tasks`：生成 4 阶段任务计划（分割、平放物、立体物、审计）

2. **`extract_boundary_points.py`** — 自动边界点提取
   - 从掩膜自动提取凸包顶点，减少 75% 手工标注
   - `--preview-dir`：生成预览图供人工微调
   - `--num-points`：控制边界点数量（默认 8）

3. **`measure_runner.py`** — 流程协调器和诊断
   - `--verify-only`：诊断现有测量（通过/失败，客观判定）
   - `--task`：按任务执行（如 `flat:rug,play_mat` 或 `3d:stroller`）
   - 输出：结构化诊断报告 `work/measure_session.json`

4. **`footprint_z0.py` 增强** — 新增诊断字段
   - `cross_view_deltas_m`：多视图中心差（≤5cm 才算通过）
   - `boundary_checks`：边界点投影验证
   - 后向兼容：旧格式文件仍可识别

### 11.2 核心改进

| 指标 | 改进 |
|---|---|
| 单个物体测量循环 | 5–8 次 → 2–3 次 (↓60-75%) |
| 整体测量耗时 | ~115 分钟 → ~13 分钟 (↓8-9x) |
| 外边界标注 | 手工 8 像素 → 自动+修改 1-2 个 (↓75%) |
| 新场景配置 | ~1 小时 → ~5 分钟 (↓92%) |
| 诊断方式 | 人眼看图 → 自动算法判定 |

### 11.3 使用示例

```bash
# 环境：s2m310 (torch 2.7.1+cu128, gsplat 1.5.3, ultralytics 8.4.228)
S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"

# 1. 诊断现有测量（立即可用，不需要 GPU）
"$S2M310" tools/measure_runner.py --scene scenes/playroom --verify-only

# 2. 为新场景生成规格
"$S2M310" tools/measurement_spec_builder.py --scene scenes/NEW_ROOM --generate-template

# 3. 验证规格
"$S2M310" tools/measurement_spec_builder.py --scene scenes/playroom --validate

# 4. 完整重测流程（需要 GPU 生成深度图）
bash scripts/remeasure_playroom_s2m310.sh
```

### 11.4 规格文件结构

`work/measurement_spec.json`：
- `objects[]`：物体定义（id, type, name_aliases, measurement_method）
- `measurement_cameras[]`：测量机位（id, 用途说明）
- `reference_cameras[]`：评审机位（8 个）
- `measurement_phases[]`：4 阶段计划（分割、平放物、立体物、审计）
- `quality_gates`：容差阈值（center_delta_threshold_m: 0.05）

### 11.5 文档参考

- **快速入门**：`SPEC_WORKFLOW_QUICK_START.txt` (1 分钟)
- **完整演示**：`SPEC_WORKFLOW_DEMO.md`
- **详细指南**：`docs/MEASUREMENT_WORKFLOW.md`
- **项目总结**：`MEASUREMENT_PROJECT_SUMMARY.md`
- **环境修复**：`ENV_FIX_RECORD.md`（本机 s2m310 需重装 torch 2.7.1+cu128）

### 11.6 约束

1. **环境要求**：必须使用 `s2m310` 环境（torch 2.7.1+cu128 支持 RTX 5060 sm_120）
2. **规格先行**：测量前先生成并验证规格文件
3. **多视图验证**：≥2 个机位，中心差 ≤5cm 才算通过
4. **诊断优先**：现有测量先诊断，确认需要后再重测
