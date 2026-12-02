# 环境事实与已知差异

本文件记录**实测**结论，不是推测。每条都带验证方式，便于换机复现。

---

## 1. Blender 5.2.2：没有 3DGS 原生导入

| 项 | 实测值 |
|---|---|
| 版本 | 5.2.2 LTS，build 2026-09-15，`C:\software\blender-5.2.2-windows-x64\blender.exe` |
| 内置 Python | 3.13.13，numpy 2.3.4 |
| `bpy.ops` 中 splat/gaussian 相关算子 | **无** |
| 内置 addon 中相关模块 | **无** |
| `wm.ply_import` 参数 | 全是通用 PLY 选项，无任何高斯语义选项 |

**最容易踩的坑**：把 3DGS 的 `.ply` 拖进 Blender **不会报错**，`{'FINISHED'}` 正常返回，但你拿到的是一个 **0 面、0 材质**、只有孤立顶点的空壳对象（实测：4 顶点 / 0 面 / 0 材质）。高斯属性（`f_dc_*`、`opacity`、`scale_*`、`rot_*`）会被保留成**通用 mesh attribute**，但 Blender 不认识其语义。

→ 结论：**「导入成功」不等于「能用」**。`3DGS 原生导入` 需要 5.3+（上游 README 的声明），本机没有。

处置方式（三选一，按保真度排序）：

1. **高保真**：`tools/splat_render_gpu.py`（gsplat CUDA），出图给 `edge_compare` 当参考侧。
2. **粗对齐**：`tools/splat_preview.py`，把高斯转成八面体代理进 Blender，用于位置/尺度/朝向的目视核对。
3. **人眼复核**：Brush 自带 viewer（可加载 `.ply` / `.compressed.ply`）。

---

## 2. 两套 Python 环境（不是冗余，是必需的）

| 环境 | 路径 | 用途 | 关键版本 |
|---|---|---|---|
| 系统 Python | `python`（miniconda base，3.13.12） | 图像工具、点云切片、闸门检查 | numpy 2.4.6、scipy、pillow 13.0.0、numba 0.68.1 |
| 渲染环境 | `C:\Users\net02\AppData\Local\miniconda3\envs\s2m310\python.exe` | 3DGS 渲染 | Python 3.10.22、torch 2.4.1+cu124、gsplat 1.5.3+pt24cu124 |

**为什么必须两个环境**：gsplat 的预编译 wheel 只有 **cp310**，系统 Python 是 3.13，装不上；而 gsplat 的 PyPI 包是源码包，运行时用 ninja 调 `nvcc` 编译，本机**没有 CUDA toolkit / nvcc**，必然失败。

### 2.1 安装步骤（已验证）

```powershell
# 1) 建 3.10 环境（cp310 是 wheel 的硬约束）
conda create -n s2m310 python=3.10 -y

# 2) torch：必须与 wheel 的 pt24cu124 对齐
& "$env:LOCALAPPDATA\miniconda3\envs\s2m310\python.exe" -m pip install torch==2.4.1 --index-url https://download.pytorch.org/whl/cu124

# 3) gsplat 预编译 wheel
#    注意：https://docs.gsplat.studio/whl/gsplat/ 只是一个索引页，里面的链接指向 GitHub Releases。
#    直接拼 docs 域名的 URL 会 404。
& "$env:LOCALAPPDATA\miniconda3\envs\s2m310\python.exe" -m pip install "https://github.com/nerfstudio-project/gsplat/releases/download/v1.5.3/gsplat-1.5.3%2Bpt24cu124-cp310-cp310-win_amd64.whl"
```

验证：

```powershell
& "$env:LOCALAPPDATA\miniconda3\envs\s2m310\python.exe" -c "import gsplat,torch;print(gsplat.__version__, torch.cuda.is_available())"
# gsplat 1.5.3+pt24cu124 True   (RTX 3060 12GB)
```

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

**上轴必须显式声明**（`--ply-up Y|Z`），不能给默认值蒙。当前 playroom 样本是 **Z-up**。

---

## 5. 实测性能与验证记录

| 项 | 结果 |
|---|---|
| playroom 样本（149 万高斯，353MB） | gsplat 渲 900×900 **约 5 秒**（含 ply 加载） |
| 自研 numba 光栅化（兜底路径） | 640×640 约 6 秒；可用但保真度依赖实现细节 |
| 双渲染器构图一致性 | **通过**：同一 `(eye, target, fov, res)` 下，gsplat 与 Blender 代理渲染的构图、遮挡关系、色块位置一致 |
| 采样率 | 120k/1.5M 的代理已足以判断构图；细节判断必须看 gsplat 渲染 |

**测试夹具来源**：HuggingFace `Voxel51/gaussian_splatting` 的 `FO_dataset/playroom`（官方 3DGS 训练产物，iteration 7000）。仓库标注 apache-2.0，但底层是 Mip-NeRF 360 场景，**仅作本地测试，不入库、不随交付物分发**。

---

## 6. 离线部署提示

本机是开发机（有网）。若最终要进离线环境：

1. 渲染环境需整体打包：`conda pack -n s2m310 -o s2m310.tar.gz`（含 torch 的 CUDA 运行时，约 3~4GB）；
2. 或预下载 wheel：`pip download torch==2.4.1 --index-url .../cu124 -d wheels/` + gsplat wheel；
3. **运行期不联网**是本项目的硬约束（见全局规范 Part 2），所以任何渲染/建模流程都不得依赖在线服务。

---

## 7. 待补的已知缺陷

- `tools/splat_preview.py` 的上轴仍需人工指定（自动化判定未实现）；巨型高斯已定位为「糊图主因」，`drop_large` 需设为默认开启；
- `ply_tomography.py` 与 `splat_preview.py` 各自复制了一份 ply 头解析，后续可抽公共模块（当前刻意保留独立，避免模板代码与工具耦合）。
