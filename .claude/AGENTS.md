# demoSplatToMesh 项目环境配置

本文档记录项目的 Python 环境和工具配置。

---

## Python 环境

### 主要环境

#### 1. py310 (推荐用于渲染和 3DGS)
**路径**: `/c/Users/zxq/miniconda3/envs/py310/python.exe`

**关键包**:
- `torch`: 2.4.1+cu124 (CUDA 支持)
- `gsplat`: 1.5.3
- Python: 3.10

**用途**:
- 3DGS 渲染 (splat_render_gpu.py)
- 深度图生成
- GPU 加速任务

**限制**:
- RTX 5060 (sm_120) 超出当前 PyTorch 支持，需要更新 PyTorch 或使用 CPU

#### 2. s2m310 (用于分割和测量)
**路径**: `/c/Users/zxq/miniconda3/envs/s2m310/python.exe`

**关键包**:
- `scipy`: 1.15.3
- `ultralytics`: 8.4.228 (YOLOv8, SAM, FastSAM)
- `torch`: 2.14.1 (CPU only)
- Python: 3.10

**用途**:
- 物体分割 (segment_objects.py)
- 测量工具 (footprint_z0.py, fit_object.py)
- 边界点提取 (extract_boundary_points.py)
- 规格和诊断 (measurement_spec_builder.py, measure_runner.py)

#### 3. .venv (项目本地环境)
**路径**: `.venv/Scripts/python.exe`

**关键包**:
- `scipy`: 1.15.3
- Python: 3.10.9

**用途**:
- 轻量级任务
- 不需要 torch/gsplat 的工具

**缺少**: torch, gsplat, ultralytics

---

## 其他可用环境

### kimodo
**路径**: `/c/Users/zxq/miniconda3/envs/kimodo/python.exe`
- `torch`: 2.11.0+cu130 (CUDA 支持)
- 缺少: gsplat

### py3109, py311, py38, wss
缺少 torch，不推荐用于本项目

---

## 工具对应的环境

| 工具 | 推荐环境 | 备选环境 |
|---|---|---|
| `splat_render_gpu.py` | py310 | - |
| `splat_render.py` | 任意 (CPU) | .venv, s2m310 |
| `segment_objects.py` | s2m310 | py310* |
| `footprint_z0.py` | s2m310 | .venv |
| `fit_object.py` | s2m310 | .venv |
| `extract_boundary_points.py` | s2m310 | .venv |
| `measurement_spec_builder.py` | 任意 | .venv, s2m310 |
| `measure_runner.py` | s2m310 | .venv |
| Blender 相关工具 | 系统 Blender | - |

*py310 需要先安装 ultralytics 和 scipy

---

## 自动化脚本环境

| 脚本 | 环境 | 状态 |
|---|---|---|
| `scripts/remeasure_playroom_py310.sh` | py310 | ⚠️ GPU 限制 |
| `scripts/remeasure_playroom_gitbash.sh` | 交互式选择 | ✅ 推荐 |
| `scripts/remeasure_playroom.sh` | s2m310 | ✅ |
| `scripts/phase1_continue.sh` | s2m310 | ✅ |

---

## 环境安装命令

### 创建新环境（如需要）

```bash
# 创建 s2m310 环境
conda create -n s2m310 python=3.10
conda activate s2m310
pip install scipy ultralytics

# 创建 py310 环境（CUDA）
conda create -n py310 python=3.10
conda activate py310
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install gsplat
```

### 验证环境

```bash
# 验证 py310
/c/Users/zxq/miniconda3/envs/py310/python.exe -c "import torch, gsplat; print('torch:', torch.__version__, 'CUDA:', torch.cuda.is_available(), 'gsplat:', gsplat.__version__)"

# 验证 s2m310
/c/Users/zxq/miniconda3/envs/s2m310/python.exe -c "import scipy, ultralytics; print('scipy:', scipy.__version__, 'ultralytics:', ultralytics.__version__)"
```

---

## 已知问题

### RTX 5060 兼容性
**问题**: RTX 5060 (sm_120) 超出 PyTorch 2.4.1 支持范围

**影响**: 
- `splat_render_gpu.py` 无法使用 GPU
- 无法生成深度图

**解决方案**:
1. 等待 PyTorch 更新支持 RTX 50 系列
2. 使用 CPU 渲染（修改代码 `device="cpu"`）
3. 使用其他 GPU 机器

**不影响**:
- 规格管理工具
- 诊断工具
- CPU 渲染

---

## 快速参考

### 运行诊断（立即可用）
```bash
/c/Users/zxq/miniconda3/envs/s2m310/python.exe tools/measure_runner.py --scene scenes/playroom --verify-only
```

### 验证规格
```bash
/c/Users/zxq/miniconda3/envs/s2m310/python.exe tools/measurement_spec_builder.py --scene scenes/playroom --validate
```

### Git Bash 交互式重测
```bash
bash scripts/remeasure_playroom_gitbash.sh
```

---

**更新时间**: 2026-12-06  
**维护者**: 项目团队
