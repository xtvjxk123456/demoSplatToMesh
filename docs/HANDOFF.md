# 交接文档（HANDOFF）

> 用途：换机器继续时**先读这一份**，再按需读 `AGENTS.md` / `docs/PLAN.md` / `docs/ENV_NOTES.md` / `docs/TASKS.md`。
> 最后更新：2026-12-03，提交 `aac5770`（已推到 `origin/main`，工作区干净）。
> 本文件只记「现状、下一步、坑」；阶段规格在 PLAN，环境实测在 ENV_NOTES。

---

## 0. 一句话现状

`scenes/playroom` 已经**建出了一个完整的房间**：7 个 part 模块、117 个物体、
`bvh_audit` 0 相交，闸门 `alignment / inventory / partition / assemble / audit / converge` 全过，
**`part` 未过**（4/7 通过：north_wall、south_wall、west_wall、stairs，见 §3）。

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
python tools\bootstrap_env.py --check-only
#    缺什么补什么；离线机加 --wheels D:\wheels

# 4) 重生成 8 张参考图（renders/ 被 gitignore，必须重建）
& "<s2m310 的 python.exe>" tools\splat_render_gpu.py `
  --ply scenes\playroom\data\splat.ply `
  --cameras scenes\playroom\work\poses.json `
  --out-dir scenes\playroom\renders\ref `
  --unit-scale 0.3384 --floor-units -3.981096 `
  "--up-vector=-0.009154,-0.915860,-0.401393"

# 5) 装配 + 审计，确认和交接时一致（应为 7 modules / 117 objects / 0 overlaps）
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

## 3. 闸门与产物（2026-12-04 实测，参考图已与 poses 对齐）

```
[PASS] alignment
[PASS] inventory
[PASS] partition
[FAIL] part
   - part_east_wall.json  中位误差  6.00px > 5.00px，2px 覆盖 22.5% < 30.0%
   - part_floor_items.json 中位误差 6.06px > 5.00px，2px 覆盖 29.8% < 30.0%
   - part_shell.json      中位误差  8.11px > 5.00px，2px 覆盖 20.0% < 30.0%（口径问题，见 TASKS §M4）
