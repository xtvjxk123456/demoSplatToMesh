# 环境事实与已知差异

本文件记录**实测**结论，不是推测。每条都带验证方式，便于换机复现。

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

**最容易踩的坑**：把 3DGS 的 `.ply` 拖进 Blender **不会报错**，`{'FINISHED'}` 正常返回，但你拿到的是一个 **0 面、0 材质**、只有孤立顶点的空壳对象（5.2.2 上实测：4 顶点 / 0 面 / 0 材质；5.3.0 未做拖拽实测，但算子层已确认无高斯语义）。高斯属性（`f_dc_*`、`opacity`、`scale_*`、`rot_*`）会被保留成**通用 mesh attribute**，但 Blender 不认识其语义。

→ 结论：**「导入成功」不等于「能用」**。上游 README 说 `3DGS 原生导入` 需要 5.3+，但 **5.3.0 实测仍无**；不要指望升级 Blender 解决，参考图还是走 gsplat。

处置方式（三选一，按保真度排序）：

1. **高保真**：`tools/splat_render_gpu.py`（gsplat CUDA），出图给 `edge_compare` 当参考侧。
2. **粗对齐**：`tools/splat_preview.py`，把高斯转成八面体代理进 Blender，用于位置/尺度/朝向的目视核对。
3. **人眼复核**：Brush 自带 viewer（可加载 `.ply` / `.compressed.ply`）。

---

## 2. 两套 Python 环境（不是冗余，是必需的）

| 环境 | 路径 | 用途 | 关键版本 |
|---|---|---|---|
| 工具链 Python | `D:\Code\demoSplatToMesh\.venv\Scripts\python.exe`（Python 3.10.9） | 图像工具、点云切片、闸门检查 | numpy 2.2.6、scipy 1.15.3、pillow 12.3.0、numba 0.68.1 |
| 渲染环境 | `C:\Users\zxq\miniconda3\envs\s2m310\python.exe` | 3DGS 渲染 | Python 3.10.22、torch 2.7.1+cu128、gsplat 1.5.3（**源码编译**） |

**为什么渲染环境必须有独立解释器**：gsplat 的预编译 wheel 只有 **cp310**，装不进别的 Python。

**为什么本机必须 cu128 + 源码编译**（换机实测，和旧机结论不同）：
本机显卡是 **RTX 5060 = Blackwell, compute capability (12, 0)**。torch 2.4.1+cu124 的 `torch.cuda.is_available()`
仍返回 `True`，但一跑 kernel 就报 `CUDA error: no kernel image is available for execution on the device`——
cu124 的 SASS/PTX 不含 sm_120。而 gsplat 官方 **Windows 预编译 wheel 最高只到 `pt24cu124`**（已核对 GitHub Releases
v1.5.3 的资产列表：`win_amd64` 只有 pt24cu124 一个），所以只能装 cu128 的 torch 再源码编译 gsplat。
`bootstrap_env.py` 现在会按显卡代数选版本（sm_120+ 走 cu128），但 gsplat 的源码编译仍需按上面的批处理手工做一次。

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

### 2.2 gsplat API 踩坑（1.5.3 实测）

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
必须用任意上方向 `--up-vector`：实测 `--up-vector=0.009154,0.915860,0.401393`
（= HANDOFF 里 `cand_00` 旋转矩阵第三行取反）能渲出正常室内视图，`--ply-up Y` 会歪。

---

## 5. 实测性能与验证记录

| 项 | 结果 |
|---|---|
| playroom 样本（149 万高斯，353MB） | gsplat 渲 900×900 **5.4 秒**（RTX 5060 8GB，含 ply 加载；旧机 RTX 3060 12GB 约 5 秒，同量级） |
| 显存 | RTX 5060 只有 **8GB**（旧机 3060 是 12GB）：149 万高斯 + SH3 仍够用，但多机位批量渲染要留意显存 |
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
- `bootstrap_env.py` 在 Blackwell（sm_120+）上只做「装 torch cu128 + 诊断」，**不会自动源码编译 gsplat**，
  这一步要按 §2.1 的批处理手动跑一次（用 `--check-only` 可确认是否已就绪）；
- `ply_tomography.py` 与 `splat_preview.py` 各自复制了一份 ply 头解析，后续可抽公共模块（当前刻意保留独立，避免模板代码与工具耦合）。


### s2m310 环境坑：装 ultralytics 会换掉 torch

pip install ultralytics 会把 	orch 升级成 **CPU 版**（实测 2.14.1+cpu），gsplat/CUDA 直接失效。
修法：
`
pip install --force-reinstall torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu124
`
以后装 ultralytics 用 pip install --no-deps ultralytics，或装完立刻把 torch 装回 cu124。
