# 环境事实与已知差异

本文件记录**实测**结论，不是推测。每条都带验证方式，便于复现。

---

## 1. Blender 5.3.0：仍然没有 3DGS 原生导入

| 项 | 实测值 |
|---|---|
| 版本 | 5.3.0 LTS，build 2026-11-10，`D:\software\blender-5.3.0-windows-x64\blender.exe` |
| 内置 Python | 3.13.13，numpy 2.3.4 |
| `bpy.ops` 中 splat/gaussian 相关算子 | **无**（遍历 `bpy.ops.{object,mesh,import_scene,scene,file,wm}` 无命中） |
| 内置 addon 中相关模块 | **无** |
| `wm.ply_import` 参数 | 全是通用 PLY 选项（`global_scale` / `forward_axis` / `up_axis` / `import_attributes` …），无任何高斯语义选项 |

本机另有 5.2.1（`D:\software\blender-5.2.1-windows-x64`），`wm.ply_import` 的算子签名与之相同。

**最容易踩的坑**：把 3DGS 的 `.ply` 拖进 Blender **不会报错**，`{'FINISHED'}` 正常返回，但你拿到的是一个 **0 面、0 材质**、只有孤立顶点的空壳对象（5.2.x 上实测：4 顶点 / 0 面 / 0 材质；5.3.0 未做拖拽实测，但算子层已确认无高斯语义）。高斯属性（`f_dc_*`、`opacity`、`scale_*`、`rot_*`）会被保留成**通用 mesh attribute**，但 Blender 不认识其语义。

→ 结论：**「导入成功」不等于「能用」**。上游 README 说 `3DGS 原生导入` 需要 5.3+，但 **5.3.0 实测仍无**；不要指望升级 Blender 解决，参考图还是走 gsplat。

处置方式（三选一，按保真度排序）：

1. **高保真**：`tools/splat_render_gpu.py`（gsplat CUDA），出图给 `edge_compare` 当参考侧。
2. **粗对齐**：`tools/splat_preview.py`，把高斯转成八面体代理进 Blender，用于位置/尺度/朝向的目视核对。
3. **人眼复核**：Brush 自带 viewer（可加载 `.ply` / `.compressed.ply`）。

---

## 2. 唯一 Python 环境（单环境策略，2026-12-06 起）

**本项目只允许一个 Python 环境：conda `s2m310`。禁止跨环境执行代码。**
图像、切片、闸门、渲染、分割、测量全部用同一个解释器；不要再起 `.venv`、系统 `python`
或 conda `py310` 跑本项目代码。唯一例外是需要 `bpy` 的 Blender 脚本，由 Blender 内置 Python 执行。

| 项 | 值 |
|---|---|
| 解释器 | `C:\Users\zxq\miniconda3\envs\s2m310\python.exe`（Python 3.10.22） |
| 依赖 | numpy 2.2.6 / scipy 1.15.3 / pillow 12.3.0 / numba 0.68.1 / torch 2.7.1+cu128 / torchvision 0.22.1+cu128 / ultralytics 8.4.228 / opencv-python 5.1.0.95 / gsplat 1.5.3（**源码编译**） |
| 锁文件 | `requirements.txt`（gsplat 不在里面，必须源码编译） |
| 自检 | `"$S2M310" tools/bootstrap_env.py --check-only`（退出码 0 才算可用） |
| 守卫 | `"$S2M310" tools/bootstrap_env.py --require`（解释器不对直接退出 3） |

**已废弃，不要再使用**：

- 项目 `.venv`（3.10.9）——旧文档把它当「工具链环境」；单环境后所有工具改用 s2m310，
  `.venv` 不再扩展。它缺 torch/ultralytics/opencv，本身也跑不了分割。
- conda `py310`（3.10.15，torch 2.4.1+cu124）——cu124 没有 sm_120 内核，本机跑不了；
  对应脚本 `scripts/remeasure_playroom_py310.sh` 已加拒绝运行的守卫。
- 系统 `python`——Windows 应用商店存根，不可用。

