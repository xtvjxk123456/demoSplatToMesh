# playroom 重测 - 环境问题解决记录

> **历史记录（2026-12-06）。环境口径已变更**：本项目现在只允许一个环境 conda `s2m310`
> （torch 2.7.1+cu128 / torchvision 0.22.1+cu128 / gsplat 1.5.3 源码编译）。
> 文中出现的 `.venv`、conda `py310`、cu124 方案均已废弃，以 `docs/ENV_NOTES.md` §2 与
> `AGENTS.md` §3 为准。

**时间**: 2026-12-06  
**问题**: 使用了错误的环境，导致 GPU 兼容性问题

---

## 问题发现

### 错误的尝试

1. **尝试使用 py310** (torch 2.4.1+cu124)
   - ❌ 不支持 RTX 5060 (sm_120)
   - ❌ GPU 渲染失败

2. **发现 s2m310 有 torch，但是 CPU 版本**
   - torch 2.14.1+cpu
   - 无法使用 GPU

### 正确的配置

根据 `docs/ENV_NOTES.md` 和 `AGENTS.md`：

**s2m310 应该安装**:
- torch 2.7.1+cu128 (支持 RTX 5060 sm_120)
- gsplat 1.5.3 (源码编译)
- scipy 1.15.3
- ultralytics 8.4.228

---

## 解决步骤

### 1. 重新安装 torch CUDA 版本

```bash
S2M310_PYTHON="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"

# 卸载 CPU 版本
"$S2M310_PYTHON" -m pip uninstall torch -y

# 安装 CUDA 版本
"$S2M310_PYTHON" -m pip install "torch==2.7.1+cu128" \
    -f https://mirrors.aliyun.com/pytorch-wheels/cu128/
```

### 2. 验证 gsplat（应该已安装）

```bash
"$S2M310_PYTHON" -c "import gsplat; print('gsplat:', gsplat.__version__)"
```

### 3. 验证完整环境

```bash
"$S2M310_PYTHON" -c "import torch; print('torch:', torch.__version__, '| CUDA:', torch.cuda.is_available())"
"$S2M310_PYTHON" -c "import gsplat; print('gsplat:', gsplat.__version__)"
"$S2M310_PYTHON" -c "import scipy, ultralytics; print('scipy:', scipy.__version__, 'ultralytics:', ultralytics.__version__)"
```

预期输出：
```
torch: 2.7.1+cu128 | CUDA: True
gsplat: 1.5.3
scipy: 1.15.3 ultralytics: 8.4.228
```

---

## 完整重测流程（正确版本）

一旦 torch CUDA 版本安装完成：

```bash
S2M310_PYTHON="C:/Users/zxq/miniconda3/envs/s2m310/python.exe"
SCENE="scenes/playroom"

# Step 1: 生成深度图
"$S2M310_PYTHON" tools/splat_render_gpu.py \
    --ply "$SCENE/data/splat.ply" \
    --cameras "$SCENE/work/poses.json" \
    --out-dir "$SCENE/work/depth_renders" \
    --depth

# Step 2-7: 使用更新后的脚本
bash scripts/remeasure_playroom_s2m310.sh
```

---

## 教训

1. **先查项目文档**
   - `AGENTS.md` 和 `docs/ENV_NOTES.md` 有详细的环境配置
   - 不要自己猜测或创建新环境

2. **验证环境配置**
   - 安装后立即验证 CUDA 是否可用
   - 不要假设环境已正确配置

3. **使用项目标准**
   - s2m310 是项目的标准环境
   - 已经过完整测试和验证

---

## 下一步

1. ✅ 等待 torch 2.7.1+cu128 安装完成
2. ⏳ 验证 GPU 可用
3. ⏳ 运行完整重测流程
4. ⏳ 验证深度图生成
5. ⏳ 完成测量和诊断

---

**更新**: 正在安装 torch 2.7.1+cu128...
