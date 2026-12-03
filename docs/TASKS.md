# 任务清单

> 规则：**做一个标记一个**。完成任务时把 `[ ]` 改成 `[x]`，行尾记提交号与日期。
> 来源：2026-12-03 本机状态核对（两个卡点：模型南北贴反、part 闸门口径不可达）。
> 阶段规格见 `docs/PLAN.md`；已确认事实见 `AGENTS.md` / `docs/HANDOFF.md`。

## A. 把坐标修对（P2-E 返工）

- [x] **A1** 逐件重测 bbox 并修正南北归属 — `aa5f76e`（2026-12-03）
  - 做法：墙刻度投影 + bbox 3D 线框投影到参考图逐件核对；不再沿用「看图估」的 y 符号
  - 结果：书桌/书架/儿童层架在 **+Y**，楼梯/主门/护墙板在 **−Y**；衣柜实际在 −X 墙北段（y +0.35..+1.60），婴儿车原 y 基本正确
  - **重要修正**：+X 墙实测是贴纸墙，**没有窗** → `east.window` 改名 `east.wall_decals`，不再建窗
  - 遗留：`south.wall_panels_black`、`east.sill_low_band` 仍是估算值，已标 `bbox_source=estimated` + low，P2-E 前不建模
- [x] **A1b** 比例复核（用户指出「大件比例对不上」后返工） — `bfedd31`（2026-12-03）
  - 根因：用「点云 y 窄带」量 x 时把墙算了进去（墙内表面实际在 y≈1.55–1.61，`seams` 写的 1.72 是外沿）
  - 修法：在**物体所在平面**投影刻度读数 + 50/50 叠图复核
  - 真值：书架 x −1.42…−0.45（我原来量成 0.00，宽 45%）、书桌 x −0.40…0.82 台面 z 0.99、儿童矮架 x 0.85…1.27 z 0.50…1.38、门 x 0.47…1.20、楼梯 x −1.05…0.40 顶 z 2.20
  - 楼梯补充实测：踏面 z 峰值间距中位 **0.18–0.20**（与模型的 0.20 一致）；y≈−1.62 处是一整块封闭侧板（所以模型用三角形裙板是对的）
- [x] **A1d** 楼梯坡度三角化（推翻 A1b 的结论） — 本次提交（2026-12-03）
  - 方法：在两幅参考图（`ref_overview_nw` / `ref_south_shelves`）上自动检测白裙板斜边（R−B 色度突变 + 鲁棒直线拟合，各 240+ 点），两平面求交得 3D 线——**不假设楼梯前立面在哪个 y，也不用点云拟合**
  - 结果：每升高 1m、x 变 **+0.982m**（朝 +X 升，**45.5°**），斜边立面 **y=−1.64**，外推 **z=0→x=−1.75、z=2.2→x=+0.41**
  - 旧值 `X0=−1.05` 底端短了 **0.70m**，所以坡度偏陡到 56.6°；顶端 0.40≈0.41 本来是对的
  - 效果：`stairs` 中位 **5.35px → 4.50px**（中位已过 5px，覆盖率 28.8% 仍差 1.2 个点）
  - **教训**：方向/坡度这类事，人眼在透视图上反复看会看错（我这次先误判成「镜像」）。可靠做法是两视图三角化，或把模型特征线投到参考图上直接比
- [x] **A1e** 书架结构（下柜 + 隔板高度） — 本次提交（2026-12-03）
  - 参考图反投影（立面 y=1.35，地面读数 z=−0.01 校验通过）：下柜顶 **0.79**、隔板 **1.13 / 1.56 / 1.91 / 2.28**
  - 旧模型是「从地到顶 5 层均分开放隔板」，没有柜体；现改为下柜（两扇门 + 竖向把手）+ 上部隔板
  - 指标 3.00px / 41.6% → **3.00px / 42.7%**（中位不变，覆盖率略升；边缘指标对柜内结构本来就不敏感）
  - 教训：**量 x 必须投影到该物体自己的平面上**，否则视差 + 墙面污染会造成 0.1–0.4m 级错误
