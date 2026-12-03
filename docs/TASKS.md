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
- [ ] **D9** converge runner + `work/metrics.jsonl` 趋势

## E. 工程与文档

- [ ] **E10** `assemble_scene.py`：`parts_dir` 缺失应报「配置错误」，不是「模块失败」
- [ ] **E11** `docs/PLAN.md §12` 进度表更新到实际（现停在 P2-A）

## F. 之后

- [ ] **F12** 真 Brush ply 到手后复验对齐/尺度（当前夹具是 Mip-NeRF 360 playroom）
- [ ] **F13** 8 个 `SKILL.md`（**前置条件：A–E 全部完成且流程端到端跑通**，见 AGENTS.md §1）