**为什么 gsplat 必须 cp310 + cu128 源码编译**（本机实测）：
gsplat 的 Windows 预编译 wheel 只有 **cp310**，且官方 **最高只到 `pt24cu124`**
（已核对 GitHub Releases v1.5.3 的资产列表：`win_amd64` 只有 pt24cu124 一个）。本机是
**RTX 5060 = Blackwell, compute capability (12, 0)**，cu124 的 SASS/PTX 不含 sm_120：
`torch.cuda.is_available()` 仍返回 `True`，但一跑 kernel 就报
`CUDA error: no kernel image is available for execution on the device`。
所以只能装 cu128 的 torch，再按 §2.1 源码编译 gsplat。

**装包铁律**（2026-12-06 两次实测翻车）：

- `pip install ultralytics` 会把 torch 换成 CPU 版 → 用 `--no-deps`，或装完立刻把 cu128 的 torch 装回；
- torchvision 必须与 torch 同代（2.7.1 ↔ 0.22.x）。实测 0.29.2 配 2.7.1 时 `import torchvision`
  就报 `operator torchvision::nms does not exist`，FastSAM 推理直接崩；
- 装完必须跑一次 `bootstrap_env.py --check-only`，它会真跑 CUDA kernel，不看 `is_available()`。

### 2.1 安装步骤（本机已验证）

```powershell
# 1) 建 3.10 环境（cp310 是硬约束）
C:\Users\zxq\miniconda3\Scripts\conda.exe create -n s2m310 python=3.10 -y

# 2) torch cu128：官方源在国内很慢，可用阿里云 wheel 镜像（3.27 GB）
& "$env:USERPROFILE\miniconda3\envs\s2m310\python.exe" -m pip install "torch==2.7.1+cu128" `
    -f https://mirrors.aliyun.com/pytorch-wheels/cu128/ -i https://pypi.tuna.tsinghua.edu.cn/simple

# 3) gsplat 源码编译（Windows 上四个条件缺一必失败，前两次就栽在这）
#    - 必须在 vcvars64.bat 环境里跑（cl.exe 要在 PATH）
#    - DISTUTILS_USE_SDK=1（否则 torch 直接抛 UserWarning 拒绝编译）
#    - 环境 Scripts 目录要在 PATH（找 ninja.exe，否则退化成慢速 distutils，且 C++ 标准不对）
#    - CUDA_HOME 指向 CUDA 12.8，TORCH_CUDA_ARCH_LIST=12.0 对应 sm_120
```

编译用的批处理（可复现，本机路径）：

```bat
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
set CUDA_HOME=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8
set TORCH_CUDA_ARCH_LIST=12.0
set MAX_JOBS=8
set DISTUTILS_USE_SDK=1
set MSSdk=1
set PATH=C:\Users\zxq\miniconda3\envs\s2m310\Scripts;%PATH%
cd /d <gsplat-1.5.3 源码目录>
"C:\Users\zxq\miniconda3\envs\s2m310\python.exe" -m pip install . --no-build-isolation
```

源码包可从 PyPI sdist 取（GitHub codeload 在本机被断流）：`gsplat-1.5.3.tar.gz`（4.6 MB）。

验证（**不能只看 `is_available()`**，必须真跑 kernel）：

```powershell
& "$env:USERPROFILE\miniconda3\envs\s2m310\python.exe" -c "import torch;print(torch.__version__, torch.version.cuda, torch.cuda.get_device_capability(0));a=torch.randn(512,512,device='cuda');print('matmul', float((a@a).sum()))"
# 2.7.1+cu128 12.8 (12, 0) / matmul 19646.328125
```

再用真实 ply 跑一次 `tools/splat_render_gpu.py`（会跑 gsplat 光栅化内核），能出图才算通。

### 2.2 RTX 5060（Blackwell / sm_120）适配清单 —— 2026-12-06 实测

**结论：需要专门适配，且已适配完毕。** 照搬 cu124 组合会「看起来能用、一跑就废」。

| 项 | 本机实测值 | 适配动作 |
|---|---|---|
| GPU | RTX 5060，**8151 MiB ≈ 8GB**，compute capability (12, 0)，driver 621.01 | 8GB 显存：多机位批量渲染必须串行，别并发 4 个 900px |
| CUDA toolkit | 12.8（`nvcc` V12.8.93；12.6 也在） | gsplat 用 `CUDA_HOME=...\v12.8` 编译 |
| torch | 2.7.1+cu128 | **不能装 cu124**：`is_available()` 会假阳性，kernel 报 `no kernel image is available` |
| torchvision | 0.22.1+cu128 | 必须与 torch 同代，否则 `torchvision::nms` 崩（FastSAM 分割不可用） |
| gsplat | 1.5.3 源码编译（`TORCH_CUDA_ARCH_LIST=12.0`） | Windows 无 cp310+cu128 wheel，只能编 |

**功能验收（都跑过，不是只看 import）：**

- torch CUDA kernel：`matmul` 真算，`get_device_capability(0) == (12, 0)`；
- torchvision：`from torchvision.ops import nms` 通过；
- FastSAM：`FastSAM-s.pt` 对 `ref_east_window.png` 推理出 29 个掩膜；
- gsplat：playroom（149 万高斯，353MB）渲 400×400 **5.2 秒**、coverage 100%，画面正常；
  900×900 约 5.4 秒（见 §5）。

**8GB 显存的实操建议**：深度图 / 参考图批量渲染按机位串行；`--res` 超过 900 前先估显存；
多个 Blender 渲染进程不要与 gsplat 同时跑。

**深度图生成（`--depth`）—— 已实测可用，但必须带齐标定参数：**

```bash
"$S2M310" tools/splat_render_gpu.py \
    --ply scenes/playroom/data/splat.ply \
    --cameras scenes/playroom/work/poses.json \
    --out-dir <dir> --depth \
    --up-vector=-0.009154,-0.915860,-0.401393 \
    --unit-scale 0.3384 --floor-units -3.9811
