# 交接文档（HANDOFF）

> 用途：换一台机器继续开发时，**先读这一份**，再按需读 `AGENTS.md` / `docs/PLAN.md` / `docs/ENV_NOTES.md`。
> 本文件只记录「现状、待定、下一步、踩过的坑」，不重复阶段规格（那在 PLAN 里）。
> 最后更新：2026-12-02，提交 `23a91c0`

---

## 0. 一句话现状

**渲染链路与对齐/尺度判定已经打通并实测**，但还没跑完 P2-A→P2-C 的端到端；
尺度数值已算出候选（0.3384，3 票支持）但**尚未写进标定**；`inventory`、`refviews`、8 个 skill 都还没做。

代码全部入库，**测试资产（ply、渲染图、标定 json）都在 `%TEMP%`，不入库**——换机要重建（见 §5）。

---

## 1. 项目目标与硬约束

把「一个真实房间的 3DGS 模型」变成「可编辑、可渲染、可动画、无穿模的 Blender 场景」，
以磁盘文件为契约，多个 opencode skill 分工。

**硬约束（决定了架构）**：运行时唯一能拿到的输入是**一个 Brush 导出的 3DGS `.ply`**。
没有 `transforms.json`、没有原始照片、没有 COLMAP 点云。由此：
- 参考图只能由 splat 自身渲染得到；
- 米制尺度未知（up-to-scale），必须几何推定 + 人工确认；
- 上方向未知，且可能是任意朝向（实测偏差 22.9°，不是轴交换能解决的）；
- 细节判读必须诚实降级（没有原始拍摄位姿，新视角会糊）。

**质量要求**：不许偷懒（每个结论要有实测或可复现验证）、不重复造轮子（优先 gsplat / Blender / 上游工具）、
闸门必须机检、评审证据必填。详见 `AGENTS.md` §5。

---

## 2. 已落地（按提交）

| 提交 | 内容 |
|---|---|
| `9ae7ecd` | git 初始化、`.gitignore` / `.gitattributes`、`docs/PLAN.md` |
| `8c7f27e` | `AGENTS.md`、`docs/ENV_NOTES.md`、渲染链路初版（preview / render_gpu / render_cpu / blender_cam_render） |
| `d96439a` | `ply_io.py`、任意上方向旋转、`detect_scale.py`、`bootstrap_env.py`、预览工具重写 |
| `81f3901` | PLAN 增加 P2-A2 对齐阶段（含 4 条机检闸门） |
| `557358f` | `orient_candidates.py`、`set_up.py`、`gate_check.py`、`metrics_log.py`、5 个上游工具抄入+打补丁、场景模板 |
| `23a91c0` | `detect_scale.py` 多锚点共识 + 墙面高度锚点 |

### 文件职责

| 文件 | 作用 |
|---|---|
| `tools/ply_io.py` | 共享纯 numpy 层：ply memmap、任意上方向旋转（Rodrigues）、RANSAC 多平面、对齐闸门 |
| `tools/orient_candidates.py` | 枚举候选朝向，每个渲 TOP+FRONT，附机检信号 → `orientation_candidates.json` |
| `tools/set_up.py` | 把选定的上方向写进 `calibration.json`（`--pick` / `--up-vector` / `--rotation-file`） |
| `tools/detect_scale.py` | 多锚点尺度共识：墙面高度 / 天花 / 桌面 / 足迹 → 聚类投票 |
| `tools/splat_render_gpu.py` | **参考图主路线**（gsplat CUDA），支持 `--up-vector` |
| `tools/splat_render.py` | 无 GPU 兜底（numba CPU），自带 `--selftest` |
| `tools/splat_preview.py` | 八面体代理进 Blender，粗对齐用；`--up auto` 判不准会**主动失败** |
| `tools/blender_cam_render.py` | 用同一相机参数在 Blender 渲代理图，做双渲染器一致性验证 |
| `tools/gate_check.py` | 7 阶段闸门（alignment/inventory/partition/part/assemble/audit/converge） |
| `tools/metrics_log.py` | `work/metrics.jsonl` 追加/覆盖，带趋势输出 |
| `tools/bootstrap_env.py` | 幂等环境初始化（在线 / `--wheels` 离线） |
| `template/*` | 上游 5 工具（已打补丁）+ `scene_helpers.py` + `gates.json` |
| `scenes/_template/` | 场景配置模板 + parts 契约说明 |

---

## 3. 已验证的关键事实（不要重做）

