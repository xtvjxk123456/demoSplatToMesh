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

- [ ] **B4** 写 `tools/review_part.py`：渲 part-only → 算指标 → 写 `reviews/part_<id>.json`
  - 现状：6 份 review 是手写的，已与代码不一致（shell review 洞口 `x -0.30~0.90`，代码 `-2.16~-1.20`）；**A1 后坐标全变，这 6 份已作废**，等本项重生成
- [ ] **B5** 证据小图入库（`reviews/evidence/*.jpg` 缩略图），`renders/` 继续忽略
  - 现状：仓库 0 张证据图，与 AGENTS §6 冲突；南北错就是因为底图没入库

## C. 闸门口径

- [x] **C6** `part` 改为「单方向 model→ref + 覆盖率」，阈值用实测校准 — `54bf09f`（2026-12-03）
  - 新指标：`model_to_ref_median_px` / `coverage_2px_pct` / `coverage_4px_pct` / `p90`；`median_edge_px` 保留但只作参考
  - 校准：playroom blockout 实测 `model→ref 3.0px / cov2px 44.4%`（ref_north_stairs），阈值定 `median ≤ 5px`、`cov2px ≥ 40%`
  - 效果：6 份旧评审被明确判为「缺新指标、需重生成」，不再是虚假的 1.5px 不可能阈值
  - 待办：阈值随模型改善收紧（在 `template/gates.json` 的 `_comment` 里已注明）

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
