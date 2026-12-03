# 项目背景与约束（Splat-to-Model 半自动管线）

本文件记录**不可违反的约束**和**已经踩过的事实**，避免每次重开都要重新调查。
阶段规格、闸门阈值、数据 schema 见 `docs/PLAN.md`；环境实测细节见 `docs/ENV_NOTES.md`。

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

**有两台开发机，环境不同。先跑 `python tools/bootstrap_env.py --check-only` 探测，别照抄路径。**

| 项 | 当前机（C 盘） | 另一台机（D 盘） |
|---|---|---|
| 仓库 | `C:\code\splat_to_model` | `D:\Code\demoSplatToMesh` |
| Blender | 5.2.2 `C:\software\blender-5.2.2-windows-x64\blender.exe` | 5.3.0 `D:\software\blender-5.3.0-windows-x64\blender.exe` |
| 图像/闸门 | 系统 `python` 3.13 | 项目 `.venv` 3.10 |
| 渲染 | conda `s2m310`：torch 2.4.1+cu124 / gsplat 1.5.3+pt24cu124 | conda `s2m310`：torch 2.7.1+cu128 / gsplat 1.5.3 源码编译 |
| GPU | RTX 3060 12GB（sm_86） | RTX 5060（sm_120 / Blackwell） |

- **两台机的 Blender 都没有 3DGS 导入**：拖 ply 进去不报错，但得到 0 面空壳。
  5.3.0 实测也没有 splat 算子、没有高斯语义的 `wm.ply_import` 参数，
  别指望升级 Blender 解决（详见 ENV_NOTES §1）。
- **两套解释器，不能混用**：图像/切片/闸门用系统 Python 或 `.venv`；
  渲染必须用 conda `s2m310`。原因：gsplat 的 Windows 预编译 wheel 只到 cu124 且只有 cp310，
  Blackwell 跑不了 cu124 内核，必须 cu128 + 源码编译（ENV_NOTES §2.1）。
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

### 4.4 Blender 建模由 codex MCP 执行（2026-12-04 用户要求）

- `scenes/*/parts/*.py` 的几何实现交给 codex（Code Mode 的 `tools.codex.spawn_agent`），
  利用其 3D 建模能力；主会话负责**测量、上下文、验证、提交**。
- 派发前必须给足：工作目录、要读的文件清单（邻近 part / seams / shell / _geom / materials）、
  精确世界坐标与来源、参考图与深度图路径、禁止改动清单、**一条**验证命令。
- **不要让 codex 猜尺寸**。尺寸先由主会话测（射线与平面求交优先，splat 深度有 ±7cm 系统偏差），
  写进 prompt；参考图只用于确认语义（门/画/把手）。
- codex 不跑 git、不跑 `review_part`（慢），只跑一次 `assemble_scene.py --only <zone>` 自检；
  渲染对比、指标、bvh_audit 由主会话做。
- 已执行案例：东墙储物间门（`feat(east_wall)`，2026-12-04）。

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

- **上方向与尺度**：已实现「主导平面法向 → 任意旋转」和「地面-天花高度 → 缩放候选」，
  但实测在该夹具上不可靠：RANSAC 命中地面还是墙面取决于点云子集；且该 ply 的
  **天花板在 7k iteration 时未被重建**（只找到 1 个平面），所以无法从高度定尺度。
  → 已落地：多锚点尺度共识（`detect_scale.py`）+「候选朝向出图 + 机检 + 人工选择」
  （`orient_candidates.py` / `set_up.py`）。本机对 playroom 复跑：`cand_00` PASS（1 水平 / 6 垂直 / 81% 在平面上方），
  与旧机结论一致。
- `tools/detect_scale.py`：`chosen` 仍需人回填（这是设计，不是缺陷）；无可信锚点时只告警不给数字。
- ~~上游 5 个工具尚未抄入~~ **已完成**（`template/`）：`assemble_scene --only` + 每个 part 的
  try/except 隔离、`bvh_audit --json`、`edge_compare --batch` 均已打补丁。
  仅剩 `assemble_scene` 的语义问题：`parts_dir` 缺失会被记成「1 个模块装配失败」，应改为「配置错误」。
- `opencode.json`（builder / reviewer agent 与权限）未建。
- 无 `transforms.json` 时，原计划的「匹配机位渲染」要改为「自定机位 + 尺度推定」，
  对应的 `matchcam_render.py` 定位需重新定义。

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

### 9.5 常量必须带溯源

每行常量注释写清：怎么测的、哪个平面、哪张图、是否人工判读。
不知道来源的数值标 `assumed`，并在开建前补测。

### 9.6 能读深度就不假设平面

若能从 splat 渲出**每像素深度**，直接用像素 + 深度得到 3D 点，不再用 `y=const` 反投影。
（当前 `splat_render_gpu.py` 尚未输出深度，见 `docs/TASKS.md`。）

### 9.7 视觉判断交给人，一次一个

叠加图 / 局部放大图**先给路径再问**（用户看不到工具返回里的图）。一次只问一个特征，
给 2–4 个具体选项。这一轮里用户对每个视觉判断都是对的，机器的自判多次出错。
