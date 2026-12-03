# 交接文档（HANDOFF）

> 用途：换机器继续时**先读这一份**，再按需读 `AGENTS.md` / `docs/PLAN.md` / `docs/ENV_NOTES.md` / `docs/TASKS.md`。
> 最后更新：2026-12-03，提交 `aac5770`（已推到 `origin/main`，工作区干净）。
> 本文件只记「现状、下一步、坑」；阶段规格在 PLAN，环境实测在 ENV_NOTES。

---

## 0. 一句话现状

`scenes/playroom` 已经**建出了一个完整的房间**：7 个 part 模块、73 个物体、
`bvh_audit` 0 相交，闸门 `alignment / inventory / partition / assemble / audit` 全过。
**`part` 与 `converge` 未过**（见 §3），这也是下一轮要处理的事。

不是空管线——是可以渲出图的模型；但「逐件对参考图」的精度还没做完。

---

## 1. 换机五步（照做即可）

```powershell
# 1) 拉代码
git pull

# 2) 重下测试 ply（.gitignore 忽略 *.ply，不会随仓库过来）
curl.exe -L --fail -o scenes\playroom\data\splat.ply "https://huggingface.co/datasets/Voxel51/gaussian_splatting/resolve/main/FO_dataset/playroom/point_cloud/iteration_7000/point_cloud.ply"

# 3) 体检环境
python tools\bootstrap_env.py --check-only
#    缺什么补什么；离线机加 --wheels D:\wheels

# 4) 重生成 8 张参考图（renders/ 被 gitignore，必须重建）
& "<s2m310 的 python.exe>" tools\splat_render_gpu.py `
  --ply scenes\playroom\data\splat.ply `
  --cameras scenes\playroom\work\poses.json `
  --out-dir scenes\playroom\renders\ref `
  --unit-scale 0.3384 --floor-units -3.981096 `
  "--up-vector=-0.009154,-0.915860,-0.401393"