- [x] **A1c** 墙位统一 + 南半边跌级吊顶 + 栏杆穿顶 — `209866c`（2026-12-03）
  - 实测墙内表面（地面点云在墙脚的终止边界 + 15mm 踢脚）：北 1.72 / 东 1.71 / 南 −1.69 / 西 **−2.177**
  - 根因：`shell.py` 自己写死 `-2.16/1.76/-1.76/1.78`，`seams.py` 写 `-2.10/1.72/-1.70/1.72`，两套墙位差 4~8cm → 每个贴墙件都浮空。shell 改为直接取 `seams.*`
  - 同时修：南墙/西墙原来**往房间内侧**建（把门和婴儿车吃掉，bvh_audit 报 3 处相交）；栏杆/扶手顶到 z=3.12 穿过天花 → 截到 2.69
  - 新增：南半边跌级吊顶 z=2.45、前缘 y=−0.76（参考图门上方那条白带；点云 494 点沿 x 贯通，投影落在白带底边）
  - 西墙改位后衣柜进深 0.68 → 0.757，前脸才仍落在实测的 −1.42
- [x] **A2** 同步契约：`partition.json` / `ownership.json` / `scene_config.zone_frames` / `parts/seams.py` — `276fd2a`（2026-12-03）
  - `seams.py` 新增 / 重写：`STAIR_X0/X1`（朝 +X 升）、`STAIR_Y0/Y1`（-Y 墙外楼梯间）、`WEST_OPENING_Y/Z`、`STAIR_HOLE_X/Y`
  - `partition.json`：对象按新归属重排（书桌/书架 → north_wall，门/护墙板 → south_wall，east 无窗）
  - `ownership.json`：对象名同步（North_Door → South_Door 等），east_wall 置空
  - 验收：`gate_check --stage partition` PASS
- [x] **A3** 六个 part 按新坐标重建（含楼梯坡度复核） — `276fd2a`（2026-12-03）
  - shell：南墙只到 x≥0.45，楼梯间凹位 + 后墙 + 东侧壁，天花开口、西墙门洞
  - stairs：改为朝 +X 升，13 级 / 2.40m 高 / 2.00m 长（≈50°），加白色裙板
  - north_wall：书架 / 书桌+显示器 / 儿童层架；south_wall：门 + 护墙板；west_wall：衣柜移北段 + 婴儿车；east_wall：不建几何
  - `bvh_audit` 加 `--shrink`（默认 2mm）：贴面接触不再误报穿模；同时把书架左端让开衣柜门面
  - 验收：assemble 6/6、audit 0 穿模、`gate_check --stage assemble/audit` PASS
  - 实测边缘：`ref_north_stairs` model→ref **1.41px / cov2px 62%**（改前 3.0 / 44%）；`ref_overview_se` 3.61px / 37%

## B. 让评审可复现

- [x] **B4** 写 `tools/review_part.py`：渲 part-only → 算指标 → 写 `reviews/part_<id>.json` — `209866c`（2026-12-03）
  - 新增 `tools/dump_aabb.py`（Blender 侧导世界 AABB）；6 份 review 全部由工具重生成，不再手写
  - 机位由「该 part AABB 的屏占比」机器判定，不是人挑；证据小图写到 `reviews/evidence/<part>/`
- [x] **B4b** 评审口径三修（2026-12-03，都是「偏差污染工具」的实例） — `209866c`
  - **选机位**：旧写法只要 AABB 有一个角在相机后就返回 0 → `shell` 的盒子把机位包在里面，8 个机位全 0.000，兜底退化成**按机位名字倒序**取 2 个（west_corner + south_shelves）。改成盒内采样后 shell 用满 7 个机位
  - **渲染**：只渲 part 时，墙上的门是「黑底上的白块」，那条轮廓边参考图里根本不存在（白门对奶白墙）→ `south_wall` 被抬到 40.79px。改成 part+shell（只隐藏其它 part）
  - **评分范围**：带 shell 后 shell 的长边会稀释 part 误差 → 按该 part 的投影包围框裁剪后再比边
- [x] **B5** 证据小图入库 — `209866c`：`reviews/evidence/<part>/*_edges_small.jpg`（520px 宽），`scenes/*/renders/` 继续忽略

## C. 闸门口径