```

输出 `<id>_depth.npy`（float32，H×W），**单位米**，与 `poses.json` 的 `unit: "m"` 一致。
实测（2026-12-06）：`ref_north_stairs` 深度 **1.88–2.98 m**（中位 2.49），coverage 100%，出图正常。

三个参数缺一不可：`--up-vector`（scene_config 的 `up_rotation` 第三行）、`--unit-scale`
（= `unit_to_m`）、`--floor-units`（旋转后 ply 单位下的地面 z）。**只给 `--cameras` 而不给它们时**，
模型停在 ply 原始朝向/尺度，和米制相机对不上：成图错位、深度落在 3.2–8.1 的 ply 单位上。
`scripts/remeasure_playroom_s2m310.sh` 的 Step 1 目前漏了这三个参数（2026-12-06 发现），
修好之前不要拿它产出的 `depth_renders/` 做米制测量。

### 2.3 gsplat API 踩坑（1.5.3 实测）

- `viewmats` 必须是 **4×4**，传 3×4 会断言失败；
- `backgrounds` 的形状断言很别扭（`image_dims = means2d.shape[:-2]`）。**不要传 backgrounds**，渲完用 alpha 自己合成：`img + (1 - alpha) * bg`；
- 相机约定用 **COLMAP/OpenCV**（+Z 前、+Y 下）。我们的 `c2w` 是 OpenGL（-Z 前、+Y 上），所以 `w2c = inverse(c2w @ diag(1,-1,-1,1))`。

---

## 3. Brush 不能离线渲染

源码 `apps/brush-cli/src/lib.rs` 明确：

> `❌ Only training is supported in the CLI (try passing --with-viewer to view a splat)`

`brush <ply>` 走的是**训练**路径，不是渲染。所以不能拿 Brush 当参考图生成器；它只能作为训练器和查看器。

---

## 4. 3DGS .ply 的格式约定（读错就全错）

| 项 | 约定 | 读错的后果 |
|---|---|---|
| 旋转 | `rot_0..rot_3` = **(w, x, y, z)** | 椭球朝向乱转，表面糊成一片 |
| 尺度 | `scale_*` 是 **log 尺度**，需 `exp()` | 高斯大小差几个数量级 |
| 不透明度 | `opacity` 是 **logit**，需 sigmoid | 全透明或全不透明 |
| 颜色 | `f_dc_*` 为 SH 的 DC 分量；`f_rest_0..44` 按 **通道优先** 排布，即 `f_rest[c*15 + j]` | 颜色通道串位、视角相关效果丢失 |
| 上轴 | **随数据集而变**，不固定 | 俯视图直接是斜的（实测同一份数据 Y-up 看成垃圾、Z-up 才恢复平面图） |
| SH 颜色换算 | `0.28209479177387814 * dc + 0.5` | 整体偏暗/偏亮 |

**上轴必须显式声明**，不能给默认值蒙。该 playroom 样本**不是轴对齐**（地面法向与 Y 轴差 22.9°），
必须用任意上方向 `--up-vector`：实测 `--up-vector=-0.009154,-0.915860,-0.401393`
（= `calibration.json` 中 `up.rotation` 的第三行）能复现 8 个冻结参考机位。2026-12-07 重渲验证，和原 PNG 比较的单图最大 RGB MAE 为 0.00140（满量程 255）。

---

## 5. 实测性能与验证记录

| 项 | 结果 |
|---|---|
| playroom 样本（149 万高斯，353MB） | gsplat 渲 900×900 **5.4 秒**（RTX 5060 8GB，含 ply 加载） |
| 显存 | RTX 5060 只有 **8GB**：149 万高斯 + SH3 仍够用，但多机位批量渲染要串行、留意显存 |
| 自研 numba 光栅化（兜底路径） | 640×640 约 6 秒；可用但保真度依赖实现细节 |
| 双渲染器构图一致性 | **通过**：同一 `(eye, target, fov, res)` 下，gsplat 与 Blender 代理渲染的构图、遮挡关系、色块位置一致 |
| 采样率 | 120k/1.5M 的代理已足以判断构图；细节判断必须看 gsplat 渲染 |

**测试夹具来源**：HuggingFace `Voxel51/gaussian_splatting` 的 `FO_dataset/playroom`（官方 3DGS 训练产物，iteration 7000）。仓库标注 apache-2.0，但底层是 Mip-NeRF 360 场景，**仅作本地测试，不入库、不随交付物分发**。

---

## 6. 离线部署提示

本机是开发机（有网）。若最终要进离线环境：

1. 渲染环境需整体打包：`conda pack -n s2m310 -o s2m310.tar.gz`（含 torch 的 CUDA 运行时，约 3~4GB）；
2. 或预下载 wheel：`pip download "torch==2.7.1+cu128" -f https://mirrors.aliyun.com/pytorch-wheels/cu128/ -d wheels/`
   + `gsplat-1.5.3.tar.gz`（源码编译，wheels 目录需另带 MSVC/VC 工具链或预先编好 `.whl`）；
