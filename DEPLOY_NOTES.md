# DEPLOY_NOTES

> 本文件按全局规范 Part 2 维护。环境口径变更先改这里与 `docs/ENV_NOTES.md`，再改代码。

## 部署形态

- 纯本地 CLI 管线，**没有服务端**：以磁盘文件为契约（`scenes/<scene>/work/*.json`、`parts/*.py`、`reviews/*.json`）。
- 两个执行体，缺一不可：
  1. **项目唯一 Python 环境** conda `s2m310`（Python 3.10）——跑所有 `tools/*.py`；
  2. **Blender 5.3.0**（外部进程）——提供 `bpy`，跑 `template/assemble_scene.py` 与 8 个 Blender 侧脚本。
- 运行期不联网：ply / 参考图 / FastSAM 权重全部本地；`FastSAM-s.pt` 必须预先放在仓库根目录，
  否则 ultralytics 会尝试联网下载。

## 需修改的配置项

| 文件 | 键名 | 说明 |
|---|---|---|
| （每机常量，写进 `AGENTS.md` §3） | `S2M310` | conda 环境 python.exe 的绝对路径，每台机不同 |
| （CLI 参数） | `--blender` | Blender 可执行文件路径，`review_part.py` 等必填，代码里没有默认值 |
| `scenes/<scene>/scene_config.json` | `paths.*` | splat / parts / textures / 输出 blend / renders 的相对路径 |
| `scenes/<scene>/scene_config.json` | `coordinate_system.*` | 上轴、单位尺度、支撑标高；**必须人工确认**，不许用默认值蒙 |
| `scenes/<scene>/scene_config.json` | `render.*` | 引擎 / 采样 / 分辨率 / 色彩管理 |
| `scenes/<scene>/work/poses.json` | 机位 | 评审 8 机位 + 测量机位 |
| `template/gates.json` | 各闸门阈值 | 改一处全局生效，`gate_check.py --policy` 可覆盖 |
| `requirements.txt` | torch / torchvision 两行 | 重建到不同 GPU 代数时改 cu124 / cu128 |

## 离线依赖携带清单

| 包 / 文件 | 版本 | 来源 / 打包方式 |
|---|---|---|
| numpy | 2.2.6 | `pip download -r requirements.txt -d wheels/` |
| scipy | 1.15.3 | 同上 |
| pillow | 12.3.0 | 同上 |
| numba / llvmlite | 0.68.1 / 0.50.0 | 同上 |
| torch | 2.7.1+cu128 | 同上，需加 `-f https://mirrors.aliyun.com/pytorch-wheels/cu128/` |
| torchvision | 0.22.1+cu128 | 同上（**必须与 torch 同代**） |
| ultralytics | 8.4.228 | 同上 |
| opencv-python | 5.1.0.95 | 同上 |
| gsplat | 1.5.3 | **不能 pip 装**：Windows 无 cp310+cu128 wheel，按 `docs/ENV_NOTES.md` §2.1 用 vcvars64 源码编译 |
| `FastSAM-s.pt` | — | 23 MB，ultralytics 权重，放仓库根目录 |

整体打包备选：`conda pack -n s2m310 -o s2m310.tar.gz`（含 CUDA 运行时，约 3–4 GB）。

## 初始化步骤

```bash
# 1) 建环境（Python 3.10 是硬约束：gsplat 只有 cp310 源码树/预编译）
C:/Users/zxq/miniconda3/Scripts/conda.exe create -n s2m310 python=3.10 -y

# 2) 依赖（本机 RTX 5060 = sm_120，必须 cu128）
C:/Users/zxq/miniconda3/envs/s2m310/python.exe -m pip install -r requirements.txt \
    -f https://mirrors.aliyun.com/pytorch-wheels/cu128/ -i https://pypi.tuna.tsinghua.edu.cn/simple

# 3) gsplat 源码编译（vcvars64 + CUDA 12.8，见 docs/ENV_NOTES.md §2.1）

# 4) 自检（退出码 0 才算可用；会真跑 CUDA kernel，不看 is_available()）
C:/Users/zxq/miniconda3/envs/s2m310/python.exe tools/bootstrap_env.py --check-only

# 5) Blender 5.3.0 安装并确认路径，后续用 --blender 传入
```

离线：`pip download -r requirements.txt -d wheels/` 后在目标机用
`pip install -r requirements.txt --no-index --find-links wheels/`（`bootstrap_env.py --wheels wheels/` 等价）。

## 已知环境差异与处理方式

- **GPU 代数决定 torch 版本**：sm_120（Blackwell）必须 cu128；cu124 的 `is_available()` 仍为 True，
  但一跑 kernel 就报 `no kernel image is available` → 只信 `bootstrap_env.py` 的真 kernel 测试。
- **本机是 RTX 5060 8GB（8151 MiB）**：多机位批量渲染串行跑，不要与 Blender 渲染并发；
  gsplat 渲 149 万高斯 400×400 约 5.2 秒。
- **torchvision 必须与 torch 同代**：0.29.2 配 torch 2.7.1 时 `import torchvision` 报
  `operator torchvision::nms does not exist`，FastSAM 推理直接崩（2026-12-06 实测）。
- **装 ultralytics 会换掉 torch**：pip 会拉 CPU 版 torch。用 `--no-deps` 或装完立刻重装 cu128 的 torch。
- **Blender 无 3DGS 导入**：拖 ply 得 0 面空壳，参考图只能走 gsplat 渲染。
- **Brush CLI 只能训练**，不能当离线渲染器。
- **GS 的米制尺度与上方向未知**：`scene_config.json` 的 `coordinate_system` 必须人工确认并写来源。

## [ENV-ADAPT] 位置汇总

- 当前代码中**没有** `[ENV-ADAPT]` 标记（`grep -rn "ENV-ADAPT" tools template` 为空）。
  环境敏感项已用「CLI 参数 + `scene_config.json` + `requirements.txt`」配置化；
  若后续新增硬编码路径，必须加标记并登记到本节。