**环境**
- Blender **5.3.0 LTS**（`D:\software\blender-5.3.0-windows-x64\blender.exe`）**没有 3DGS 导入**。
  把 3DGS ply 拖进去**不报错**，但得到 0 面 0 材质的空壳（实测 4 顶点 / 0 面）。原生导入需 5.3+。
- gsplat 预编译 wheel **只有 cp310**，所以必须 conda Python 3.10；本机**无 nvcc**，源码 JIT 必失败。
- wheel 真地址在 **GitHub Releases**；`https://docs.gsplat.studio/whl/gsplat/` 只是索引页，直接拼域名会 404。
- Brush CLI **只能训练不能渲染**（源码：`Only training is supported in the CLI`）。
- 实测版本：torch `2.4.1+cu124`、gsplat `1.5.3+pt24cu124`、RTX 3060 12GB。
- 性能：149 万高斯渲 900×900 约 **5 秒**（含加载）。

**3DGS 数据约定**
- `rot_0..3` = **(w,x,y,z)**；`scale_*` 是 **log**；`opacity` 是 **logit**；
  `f_rest` 按**通道优先**（`f_rest[c*15+j]`）；SH→色 `0.28209479177387814*dc + 0.5`。
- 若不做近裁剪，巨型高斯（该样本 9.2% 的投影半径 >200px）会把整张图糊成雾。

**对齐（重要）**
- 该 playroom 的地面法向是 `(-0.009, -0.916, -0.401)`，**与 Y 轴差 22.9°** → 轴交换无效，必须任意旋转。
- 单平面 RANSAC **不稳定**：全量点云命中的面 ≠ 品相好的子集命中的面（地面 vs 墙面）。
- 机检闸门有效：`cand_02` 被判「上下颠倒」、`cand_03` 被判「墙当地面」（0 水平面 / 7 垂直面）并拒绝。
- `cand_00` 通过（1 水平面 / 6 垂直面 / 81% 质量在平面上方），
  且用 gsplat 从室内 1.6m 平视复核：**地板在下、天花在上、墙竖直**，书架/书桌/显示器/贴纸/地垫全部可辨。
- `cand_00` 旋转矩阵（已写入临时 `calibration.json`）：
  ```
  [ 0.999860, -0.014006,  0.009154]
  [-0.014006, -0.401253,  0.915860]
  [-0.009154, -0.915860, -0.401393]
  ```

**尺度（未定稿）**
- 该 ply **没有重建出天花板**（水平面只有地面 h=0.049、h=0.210 units），
  所以改用**墙面垂直跨度**当房间高度锚点。
- 实测：墙面跨度 `8.009 / 7.918 / 7.421 / 7.381 units`；足迹 `11.546 × 10.249 units`；floor_z `-3.9811 units`。
- 共识聚类：`0.3384 (3 票: wall×2 + footprint×1)`、`0.3824 (2)`、`0.2962 (2)`、`0.4391 (1)`。
- 取 0.338 时：足迹 ≈ **3.90 × 3.47 m**，净高 ≈ **2.71 m** —— 对小游戏室合理。

**双渲染器一致性**：同一 `(eye,target,fov,res)` 下，gsplat 与 Blender 代理渲染构图/遮挡一致。
这是 `edge_compare` 成立的前提，任何改动若破坏它必须重跑验证。

---

## 4. 测试夹具（本地临时，不在仓库）

- 路径：`scenes/playroom/data/splat.ply`（354 MB，149 万高斯；`.gitignore` 已忽略 `scenes/*/data/`）
  - 本机来源：手动下载到 `C:\Users\zxq\Downloads\point_cloud.ply` 后复制进场景目录
  - 旧机路径是 `%TEMP%\opencode\playroom_7000.ply`，**没有随仓库迁移**
- 来源：HuggingFace `Voxel51/gaussian_splatting` 的 `FO_dataset/playroom/point_cloud/iteration_7000/point_cloud.ply`
- **它不是 Brush 产物**，只是格式一致的官方 3DGS 输出；真 Brush 模型到手后必须复验。
- 授权：仓库标 apache-2.0，但底层是 Mip-NeRF 360 场景 → **仅本地测试，不入库、不随交付分发**。
- 换机重下：
  ```
  curl.exe -L --fail -o playroom_7000.ply "https://huggingface.co/datasets/Voxel51/gaussian_splatting/resolve/main/FO_dataset/playroom/point_cloud/iteration_7000/point_cloud.ply"
  ```