3. **运行期不联网**是本项目的硬约束（见全局规范 Part 2），所以任何渲染/建模流程都不得依赖在线服务。

---

## 7. 待补的已知缺陷

- `tools/splat_preview.py` 的上轴仍需人工指定（自动化判定未实现）；巨型高斯已定位为「糊图主因」，`drop_large` 需设为默认开启；
- `bootstrap_env.py` 在 Blackwell（sm_120+）上只做「装 torch cu128 / 自检 / 打印源码编译批处理」，
  **不会自动编译 gsplat**，这一步要按 §2.1 手工跑一次（`--check-only` 可确认是否已就绪）；
- `ply_tomography.py` 与 `splat_preview.py` 各自复制了一份 ply 头解析，后续可抽公共模块（当前刻意保留独立，避免模板代码与工具耦合）。
- 遗留的跨环境资产：项目 `.venv` 与 conda `py310` 仍留在磁盘上但已废弃；`scripts/remeasure_playroom_py310.sh`
  已改成拒绝运行。是否物理删除由使用者决定（删除不影响 git 历史）。


### s2m310 环境坑：装包会换掉 torch / torchvision

`pip install ultralytics` 会把 torch 换成 **CPU 版**（实测 `2.14.1+cpu`），gsplat/CUDA 直接失效。
torchvision 被单独升级也会翻车：0.29.x 配 torch 2.7.1 时 `operator torchvision::nms does not exist`。

修法（本机 cu128）：

```bash
S2M310="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"
"$S2M310" -m pip install --no-deps --force-reinstall "torch==2.7.1+cu128" "torchvision==0.22.1+cu128" \
    -f https://mirrors.aliyun.com/pytorch-wheels/cu128/
"$S2M310" tools/bootstrap_env.py --check-only   # 真跑 kernel 的验收
```

以后装 ultralytics 用 `pip install --no-deps ultralytics`，或装完立刻把 torch 装回 cu128；
换到 sm_86 的机器时对应 `torch==2.4.1+cu124` / `torchvision==0.19.1+cu124`。