- [x] **C6** `part` 改为「单方向 model→ref + 覆盖率」，阈值用实测校准 — `54bf09f`（2026-12-03）
  - 新指标：`model_to_ref_median_px` / `coverage_2px_pct` / `coverage_4px_pct` / `p90`；`median_edge_px` 保留但只作参考
  - 校准：playroom blockout 实测 `model→ref 3.0px / cov2px 44.4%`（ref_north_stairs），阈值定 `median ≤ 5px`、`cov2px ≥ 40%`
  - 效果：6 份旧评审被明确判为「缺新指标、需重生成」，不再是虚假的 1.5px 不可能阈值
  - 待办：阈值随模型改善收紧（在 `template/gates.json` 的 `_comment` 里已注明）
  - **2026-12-03 复测（B4b 口径修正后）**：north_wall 3.00px / 41.6%；shell 5.83 / 28.5、south_wall 6.00 / 24.3、west_wall 5.69 / 28.8、stairs 5.35 / 28.3
  - **口径不自洽 → 已分阶段**（用户 2026-12-03 决定 C）：`part`（blockout）= 5.0px / 30%；`part_detail`（细节）= 3.2px / 40%。40% 覆盖率在误差近似正态时等价于 ≈3.2px，两条必须同时收紧；`--stage all` 不含 `part_detail`
  - **仍在 blockout 闸门外**（四个 part 差 0.35–1.00px、覆盖率差 1–6 个百分点）。已定位三个来源：
    1. **西墙走廊开口** —— 已用反投影量准（右缘 y=−1.175、顶 z≈2.55），并补了 1.2m 走廊短段（否则开口后是纯黑空洞）。但指标反而从 19→26px：**空洞/暗走廊的对比边在参考图里是软的，模型里是硬的**，说明 shell 的边缘口径本身不适用于洞口这类特征。需要改用结构指标（seam/平面残差，D7）或给走廊补光（D8）
    2. **门/柜缺面层细节** —— 近景 `ref_south_shelves` 模型渲成一块纯白板（258 条边 vs 参考 3799 条），指标失效；已加守卫 `--min-edges`（默认 300，不足则不参与评分）
    3. **楼梯坡度未定** —— 点云按踏面拟合斜率在 0.4~1.0 摆动（残差 0.4m），需两机位三角化

## D. P2-F / P2-G / P2-H 的真实缺口

- [ ] **D7** `seam_check.py`（PLAN 要求 seam ≤2mm，当前 assemble 闸门只看 load 失败）
- [ ] **D8** P2-G 另外三路 lens：lighting / mechanical / realism（现在只有 geometry）
- [x] **D8a** 曝光修正（白墙被推到 255 的根因） — `357bc44`（2026-12-03）
  - 实测：模型平均亮度 **235**、纯白像素 **35–58%**；参考图 **143**、≈0%
  - 根因：`Standard` 视图 + 太阳 2.2 + 顶灯 40W；新增 `--exposure`（默认 **−1.5**）
  - 修正后：平均 **137–150**、纯白 **0%**
  - 指标：north_wall 3.00→**2.24px**、stairs 4.50→**4.06px**、west_wall 5.69→**5.46px**
  - 副作用（有益）：`south_wall` 从「只剩 1 个有效机位」变成 3 个，暴露出门的真实偏差 **12.37px**——之前是被过曝藏住了
- [ ] **D9** converge runner + `work/metrics.jsonl` 趋势

## G. 自动化路线（2026-12-03 立 —— **下次开工先读这一节**）

现状：几何已经能对上，但「测一个参数 → 渲染 → 人眼看图 → 再改」这个循环太慢，
一件要 5–8 轮。目标：把**物体拆分 / 比例（bbox）/ 位置**变成脚本产出，人只在最后抽查一次。

### G1 物体拆分：在 3D 里分，而不是 2D 检测再提升

- 候选：**Carveout**（SAM 3，对已训练 3DGS 分割并导出每物体 ply）、
  **Gaussian Grouping / SAGA**（训练时带 mask）。
- 产出：每个物体的高斯集合 → **直接取 bbox，没有反投影误差**。
- 对比：`splat_analyzer`（2D 检测 + 深度提升）实测中心误差 6–25cm、尺寸虚大 2–5 倍，
  只能当**初值/物体清单**，不能当尺子。

### G2 兜底：粗框 + 边缘拟合（用现成指标）

- `tools/import_boxes.py` 已能把 `splat_analyzer` 的框换到米制世界。
- 以 6 个参数（中心 xyz + 尺寸 xyz）为变量，在 3–4 个机位上最小化
  `edge_compare` 的 model→ref 中位误差（Nelder-Mead / 坐标下降），从粗框出发迭代。