- `%TEMP%\opencode\work\` 下还有：`calibration.json`（cand_00 标定）、`scale.json`（尺度共识）、
  `gate_alignment.json`、`metrics.jsonl`；`%TEMP%\opencode\orient\` 下有候选图与 `candidates.json`。
  **这些都不入库**，换机按 §6 的命令重建。

---

## 5. 新机器上第一步：重建环境

```powershell
cd D:\Code\demoSplatToMesh
.\.venv\Scripts\python.exe tools\bootstrap_env.py --check-only   # 先体检
.\.venv\Scripts\python.exe tools\bootstrap_env.py                # 缺什么补什么（在线）
# 离线机器：先把 wheels 目录拷过来，再
.\.venv\Scripts\python.exe tools\bootstrap_env.py --wheels D:\wheels
```

`.venv` 不存在时先建（本机用独立 Python 3.10.9，不依赖 PATH 里的 `python`）：

```powershell
C:\Users\zxq\AppData\Local\Programs\Python\Python310\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple numpy scipy pillow numba
```

预期输出包含：`torch 已满足: 2.7.1+cu128`、`gsplat 已满足: 1.5.3`、
`CUDA 内核: NVIDIA GeForce RTX 5060 ...`（**看的是"CUDA 内核"这行，不是 `is_available()`**）。

注意：
- 若新机器 **Blender 路径不同**，改 `AGENTS.md` §3 与 `docs/ENV_NOTES.md` 里记录的路径；
  `tools/*.py` 本身不硬编码 Blender 路径（由命令行调用）。
- `.venv` 需要 numpy / scipy / pillow / numba；渲染必须用 conda `s2m310` 的解释器。
- 显卡是 **Blackwell（sm_120+）** 时，`bootstrap_env.py` 只装 torch cu128 并给出诊断，
  **不会自动源码编译 gsplat**——这一步照 `docs/ENV_NOTES.md` §2.1 的批处理做一次，再用 `--check-only` 复查。

---

## 6. 待确认（需要人决定，按重要性）

| # | 事项 | 当前状态 | 我的建议 / 默认 |
|---|---|---|---|
| 1 | **尺度取哪个值** | 共识 cluster `0.3384` 票最多（3 票） | 取 `0.3384`（1 unit = 0.3384 m）；若你不认可"净高 2.6~2.8m"这个前提，改 `--choose` |
| 2 | 目标场景是否就用 playroom | 是临时夹具，非 Brush 产物 | 先用它跑通流程；真 Brush ply 到手再复验对齐/尺度 |
| 3 | inventory 的命名与粒度 | 未开始 | 先按"大件"（书架/书桌/椅/地垫/沙发）出草稿，命名需你确认后才算数 |
| 4 | 多 zone 是否并行建模 | 未开始 | **先串行 2 个 zone** 验证闭环，再开并行 |
| 5 | 离线交付的 wheels 目录 | 未准备 | `bootstrap_env.py --wheels` 已支持；交付时把 wheels 与仓库一起带 |
| 6 | 是否升级 Blender 到 5.3+ | **已升级到 5.3.0，实测仍无原生 3DGS 导入** | 升级不解决问题（见 ENV_NOTES §1）；参考图继续走 gsplat |

---

## 7. 接下来要做的（按顺序，可直接照做）

### 7.1 定稿尺度 → 写场景配置（下一步就做这个）

```powershell
$T="$env:TEMP\opencode"
# 1) 选定尺度并记录
python tools\detect_scale.py --ply "$T\playroom_7000.ply" --calib "$T\work\calibration.json" `
    --out "$T\work\scale.json" --choose 0.3384
# 2) 建场景目录并写 scene_config.json（把 cand_00 的 rotation 与 unit_to_m 填进去）
#    参考 scenes\_template\scene_config.json；路径指向 $T\playroom_7000.ply
# 3) 闸门
python tools\gate_check.py --scene scenes\playroom --stage alignment
```

`scene_config.json` 需要新增/填写的关键字段：
```json
"coordinate_system": {
  "up_rotation": [[0.999860,-0.014006,0.009154],[-0.014006,-0.401253,0.915860],[-0.009154,-0.915860,-0.401393]],
  "unit_to_m": 0.3384,
  "support_datums_z": { "floor": 0.0, "ceiling": 2.71 }
}
```

### 7.2 给渲染器加 `--unit-scale`（阻塞参考图）

模型将以**米**为单位建模，而 splat 是 ply 单位。必须让参考渲染也按米出图，否则 `edge_compare` 两边尺度不一致：
- 在 `tools/splat_render_gpu.py` 的 `load_splats` 里对 `means` 和 `scales` 同乘 `unit_to_m`（四元数不用改）。

### 7.3 P2-B 清点

- 用 `splat_render_gpu.py` 出若干广角 + 俯视渲染（米制），人工清点；
- 写 `scenes/playroom/work/inventory.json`（字段见 `docs/PLAN.md` §4.3）；
- **显式登记 artefacts**（阴影/反射/floater），否则后续 agent 会照着光影造几何；
- 过 `gate_check.py --stage inventory`。

### 7.4 P2-C 参考视图

- 自定机位（没有 transforms.json）：写 `work/poses.json`；
- `splat_render_gpu.py --cameras work/poses.json --out-dir renders/ref`；
- 后续 `edge_compare --batch` 用同一批机位比模型。

### 7.5 单件建模闭环（P2-D→E）

- 分区写 `work/partition.json` / `ownership.json` / `parts/seams.py` / `parts/materials.py`；
- 一个 zone 一个 `parts/<zone>.py`，`build(root, cfg)`；
- `assemble_scene.py --only <zone> --out work/preview_<zone>.blend` 单区预览；
- `edge_compare.py --batch` 出指标，写 `reviews/part_<zone>.json`。

### 7.6 之后

拼装（P2-F）→ 四类审计（P2-G）→ 修复波与收敛（P2-H）→ 最后才写 8 个 `SKILL.md`（**流程跑通后再封装**，这是你定的顺序）。

---

## 8. 已知缺陷与坑（会咬人的）

1. **PowerShell 传参会破坏中文**：`--note "中文"` 会变乱码。用 `set_up.py --note-file xxx.txt`。
2. **`--up-vector=-0.017,...` 必须用等号**：否则 `-0.017` 被 argparse 当成选项。
3. **PowerShell 不支持 heredoc**（`<<'PY'`）；写脚本文件再执行。
4. **`assemble_scene.py` 语义待修**：`parts_dir` 不存在会被记为「1 个模块装配失败」，
   应改为「配置错误」。当前靠目录里放占位文件绕过。
5. **`splat_preview.py --up auto` 在脏数据上会主动失败**（这是设计，不是 bug）：
   要求人给 `--up Y|Z|plane` 或 `--up-vector`，并用 `--ortho-views` 确认。
6. **天花板缺失是夹具问题，不是工具问题**：该 ply 7k iteration 没有天花，所以净高靠墙面跨度推。
   真 Brush 产物若有天花，`detect_scale` 会自动多一个锚点，共识更强。
7. **不要把 ply / blend / 渲染图提交进 git**：`.gitignore` 已拦，测试资产放 `%TEMP%`。

---

## 9. 命令速查

```powershell
# 环境
python tools\bootstrap_env.py [--check-only|--wheels DIR]

# 朝向候选（需要 Blender）
& "D:\software\blender-5.3.0-windows-x64\blender.exe" -b --python tools\orient_candidates.py -- `
  --ply data\splat.ply --out-dir work\orient --json work\orientation_candidates.json --top-k 4

# 写入选定朝向
python tools\set_up.py --calib work\calibration.json --candidates work\orientation_candidates.json --pick 0

# 尺度
python tools\detect_scale.py --ply data\splat.ply --calib work\calibration.json --out work\scale.json [--choose 0.3384]

# 参考渲染（conda 环境）
& "$env:USERPROFILE\miniconda3\envs\s2m310\python.exe" tools\splat_render_gpu.py `
  --ply data\splat.ply "--up-vector=<nx,ny,nz>" --out ref.png --eye 0,-4,0.4 --target 0,3,0.4 --fov-deg 65 --res 900

# 粗对齐预览 + 三视图
& "D:\software\blender-5.3.0-windows-x64\blender.exe" -b --python tools\splat_preview.py -- `
  --ply data\splat.ply --out work\preview.blend --up plane --ortho-views renders\survey --report work\preview.json

# 装配 / 审计 / 闸门 / 指标
& "D:\software\blender-5.3.0-windows-x64\blender.exe" -b --python template\assemble_scene.py -- --config scenes\x\scene_config.json --report work\assemble_report.json
& "D:\software\blender-5.3.0-windows-x64\blender.exe" -b scenes\x\scene.blend --python template\bvh_audit.py -- --json reviews\audit_geometry.json
python tools\gate_check.py --scene scenes\x --stage all
python tools\metrics_log.py --scene scenes\x --show
```