[PASS] assemble
[PASS] audit
[PASS] converge
```

- 过 `part` 的四个：`north_wall` **1.71px / 58.8%**、`south_wall` **1.50px / 69.0%**、
  `west_wall` **4.30px / 33.1%**（婴儿车按实测 0.59×0.81×0.94 重建）、
  `stairs` **3.80px / 31.9%**（codex：楼梯改白漆 + 木踏板 + 房间侧护墙板）。
- `south_wall` 从 15.03px 降到 1.50px 的原因（2026-12-04）：
  1. 门扇整体偏 −0.036m —— 之前把**世界系**读数直接写进 part 的**本地系**，忽略了
     `SCENE_ROOT` 的 `room_yaw_deg=-1.2°`（差 `sin(1.2°)×1.69=0.0354m ≈ 12px`）。
     像素射线要在反向转 +1.2° 后的本地系里与 `y=-1.67` 平面求交。
  2. 参考图这扇门**没有凸出门套**：45mm 的 +X 竖贴脸/上贴脸外缘在参考图里检测不到，
     单条边就贡献 22~25px。删除后门扇本体中位误差 **1.0px**。
- `stairs` 从 4.24px / 28.9% 降到 **4.06px / 29.3%**（2026-12-04）：
  `Stairs_Skirt` 原来凸出墙面 3.5cm，+X 端面在 `ref_south_shelves` 里形成整高硬边
  （模型 ~913 像素 vs 参考 ~51 像素的弱边）；改成 4mm 厚、离墙 5mm 的贴墙板后深度边消失。
- `shell` 5.42px 的主因**不是几何位置错**：`Shell_Wall_South` 世界 x 从 0.37 起、
  本地 `STAIR_X1=0.41`，反投影到参考图 u=740 恰是 local x=0.410（一致）。
  真正原因是 **shell 单独渲染**（`part_aabb` 对 shell 用 `only="shell"`），它的地板远端边、
  走廊短段端面、墙角在参考图里都被楼梯/家具挡住或对比太软 → 模型有硬边、参考没有。
  它的中位数是 8 机位里第 4/5 个的平均（5.00 和 5.83），把 `ref_north_stairs` 从 5.83
  降到 <5.0 就能过，但那条边是低对比地板线，不建议硬凑。
- `west_wall` 5.26px 的最大误差是**婴儿车**：参考图是复杂推车，模型是一个灰盒子
  （`ref_overview_se` 该区域 med≈40px）；衣柜本身对得很好。
- `east_wall` 从 45px 降到 6.00px（补了第二扇门）。剩余误差是储物间门/贴脸的边沿
  在 `ref_south_shelves` 里沿 y 向约差 5cm，需要按该机位重测端点。
- `floor_items` 7.04px 是多物体 part 的裁剪口径问题（AABB 跨多个散落物体）。
- 共同规律：过不了的基本是「模型硬边 vs 参考图被遮挡/对比很软的边」或「复杂物体简化为盒子」。
  南门/楼梯裙板都是删掉或收薄多余硬边就过；复杂物体需要补真几何。
- **2026-12-04 之前的 part 指标全部作废**：`renders/ref` 里的 8 张图与当前 `poses.json` 不是同一批，
  旧数值（shell 5.83 / south 8.25 / stairs 4.06 / west 5.46 / floor 28.93）不可比。

产物规模：`assemble_report` **117 objects**，`audit_geometry` 70 meshes / **0 findings**，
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

## 5. 接下来做什么（按顺序）

### 5.1 东墙第二扇门（储物间）——✅ 2026-12-04 已完成

东墙有**两扇门**：
- 带亮窗 + 帘子的门厅门（`y 0.55…1.37`，顶 2.27）——`east_wall.py`；
- 南端储物间平板门——`seams.EAST_STORAGE_DOOR_Y = (-1.69, -1.02)`、洞顶 2.08，
  门扇顶 2.03，把手 `(y,z)=(-1.06,1.05)`，门上方挂画 `y -1.52…-0.98 / z 2.10…2.23`。

实现方式：`seams.py` 加常量 → `shell.py` 东墙切第二洞 → `east_wall.py` 建门扇/门套/把手/挂画。
建模代码由 codex MCP 子代理写（见 `AGENTS.md` §4.4），数值与参考图核对由主会话做。

> HANDOFF 旧版写的 `y −1.44…−1.07` 实测是**挂画**的范围，不是门洞；门洞已按
> `ref_east_window` 像素射线与 `x=1.71` 求交重测。

### 5.2 逐张过 8 张参考图 —— ✅ 2026-12-04 已完成

8 张全部过完（含之前没看的 `ref_south_desk` / `ref_west_corner` / `ref_overview_se` /
`ref_overview_nw`），清单见 **`TASKS.md` §J**。结论：没有「整件漏建」，
问题是大面积错误材质/内容（楼梯整块木色、两块垫子都建错、婴儿车是灰盒子、走廊纯黑）
+ 面层细节（无踢脚线/天花线脚、无贴纸和画框）。

### 5.3 按清单补细节

按 `TASKS.md` §J 的 J1 → J2 → J3 顺序；J4 里的量测先做完再建。
注意 §J5：`shell` 的改动会同时改变边，必须每次实测指标，不能只凭「应该更好」。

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
10. **`renders/ref` 必须与 `poses.json` 同批**：2026-12-04 实测旧图与当前 poses 完全不同
    （8 张 mean 差 46–80），导致 part 指标整批失真——`east_wall` 45px→6px、`floor_items`
    28.9→7.0、`south_wall` 8.25→15.03。换机、改机位、改 `up` 后，先重渲 8 张再跑 review。
11. **量 y/z 用「射线与墙面求交」，不要直接用 splat 深度反投影**：该 ply 的期望深度有
    ±7cm 系统偏差（墙面应 x=1.71，实测 1.47–1.65）；射线与 `x=1.71` 平面求交后，
    门洞/挂画的 y、z 误差在 3–5cm 内，和 splat 本身模糊同量级。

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