# 5) 装配 + 审计，确认和交接时一致（应为 7 modules / 73 objects / 0 overlaps）
& "<blender.exe>" -b --python template\assemble_scene.py -- --config scenes\playroom\scene_config.json --out scenes\playroom\scene.blend --report scenes\playroom\work\assemble_report.json --skip-pack
& "<blender.exe>" -b scenes\playroom\scene.blend --python template\bvh_audit.py -- --json scenes\playroom\reviews\audit_geometry.json --shrink 0.002
```

> 第 4 步的 `.npy` 深度图（`--depth`）是**临时产物**，之前放在 `%TEMP%\opencode\depth_ref\`，需要时重渲。
> 分割权重（`yolov8s-worldv2.pt` / `sam2_b.pt` / `FastSAM-s.pt` / `weights/clip/`）也被 gitignore，跑分割前要重新下载。

---

## 2. 两台机器的差异（照 `AGENTS.md` §3，先探测不要照抄）

| 项 | 当前机（C 盘） | 另一台（D 盘） |
|---|---|---|
| 仓库 | `C:\code\splat_to_model` | `D:\Code\demoSplatToMesh` |
| Blender | 5.2.2 `C:\software\blender-5.2.2-windows-x64\blender.exe` | 5.3.0 `D:\software\blender-5.3.0-windows-x64\blender.exe` |
| 图像/闸门 Python | Anaconda 3.13（PATH 上的 `python`） | 项目 `.venv` 3.10 |
| 渲染/分割 Python | `C:\Users\net02\AppData\Local\miniconda3\envs\s2m310\python.exe` | 同样是 conda `s2m310`，路径不同 |
| GPU | RTX 3060 12GB（sm_86） | RTX 5060（sm_120） |
| torch / gsplat | 2.4.1+cu124 / 1.5.3+pt24cu124 | 2.7.1+cu128 / 1.5.3 源码编译 |

**两套解释器不能混用**：`tools/*.py`（切片、闸门、像素测量）用系统 Python / `.venv`；
`splat_render_gpu.py`、`segment_objects.py` 必须用 `s2m310`（gsplat 只在 cp310 + CUDA 里）。
两台 Blender 都**没有 3DGS 导入**，别浪费时间升级。

---

## 3. 闸门与产物（2026-12-03 实测）

```
[PASS] alignment
[PASS] inventory
[PASS] partition
[FAIL] part
   - part_shell.json      中位误差 5.83px > 5.00px，2px 覆盖 28.5% < 30.0%
   - part_south_wall.json 中位误差 8.25px > 5.00px，2px 覆盖 17.0% < 30.0%
   - part_stairs.json     2px 覆盖 29.2% < 30.0%
   - part_west_wall.json  中位误差 5.46px > 5.00px，2px 覆盖 29.3% < 30.0%
[PASS] assemble
[PASS] audit
[FAIL] converge
   - work/metrics.jsonl 不存在
```

- `part_north_wall` / `part_east_wall` 已过。
- `part` 的四个失败**都是「模型轮廓 vs 参考图」的偏差**，不是崩溃；南墙 8.25px 最差。
- `converge` 只是没跑过 `metrics_log.py`，补一次记录即可。

产物规模：`assemble_report` 73 objects，`audit_geometry` 65 meshes / **0 findings**，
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
| `parts/floor_items.py` | 泡沫垫 0.25m 方格、儿童桌+2 椅、黄/红豆袋、3 盏吊灯 |
| `parts/materials.py` | 全部材质（含 `toy.*` 色板） |

关键常量：`unit_to_m=0.3384`、`floor z=0`、`ceiling z=2.714`、`room_yaw_deg=-1.2`、
墙位 `WEST -2.177 / EAST 1.71 / SOUTH -1.69 / NORTH 1.72`、墙厚 `0.06`。
`room_yaw_deg=-1.2` 会让 AABB 比盒子大 3~4cm —— **不是 bug**。

---

## 5. 接下来做什么（按顺序）

### 5.1 补东墙第二扇门（储物间）——最明确的一个缺口

东墙其实有**两扇门**：
- 带亮窗 + 帘子的门厅门（`y 0.55…1.37`，顶 2.27）——**已建**；
- 平板门 + 上方小黑板（实测 `y −1.44…−1.07`，`x=1.71`）——**没建**。

在 `seams.py` 加成第二组常量，`shell.py` 东墙再切一段，`east_wall.py` 建门扇 + 小黑板。

### 5.2 逐张过 8 张参考图，出一张「遗漏清单」再动手

上一轮的问题是**只看了 2 张图就下结论**，`ref_north_door` / `ref_east_window` 几乎没看，
导致整扇门漏掉。这次先把 8 张逐张过完，列成清单，再按清单改代码。

### 5.3 按清单补细节

已知待办：墙贴纸/画框（平面片）、显示器造型、桌面材质、儿童层架的 16cm 偏差（见 `TASKS.md` §H）。

### 5.4 收状态

```powershell
python tools\review_part.py ...   # 或按 part 逐个
python tools\gate_check.py --scene scenes\playroom --stage all
python tools\metrics_log.py --scene scenes\playroom --append ...
```

然后给用户看对比图（左参考 / 右模型）。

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

# 闸门 / 指标
python tools\gate_check.py --scene scenes\playroom --stage all
python tools\metrics_log.py --scene scenes\playroom --show
```

---

## 9. 待确认（需要人决定）

| # | 事项 | 默认 |
|---|---|---|
| 1 | 东墙储物间门要不要建 | 建（参考图里明确有） |
| 2 | `part` 闸门的 5px/30% 阈值是否放宽 | 不放宽，先按现在的结果找原因 |
| 3 | 是否继续用 playroom 夹具 | 是；真 Brush ply 到手再复验 |
| 4 | 什么时候开始写 skill | 场景补到「能拿出去看」之后再写 |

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
