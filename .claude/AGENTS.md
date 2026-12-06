# demoSplatToMesh 项目环境配置

本文档记录项目的 Python 环境和工具配置。

> **注意**: 本文档是测量工具专用的简化版本。完整的项目环境配置见 `AGENTS.md` 和 `docs/ENV_NOTES.md`。

---

## Python 环境

### 主要环境

#### 1. s2m310 (主环境 - 渲染和测量) ⭐
**路径**: `C:\Users\zxq\miniconda3\envs\s2m310\python.exe`

**关键包**:
- `torch`: 2.7.1+cu128 (CUDA 支持)
- `gsplat`: 1.5.3 (源码编译，支持 RTX 5060 sm_120)
- `scipy`: 1.15.3
- `ultralytics`: 8.4.228 (YOLOv8, SAM, FastSAM)
- Python: 3.10.22

**用途**:
- ✅ 3DGS 渲染 (splat_render_gpu.py) - **已验证可用**
- ✅ 深度图生成 - **支持 RTX 5060**
- ✅ 物体分割 (segment_objects.py)
- ✅ 测量工具 (footprint_z0.py, fit_object.py)
- ✅ 边界点提取 (extract_boundary_points.py)
- ✅ 规格和诊断 (measurement_spec_builder.py, measure_runner.py)

**状态**: ✅ 完全配置，生产就绪

#### 2. .venv (工具链环境)
**路径**: `D:\Code\demoSplatToMesh\.venv\Scripts\python.exe`

**关键包**:
- `scipy`: 1.15.3
- `numpy`: 2.2.6
- `pillow`: 12.3.0
- `numba`: 0.68.1
- Python: 3.10.9

**用途**:
- 图像工具、点云切片、闸门检查
- 不需要 torch/gsplat 的轻量级任务

**缺少**: torch, gsplat, ultralytics

---

## 重要说明

### RTX 5060 支持
**s2m310 环境已经支持 RTX 5060 (sm_120)**，通过：
- torch 2.7.1+cu128
- gsplat 1.5.3 源码编译

详见 `docs/ENV_NOTES.md` 第 5 节的完整验证记录。

### 之前的错误
本测量项目开发期间错误地使用了：
- py310 环境 (torch 2.4.1+cu124) - **不支持 sm_120**
- 导致 GPU 渲染失败

**正确做法**: 直接使用 **s2m310** 环境即可完成所有任务（渲染、分割、测量）。

---

## 工具对应的环境

**所有工具都应该使用 s2m310 环境**（已完整配置）：

| 工具 | 环境 | 状态 |
|---|---|---|
| `splat_render_gpu.py` | s2m310 | ✅ 支持 RTX 5060 |
| `splat_render.py` | s2m310 或 .venv | ✅ CPU 渲染 |
| `segment_objects.py` | s2m310 | ✅ |
| `footprint_z0.py` | s2m310 | ✅ |
| `fit_object.py` | s2m310 | ✅ |
| `extract_boundary_points.py` | s2m310 | ✅ |
| `measurement_spec_builder.py` | s2m310 或 .venv | ✅ |
| `measure_runner.py` | s2m310 | ✅ |
| Blender 相关工具 | 系统 Blender 5.3.0 | ✅ |

---

## 自动化脚本环境

| 脚本 | 环境 | 状态 |
|---|---|---|
| `scripts/remeasure_playroom.sh` | s2m310 | ✅ 推荐 |
| `scripts/remeasure_playroom_gitbash.sh` | s2m310 | ✅ 推荐 |
| `scripts/phase1_continue.sh` | s2m310 | ✅ |
| `scripts/remeasure_playroom_py310.sh` | ~~py310~~ | ❌ 废弃（环境错误）|

---

## 快速参考

### 使用 s2m310 完整重测（正确方式）

```bash
# 设置环境变量
S2M310_PYTHON="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"
SCENE="scenes/playroom"

# Step 1: 生成深度图 (支持 RTX 5060)
"$S2M310_PYTHON" tools/splat_render_gpu.py \
    --ply "$SCENE/data/splat.ply" \
    --cameras "$SCENE/work/poses.json" \
    --out-dir "$SCENE/work/depth_renders" \
    --depth

# Step 2-7: 分割、测量、诊断
bash scripts/remeasure_playroom.sh
```

### 运行诊断（立即可用）
```bash
"C:/Users/zxq/miniconda3/envs/s2m310/python.exe" tools/measure_runner.py --scene scenes/playroom --verify-only
```

### 验证规格
```bash
"C:/Users/zxq/miniconda3/envs/s2m310/python.exe" tools/measurement_spec_builder.py --scene scenes/playroom --validate
```

---

## 验证环境

```bash
# 验证 s2m310 (应该全部成功)
S2M310_PYTHON="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"

"$S2M310_PYTHON" -c "import torch; print('torch:', torch.__version__, '| CUDA:', torch.cuda.is_available())"
# 预期: torch: 2.7.1+cu128 | CUDA: True

"$S2M310_PYTHON" -c "import gsplat; print('gsplat:', gsplat.__version__)"
# 预期: gsplat: 1.5.3

"$S2M310_PYTHON" -c "import scipy, ultralytics; print('scipy:', scipy.__version__, '| ultralytics:', ultralytics.__version__)"
# 预期: scipy: 1.15.3 | ultralytics: 8.4.228
```

---

**更新时间**: 2026-12-06  
**维护者**: 项目团队