- 每次评估 = 一次 `assemble --only <part>` 快速渲染；几十次即可收敛。
- **上限**：splat 本身 ±5cm 模糊，拟合到 2–3cm 就是底，别拿它追更细。

### G3 人工只做一次

- 全跑完出一张 **contact sheet**（每件 3–4× 局部 + 50/50），一次性标「过/不过」。
- 不再逐参数问。

### G4 已经有的基础（不用重做）

- 深度：`tools/splat_render_gpu.py --depth`（gsplat `RGB+ED`）+ `tools/measure_px.py`
  （11×11 窗口中位 + 一致率，抗浮点）
- 变换：`tools/import_boxes.py`（splat → 米制世界）
- 指标：`tools/review_part.py`、`tools/gate_check.py`
- 规程：`AGENTS.md §9`

### G5 建议的第一天

1. 跑 Carveout / Gaussian Grouping，导出每物体 ply。
2. 写 `tools/objects_from_segments.py`：每段 → 世界 bbox → 写 inventory 的 `detected_*` 字段。
3. 分不开的（书架 vs 柜体、楼梯 vs 裙板）再用 G2 拟合。
4. 出 contact sheet，人工一次确认。

### G6 已落地（2026-12-03，Windows + RTX 3060 实测）

Carveout 用不了（只支持 Ubuntu 原生 + 4090/5090），改用等价管线：

1. `tools/make_pose_ring.py` —— 房间内 16 机位环视（视高 1.55m，看向对面）。
2. `splat_render_gpu.py --cameras --depth` —— RGB + 每像素深度（gsplat `RGB+ED`）。
3. `tools/segment_objects.py --prompt "..."` —— YOLO-World 文本检测 + SAM2 掩膜 →
   按深度提升 → 3D 聚类 → **同物体上下两半按 x/y 重叠 ≥60% + z 间隙 ≤0.2m 合并**。
4. `tools/refine_boxes.py --write` —— 每个清单物体取「体积重叠最高」的簇，写 `detected_bbox`
   / `detected_source` / `detected_support`，**不改 `bbox_m`**。
5. `tools/contact_sheet.py` —— 每簇一张证据裁剪 + 标签 + 世界尺寸，一页看完。

实测精度（16 视角、conf 0.08、同义词 door/doorway、shelf/bookshelf、cupboard/wardrobe、pram/stroller）：

| 物体 | 偏差 |
|---|---|
| 书桌 | x +0.04/0.00，y ±0.03，z ±0.01 |
| 婴儿车 | x +0.02/+0.04，z −0.05/−0.02 |
| 门 | x −0.07/−0.07，z +0.07/−0.04 |
| 书架 | x −0.05/+0.07，z +0.03/−0.10（y 前脸 +0.22 是凸出的书） |
| 衣柜 | 前脸 −1.36 vs −1.42；背面被遮挡截断 |

**未解决**：楼梯检不出（白楼梯白墙，手工值已准，沿用）；儿童层架会带上书桌右边缘。
**耗时**：16 视角全流程约 1–2 分钟 + 一张 contact sheet 人工复核。

## H. 当前未完成（交接）

- 儿童层架：框体已按深度/边缘测到 `x 0.88..1.60, y 1.57..1.70, z 0.31..1.24`；
  参考图顶板上方还有 16cm 的**书**，尚未建模（是否需要内容，待定）。
- 衣柜、婴儿车：尚未用深度校，仍是 A1 的估算值。
- 门：已加贴脸/线脚/把手，但门板拱形顶未做。
- shell：西墙走廊洞口已按反投影测量；south_wall 的 12px 主要来自门的内容缺失。

## I. 2026-12-04 本机复跑 + 东墙第二扇门

- [x] **I1** P0 本机基线：整场景装配 7 modules / **78 objects**、`bvh_audit` 65 meshes / 0 overlaps
- [x] **I2** 补东墙储物间门 + 门上挂画（codex MCP 实现）
  - 实测（ref_east_window 像素射线与 x=1.71 求交）：门洞 `y -1.69…-1.02`、洞顶 2.08、
    门扇顶 2.03、把手 `(-1.06,1.05)`、挂画 `y -1.52…-0.98 / z 2.10…2.23`
  - 旧 HANDOFF 的 `y -1.44…-1.07` 是挂画范围，不是门洞
  - 改动：`seams.py` +2 常量、`shell.py` 东墙切第二洞、`east_wall.py` +5 物体
  - 指标：east_wall **45px → 6.00px / 22.5%**
