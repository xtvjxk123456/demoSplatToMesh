# 交接文档（HANDOFF）

> 环境：本项目唯一解释器 `S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"`；
> 文中每个 `"$S2M310"` 都指它。禁止跨环境执行代码（AGENTS.md §3）。


> 用途：换机器继续时**先读这一份**，再按需读 `AGENTS.md` / `docs/PLAN.md` / `docs/ENV_NOTES.md` / `docs/TASKS.md`。
> 最后更新：2026-12-03，提交 `aac5770`（已推到 `origin/main`，工作区干净）。
> 本文件只记「现状、下一步、坑」；阶段规格在 PLAN，环境实测在 ENV_NOTES。

---

## 0. 一句话现状

`scenes/playroom` 已经**建出了一个完整的房间**：7 个 part 模块、119 个物体、
`bvh_audit` 0 相交，闸门 `alignment / inventory / partition / assemble / audit / converge` 全过，
**八项闸门全绿**（shell 已按「整场景评审」新口径通过，见 TASKS §M7）。

2026-12-04 补上了东墙南端的储物间平板门 + 门上挂画（代码由 codex MCP 实现），
修好南门（世界系/本地系混用 + 参考图不存在的门套，15.03px → 1.50px），
收薄楼梯裙板（4.24px → 4.06px），
还把 8 张参考图按当前 `poses.json` 重渲——**之前所有 part 指标都是在过期参考图上算的，已作废重算**。

不是空管线——是可以渲出图的模型；但「逐件对参考图」的精度还没做完。

---

## 1. 换机五步（照做即可）

```powershell
# 1) 拉代码
git pull

# 2) 重下测试 ply（.gitignore 忽略 *.ply，不会随仓库过来）
curl.exe -L --fail -o scenes\playroom\data\splat.ply "https://huggingface.co/datasets/Voxel51/gaussian_splatting/resolve/main/FO_dataset/playroom/point_cloud/iteration_7000/point_cloud.ply"

# 3) 体检环境
"$S2M310" tools\bootstrap_env.py --check-only
#    缺什么补什么；离线机加 --wheels D:\wheels

# 4) 重生成 8 张参考图（renders/ 被 gitignore，必须重建）
& "<s2m310 的 python.exe>" tools\splat_render_gpu.py `
  --ply scenes\playroom\data\splat.ply `
  --cameras scenes\playroom\work\poses.json `
  --out-dir scenes\playroom\renders\ref `
  --unit-scale 0.3384 --floor-units -3.981096 `
  "--up-vector=-0.009154,-0.915860,-0.401393"