- [x] **I3** 修参考图与 poses 不同批（关键坑）
  - `renders/ref` 8 张是旧机位渲的，与当前 `poses.json` 内容完全不同（mean 差 46–80）
  - 重渲 8 张 + 全部 part review 重算；旧指标全部作废
- [x] **I4** `metrics.jsonl` wave 0 按正确参考图重写 → `converge` PASS
- 当前 `part`（5.0px / 30%）：north_wall ✅ 1.71/58.8；south_wall ✅ 1.50/69.0；
  east_wall 6.00/22.5；floor_items 7.04/26.1；shell 5.42/23.2；stairs 4.06/29.3；
  west_wall 5.26/29.3
- 待办：shell（单独渲染的口径）、west_wall 婴儿车建模、east_wall 门边沿、
  floor_items 多物体 part 的边缘口径、8 张参考图还剩 4 张没系统过

- [x] **I5** 南门从 15.03px 修到 1.50px（关键坑：**世界系/本地系混用**）
  - 根因 1：门扇整体偏 −0.036m。part 建在本地系，装配时 `SCENE_ROOT` 绕 Z 转
    `room_yaw_deg=-1.2°`；之前把**世界系**像素射线读数直接写进本地系。
    正确做法：射线先反向转 +1.2°（`Rz(+1.2°)` 作用到 eye/方向后再与 `y=-1.67` 求交）。
    偏移量正好是 `sin(1.2°)×1.69 = 0.0354m ≈ 12px`。
  - 根因 2：参考图这扇门**没有凸出门套**。45mm 的 +X 竖贴脸 + 上贴脸外缘在参考图里
    对比度太低、边缘检测抓不到，单条边贡献 22~25px。删除后门扇本体中位误差 **1.0px**。
  - 指标：south_wall **15.03px / 16.3% → 1.50px / 69.0%**，`gate_check --stage part` PASS。
  - **更正**：不能改 `seams.STAIR_X1`。之前把参考图 u=441/470（实为电灯开关）当成墙角，
    误判「shell 偏 5cm」。实测 `Shell_Wall_South` 世界 x 从 0.37 起、本地 `STAIR_X1=0.41`，
    反投影 u=740 → local x=0.410，完全一致。
  - 材质：参考图门面均值 rgb (219,159,91)、墙 (216,155,76)——**门和墙同为暖色、门略浅**；
    整张图是 splat 的暖色偏，门本身是**奶白漆门**，不是木门。模型 `paint.joinery_satin`
    的「门比墙略浅」关系与参考一致，**不换木色**。

- [x] **I6** `stairs` 裙板贴墙：4.24px / 28.9% → **4.06px / 29.3%**
  - `Stairs_Skirt` 原凸出墙面 3.5cm，+X 端面在 `ref_south_shelves` 里是整高硬边
    （模型 ~913 像素 vs 参考 ~51 像素弱边），该机位 med 14.14px。
  - 改为 `SKIRT_Y=(Y1-0.039, Y1-0.035)`（4mm 厚、离墙 5mm）后深度边消失。
  - 剩余 0.7pp 覆盖差，卡在 `ref_overview_nw`（26.4%）与 `ref_south_desk`（32.2%）。
  - 遗留：`Stairs_Flight` 的 +X 端面（x=0.375）仍是一条整高竖边（ref_south_shelves u≈738
    med 27px），是下一步可查的点。

## E. 工程与文档

- [ ] **E10** `assemble_scene.py`：`parts_dir` 缺失应报「配置错误」，不是「模块失败」
- [ ] **E11** `docs/PLAN.md §12` 进度表更新到实际（现停在 P2-A）

## F. 之后

- [ ] **F12** 真 Brush ply 到手后复验对齐/尺度（当前夹具是 Mip-NeRF 360 playroom）
- [ ] **F13** 8 个 `SKILL.md`（**前置条件：A–E 全部完成且流程端到端跑通**，见 AGENTS.md §1）