# 5) 装配 + 审计，确认和交接时一致（应为 7 modules / 119 objects / 0 overlaps）
& "<blender.exe>" -b --python template\assemble_scene.py -- --config scenes\playroom\scene_config.json --out scenes\playroom\scene.blend --report scenes\playroom\work\assemble_report.json --skip-pack
& "<blender.exe>" -b scenes\playroom\scene.blend --python template\bvh_audit.py -- --json scenes\playroom\reviews\audit_geometry.json --shrink 0.002
```

> 第 4 步的 `.npy` 深度图（`--depth`）是**临时产物**，之前放在 `%TEMP%\opencode\depth_ref\`，需要时重渲。
> 分割权重（`yolov8s-worldv2.pt` / `sam2_b.pt` / `FastSAM-s.pt` / `weights/clip/`）也被 gitignore，跑分割前要重新下载。

---

## 2. 环境（单环境策略，照 `AGENTS.md` §3，先自检不要照抄）

| 项 | 本机（D 盘） | 另一台（C 盘） |
|---|---|---|
| 仓库 | `D:\Code\demoSplatToMesh` | `C:\code\splat_to_model` |
| Blender | 5.3.0 `D:\software\blender-5.3.0-windows-x64\blender.exe` | 5.2.2（路径不同，用 `--blender` 传） |
| Python（唯一） | conda `s2m310`（Python 3.10.22） | C 盘的 conda `s2m310`，路径不同 |
| torch / torchvision / gsplat | 2.7.1+cu128 / 0.22.1+cu128 / 1.5.3 源码编译 | 2.4.1+cu124 / 0.19.1+cu124 / 1.5.3+pt24cu124 |
| GPU | RTX 5060 **8GB**（sm_120） | RTX 3060 12GB（sm_86） |

**只有一个解释器**：所有 `tools/*.py` 一律用 s2m310 跑；`.venv`、系统 `python`、conda `py310`
都已废弃，禁止跨环境执行代码（需要 `bpy` 的脚本除外，那是 Blender 内置 Python）。
两台 Blender 都**没有 3DGS 导入**，别浪费时间升级。

```bash
S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"
"$S2M310" tools/bootstrap_env.py --check-only   # 退出码 0 才算环境可用
```

---

## 3. 闸门与产物（2026-12-04 实测，参考图已与 poses 对齐）

```
[PASS] alignment
[PASS] inventory
[PASS] partition
[PASS] part
[PASS] assemble
[PASS] audit
[PASS] converge
```

- 七个 part 的最终数（2026-12-04，全部 PASS）：

| part | 中位 | 2px 覆盖率 | 用什么修的 |
|---|---|---|---|
| south_wall | 1.50px | 69.0% | 世界系/本地系混用（−1.2°≈12px）+ 删掉参考图不存在的凸门套 |
| north_wall | 1.71px | 58.8% | — |
| shell | 2.53px | 46.5% | **换了评审口径**：shell 改整场景评审（见下） |
| east_wall | 3.00px | 44.7% | 两扇门端点按两机位重测（储物间门洞 y[-1.69,-0.97]、门厅洞 y[0.55,1.44]） |
| stairs | 3.80px | 31.9% | 踏步改白漆 + 10mm 木踏板 + 房间侧白护墙板（轮廓常量未动） |
| floor_items | 4.06px | 34.6% | 地毯 10 条等距条纹、字母泡沫垫、豆袋按掩膜+深度实测重建 |
| west_wall | 4.30px | 33.1% | 婴儿车按实测 0.59×0.81×0.94 重建（旧模型只有 0.31m 进深、贴墙灰盒） |

- **`shell` 的口径变更是 2026-12-04 用户拍板的**：原来 `--only shell`（只渲自己），踢脚线/天花线脚
  在参考图里被书架/书桌挡住、在 shell-only 渲染里整条露出来，变成参考图不存在的边
  （加线脚后 `ref_north_stairs` 5.83→9.22、shell 5.42→8.11）。现在 shell 装配**整场景**再评，
  遮挡关系与参考图一致。**新旧 shell 数字不可比**，详见 `TASKS §M7`。
- 三条踩过的坑（以后别再犯）：
  1. **世界系/本地系数值不能混写**：part 建在本地系，装配时 `SCENE_ROOT` 绕 Z 转 `room_yaw_deg=-1.2°`；
     像素射线读数要反向转 +1.2° 再与墙面求交（差 12px 就是这么来的）。
  2. **参考图没有的硬边不要建**：南门凸出门套、楼梯裙板凸出 3.5cm，都是"模型有、参考没有"的单条硬边。
  3. **白贴白的物体在参考图里可能没有边**：这类自检结果只能记 `unverified`，不能当"测错了"。
- **2026-12-04 之前的 part 指标全部作废**：`renders/ref` 里的 8 张图与当前 `poses.json` 不是同一批，
  旧数值（shell 5.83 / south 8.25 / stairs 4.06 / west 5.46 / floor 28.93）不可比。

产物规模：`assemble_report` **119 objects**，`audit_geometry` **119 meshes / 0 findings**，
`inventory.json` 26 条（shell 6 / room 6 / south 5 / north 4 / west 2 / east 2 / east_wall 1）。
参考机位 8 个：`ref_north_stairs`、`ref_north_door`、`ref_south_desk`、`ref_south_shelves`、
`ref_west_corner`、`ref_east_window`、`ref_overview_se`、`ref_overview_nw`。

---

## 4. 场景结构（改动从这几个文件入手）

| 文件 | 负责 |
|---|---|
| `scenes/playroom/parts/seams.py` | **所有跨区常量**：墙位、层高、楼梯、东墙门洞 `EAST_DOOR_*` |
| `parts/shell.py` | 地面/天花/四面墙/跌级吊顶/西走廊/东墙门洞（三段切） |
| `parts/east_wall.py` | 东墙门厅门：门扇（退进墙厚）+ 亮窗 2.05..2.27 + 帘子 + 门套 |
| `parts/north_wall.py` | 书架（书+柜体）、壁挂书桌+显示器、儿童层架+书 |
| `parts/south_wall.py` | 主门、护墙板、黑色墙板、扶手 |
| `parts/west_wall.py` | 衣柜、婴儿车 |
| `parts/stairs.py` | 楼梯（三角化 45.5°，x −1.75…0.41，前脸 y=−1.64） |
| `parts/floor_items.py` | 10 条条纹地毯、字母泡沫垫（8×4 格）、儿童桌+2 椅、黄/红豆袋、3 盏吊灯 |
| `parts/materials.py` | 全部材质（含 `toy.*` 色板） |

关键常量：`unit_to_m=0.3384`、`floor z=0`、`ceiling z=2.714`、`room_yaw_deg=-1.2`、
墙位 `WEST -2.177 / EAST 1.71 / SOUTH -1.69 / NORTH 1.72`、墙厚 `0.06`。
`room_yaw_deg=-1.2` 会让 AABB 比盒子大 3~4cm —— **不是 bug**。

---

## 5. 现在在哪（2026-12-04 收尾）

### 5.1 已完成（今天）

1. 8 张参考图逐张过完，遗漏清单在 `TASKS.md` §J（没有整件漏建，问题是材质/内容/面层）。
2. **测量口径换掉**：`footprint_z0` / `fit_object` / `point_segment` / `measure_audit`
   （俯视机位 + SAM2 + 射线∩平面 / 深度点多视），见 `TASKS.md` §L。
3. **结构检查**：`structure_check.py`（双向、逐物体、带证据图），见 §K。
4. **交接 codex**：测量+建模由 codex 做，主会话只跑机检，口径在 §M。共 3 批：
   楼梯白漆、踢脚线/线脚、东墙门端点、锥形吊灯、豆袋实测。
5. **`shell` 评审换口径**（整场景评审），八项闸门全绿，见 §M7。

### 5.2 当前状态：等人工审核 3D 模型

已开始逐件对位复核。对象清单、证据和待核项见 `scenes/playroom/work/alignment_review.json`，
地毯与泡沫垫修正及首批补测见 `TASKS.md` §M9–M10。

- 场景：`scenes/playroom/scene.blend`（119 objects，0 相交）
- 八机位对照：`%TEMP%\opencode\crops\c_final_ref_vs_model.png`
- 审核时对照的「已知还没做」清单（贴纸、书架层数、衣柜门数、书桌腿、字母、走廊黑、
  线脚凸出量不确定、门洞顶两机位差 6cm、体块化物体）在 `TASKS.md` §J / §M5 / §M7。

### 5.3 审核之后

按审核结论改；未审之前不要动 `parts/`。

### 5.4 收状态（每次改完都跑）

```powershell
"$S2M310" tools\gate_check.py --scene scenes\playroom --stage all
"$S2M310" tools\metrics_log.py --scene scenes\playroom --wave N --stage part --metric model_to_ref_median_px --value X --part <id> --note "..."
```

---

## 6. 已验证、不要重做的事实

**对齐 / 尺度**
- 该 ply 地面法向 `(-0.009,-0.916,-0.401)`，与 Y 轴差 22.9° → 必须任意旋转，轴交换无效。
- 选 `cand_00`（1 水平 / 6 垂直 / 81% 在平面上方），已写入 `scene_config.up_rotation`。
- 尺度共识 `0.3384`（墙面高度 ×2 + 足迹 ×1），足迹 ≈ 3.90×3.47m，净高 ≈ 2.71m。
- 该 ply **没有重建出天花板**（7k iteration），净高只能靠墙面跨度推。

**3DGS 数据约定**
- `rot_0..3` = (w,x,y,z)；`scale_*` 是 log；`opacity` 是 logit；
  `f_rest` 通道优先；SH→色 `0.28209479177387814*dc + 0.5`。
- 不做近裁剪，巨型高斯会把图糊成雾（该样本 9.2% 投影半径 >200px）。
- `c2w` 用 OpenGL 约定；转 gsplat `w2c = inverse(c2w @ diag(1,-1,-1,1))`，`viewmats` 必须 4×4。

**渲染**
- 参考渲染主路线 `tools/splat_render_gpu.py`（gsplat CUDA，约 5s/张）；CPU 兜底 `splat_render.py`。
- 双渲染器（gsplat ↔ Blender 代理）一致性已验证；**任何破坏它的改动都要重跑验证**。
- `blender_cam_render.py` 默认 `--exposure -1.5`（白墙会被推到 255，必须压）。

**自动化分割（精度只够出初值）**
- 16 机位环 → `--depth` → YOLO-World + SAM2 → 3D 聚类 → `refine_boxes --write`（只写 `detected_*`）。
- 精度 ±10–25cm；书架前脸 y 偏差可达 0.22m。
- `splat_analyzer`（medium，90 视角）51s 出 13 物体，同样只作清单/初值。

**测量（2026-12-04 落地，别再手量）**
- **平放物体**（地毯/泡沫垫/拼板）：参考图掩膜像素 + 射线∩`z=0` → 最小面积矩形。
  **不要用深度反投影**：平放物会沿视线被拉长（实测同一块地毯 1.5m → 2.8m）。
- **立体物体**（婴儿车/豆袋）：掩膜像素 + 深度反投影 → 分位数 3D 包围盒（±7cm）。
- 跨机位中心差须 ≤5cm。平放物还要检查原图可见外边界，两张掩膜可能共有相同的漏分或误分。
  `footprint_z0.py --boundary-points` 用原图地标检查足迹。立体物的 `fit_object.py --box3d` 报告
  各机位包围盒中心和跨机位差，新导出的点云另外记录掩膜是否触及画框。
- 俯视测量机位：`work/poses_measure.json`（`meas_floor_wide` / `meas_mats`），**不进** 8 个评审机位。
- 工具链：`segment_objects.py --dump-points/--dump-masks` → `point_segment.py`（SAM2 点/框提示）
  → `footprint_z0.py`（平放）/ `fit_object.py --box3d`（立体）→ `measure_audit.py`（机检）。
- YOLO-World 在**俯视图**上是分布外样本（900px 俯视图只出一个 0.04 置信度小框）→ 俯视测量用 SAM2 框提示。

---

## 7. 坑（会咬人的）

1. **PowerShell 会把中文参数写坏**（`--note "中文"` 变乱码）；用 `--note-file`。
2. `--up-vector=-0.009,...` **必须带等号**，否则 `-0.009` 被 argparse 当选项。
3. PowerShell 没有 heredoc；写 `.py` 文件再执行，或用 `@'...'@ | Set-Content -Encoding UTF8`。
4. **`pip install ultralytics` 会把 torch 换成 CPU 版**；完了要重装
   `torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu124`。
5. **门/帘子与墙同色 + 平光 = 看不见**：单独渲染能覆盖到正确像素，全场景却读不出来。
   要么加深材质、要么加门套/线脚制造边缘。
6. **定位「某个 part 到底在不在画面里」的最快手法**：
   `assemble_scene.py --only <zone>` 单区装配 + 同一机位渲染 + 数非背景像素。
   比在全场景里猜快得多（这次就是靠它确认门在正确位置、只是颜色太像）。
7. `assemble_scene.py` 语义待修：`parts_dir` 缺失会被记成「1 个模块装配失败」，应算配置错误。
8. 不要把 ply / blend / 渲染图提交进 git（`.gitignore` 已拦）。
9. **不要用 `--help` 之外的方式猜 CLI**：`splat_render_gpu.py` 的参数是
   `--out-dir` / `--unit-scale` / `--floor-units` / `--up-vector` / `--depth`。
10. **`renders/ref` 必须与 `poses.json` 同批**：2026-12-04 实测旧图与当前 poses 完全不同
    （8 张 mean 差 46–80），导致 part 指标整批失真——`east_wall` 45px→6px、`floor_items`
    28.9→7.0、`south_wall` 8.25→15.03。换机、改机位、改 `up` 后，先重渲 8 张再跑 review。
11. **量 y/z 用「射线与墙面求交」，不要直接用 splat 深度反投影**：该 ply 的期望深度有
    ±7cm 系统偏差（墙面应 x=1.71，实测 1.47–1.65）；射线与 `x=1.71` 平面求交后，
    门洞/挂画的 y、z 误差在 3–5cm 内，和 splat 本身模糊同量级。
12. **`codex_as_mcp` 会挂也会崩**：`spawn_agent` 可能几分钟无输出（返回
    `Tool execution interrupted`），也可能整个 MCP server 退出
    （`Connection closed ... exited with code 1`）并被从工具目录移除。
    派活要拆小、把验收命令写进 prompt；崩了直接人工接手，别反复重试。
13. **`measure_audit.py` 有明确能力边界**：它判「投影线是否落在 4px 内的**彩色**边」。
    条纹/拼块物体上平移一个条纹宽度、或整体缩 18% 都抓不到（边正好落在内部条纹上）。
    这类物体用**跨机位中心差 + 原图可见外边界地标**检查。通用落边检查适合门、线脚及盒体等边界唯一的特征。
14. **验收指标不能是「单方向 模型边→最近参考边」的中位数**：缺内容不扣分、
    任意纹理边都能蒙对、阈值还会被同一批数据校准（循环）。双向 + 逐物体 + 掩膜才可信，
    见 `TASKS.md` §K。

---

## 8. 命令速查

```powershell
# 参考图（米制，和模型同一坐标）
& "<s2m310 python>" tools\splat_render_gpu.py --ply scenes\playroom\data\splat.ply `
  --cameras scenes\playroom\work\poses.json --out-dir scenes\playroom\renders\ref `
  --unit-scale 0.3384 --floor-units -3.981096 "--up-vector=-0.009154,-0.915860,-0.401393" [--depth]

# 单区预览（定位问题用）
& "<blender>" -b --python template\assemble_scene.py -- --config scenes\playroom\scene_config.json --only east_wall --out "$env:TEMP\opencode\east_only.blend" --report "$env:TEMP\opencode\east_only.json" --skip-pack

# 整场景装配 + 审计
& "<blender>" -b --python template\assemble_scene.py -- --config scenes\playroom\scene_config.json --out scenes\playroom\scene.blend --report scenes\playroom\work\assemble_report.json --skip-pack
& "<blender>" -b scenes\playroom\scene.blend --python template\bvh_audit.py -- --json scenes\playroom\reviews\audit_geometry.json --shrink 0.002

# 模型渲染（对比用）
& "<blender>" -b scenes\playroom\scene.blend --python tools\blender_cam_render.py -- --cameras scenes\playroom\work\poses.json --out-dir "$env:TEMP\opencode\model" --samples 24

# 像素 + 深度 → 世界坐标（测尺寸首选）
& "<s2m310 python>" tools\measure_px.py --help

# 俯视测量参考图 + 深度（平放物体专用，不进评审机位）
& "<s2m310 python>" tools\splat_render_gpu.py --ply scenes\playroom\data\splat.ply `
  --cameras scenes\playroom\work\poses_measure.json --out-dir "$env:TEMP\opencode\meas_ref" `
  --unit-scale 0.3384 --floor-units -3.981096 "--up-vector=-0.009154,-0.915860,-0.401393" --depth

# 参考图侧分割（YOLO 在俯视图失效 → 用 SAM2 点/框提示）
& "<s2m310 python>" tools\segment_objects.py --scene scenes\playroom --poses scenes\playroom\work\poses.json `
  --renders-dir "$env:TEMP\opencode\depth_ref" --depth-dir "$env:TEMP\opencode\depth_ref" `
  --prompt "rug,stroller,play mat" --conf 0.10 --min-support 1 `
  --out "$env:TEMP\opencode\segments.json" --dump-points "$env:TEMP\opencode\pts" --dump-masks "$env:TEMP\opencode\masks_seg"
& "<s2m310 python>" tools\point_segment.py --poses scenes\playroom\work\poses_measure.json --view meas_floor_wide `
  --image "$env:TEMP\opencode\meas_ref\meas_floor_wide.png" --box-world=-1.45,-0.30,0.45,1.35 `
  --label rug --out-dir "$env:TEMP\opencode\masks_pt"

# 平放物：掩膜 + 射线∩z=0 → 世界矩形（交叉合并多机位）
"$S2M310" tools\footprint_z0.py --masks "$env:TEMP\opencode\masks_pt" --labels "rug,play_mat" `
  --poses scenes\playroom\work\poses_measure.json --views meas_floor_wide,meas_mats `
  --out scenes\playroom\work\measure_mats.json --evidence-dir scenes\playroom\reviews\evidence\measure

# 立体物：深度点云 → 最小面积矩形 + 3D 盒
"$S2M310" tools\fit_object.py --points "$env:TEMP\opencode\pts" --labels "stroller" --box3d `
  --views ref_west_corner,ref_overview_se --out scenes\playroom\work\measure_stroller.json `
  --evidence-dir scenes\playroom\reviews\evidence\measure

# 测量/建成几何的机检（投影回参考图，判断落边/出界/低对比）
"$S2M310" tools\measure_audit.py --scene scenes\playroom --spec scenes\playroom\work\spec_trim.json

# 逐物体双向结构检查（带证据图）
& "<blender>" -b scenes\playroom\scene.blend --python tools\render_obj_mask.py -- `
  --cameras scenes\playroom\work\poses.json --objects "Floor_Rug*" --tag Floor_Rugstar --out-dir "$env:TEMP\opencode\masks"
"$S2M310" tools\structure_check.py --scene scenes\playroom --model-dir "$env:TEMP\opencode\model" `
  --mask-dir "$env:TEMP\opencode\masks" --groups "Floor_Rug*,West_Stroller*"

# 闸门 / 指标
"$S2M310" tools\gate_check.py --scene scenes\playroom --stage all
"$S2M310" tools\metrics_log.py --scene scenes\playroom --show
```

---

## 9. 待确认（需要人决定）

| # | 事项 | 状态 / 默认 |
|---|---|---|
| 1 | 东墙储物间门要不要建 | ✅ 已建（2026-12-04） |
| 2 | `part` 闸门的 5px/30% 阈值是否放宽 | ✅ 已定：阈值不动，**改 `shell` 评审口径**（整场景评审，§M7） |
| 3 | 是否继续用 playroom 夹具 | 是；真 Brush ply 到手再复验 |
| 4 | 什么时候开始写 skill | **等人工审核 3D 模型之后**；流程已端到端跑通（八项闸门全绿），可以进入 skill 封装 |
| 5 | 审核结论：哪些必须改 / 哪些可以接受 | **待用户给**（当前唯一阻塞项） |

---

## 10. 测量规程（硬规则，别再犯）

见 `AGENTS.md` §9，摘要：
1. **先定深度，再定 x/z**；平面值写进常量并注明来源。
2. 禁止在缩放/裁剪图上读像素；坐标空间必须显式。
3. 一次只验一个特征（3–4× 局部 + 一条投影线）。
4. `median` / `coverage` 只做回归，不做验收叙事。
5. 常量必须带溯源（哪张图、哪个特征、是否人工判读）。
6. 能读深度就不假设平面（`measure_px.py`）。
7. 视觉判断交给人，一次一个，先给图路径。
8. **对位置/体积至少 3 个完整视角**（正面+侧面+总览），3 张框都贴合才算过；见 `AGENTS.md §9.9`。
