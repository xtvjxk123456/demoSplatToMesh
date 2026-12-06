"""本项目唯一 Python 环境 s2m310 的自检 / 安装器（幂等，可重复执行）。

规则（AGENTS.md §3）：所有 `tools/*.py` 一律用 conda `s2m310` 的解释器执行。
禁止再起 `.venv` / 系统 python / conda `py310` 跑本项目代码——跨环境会导致
torch / torchvision / gsplat 版本错配（2026-12-06 实测：torchvision 0.29 配
torch 2.7.1，FastSAM 推理直接崩在 `torchvision::nms`）。
唯一例外是 `bpy`：Blender 脚本由 Blender 内置 Python 执行，不算本项目环境。

用法:
    python tools/bootstrap_env.py                    # 在线：自检，缺什么补什么
    python tools/bootstrap_env.py --check-only        # 只自检，不改环境
    python tools/bootstrap_env.py --require           # 守卫：当前解释器不是 s2m310 就退出 3
    python tools/bootstrap_env.py --wheels D:\\wheels    # 离线：只从本地 wheels 目录装

退出码: 0 满足 / 1 不满足 / 2 --wheels 不存在 / 3 解释器不是 s2m310 / 4 找不到 conda
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

ENV_NAME = "s2m310"
REQUIRED_PY = (3, 10)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIREMENTS = os.path.join(ROOT, "requirements.txt")
TORCH_INDEX = "https://mirrors.aliyun.com/pytorch-wheels/cu128/"
PYPI_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"
GSPLAT_SPEC = "1.5.3"

# (pip 包名, import 名)
IMPORT_CHECKS = [
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("pillow", "PIL"),
    ("numba", "numba"),
    ("torch", "torch"),
    ("torchvision", "torchvision"),
    ("ultralytics", "ultralytics"),
    ("opencv-python", "cv2"),
    ("gsplat", "gsplat"),
]


def run(cmd, timeout=3600, quiet=False):
    """执行命令并返回 (ok, output)。不抛异常，由调用方决定如何处理失败。"""
    if not quiet:
        print("  $ " + " ".join(str(c) for c in cmd))
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        return False, "launch failed: %s" % e
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0 and not quiet:
        tail = "\n".join(out.strip().splitlines()[-6:])
        print("  ! exit=%d\n%s" % (p.returncode, tail))
    return p.returncode == 0, out


def py_check(py, code):
    ok, out = run([py, "-c", code], quiet=True)
    return ok, out.strip()


def find_conda():
    exe = shutil.which("conda")
    if exe:
        return exe
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("USERPROFILE", "")):
        cand = os.path.join(base, "miniconda3", "Scripts", "conda.exe")
        if base and os.path.exists(cand):
            return cand
    return None


def env_python(conda):
    """解析 conda 环境里的 python 路径（不依赖 conda run，避免其输出污染）。"""
    ok, out = run([conda, "env", "list", "--json"], quiet=True)
    if ok:
        try:
            for p in json.loads(out).get("envs", []):
                if os.path.basename(p).lower() == ENV_NAME.lower():
                    py = os.path.join(p, "python.exe")
                    if os.path.exists(py):
                        return py
        except Exception:
            pass
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "miniconda3", "envs", ENV_NAME)
    py = os.path.join(base, "python.exe")
    return py if os.path.exists(py) else None


def gpu_compute_major():
    """首块显卡的 compute capability 主版本号；查不到返回 None。"""
    ok, out = run(["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"], quiet=True)
    if not ok:
        return None
    try:
        return int(float(out.strip().splitlines()[0]))
    except Exception:
        return None


def check_python(py):
    ok, out = py_check(py, "import sys;print(sys.version_info[0], sys.version_info[1],"
                           " sys.executable)")
    if not ok:
        return ["解释器不可用: %s" % py]
    parts = out.split()
    if (int(parts[0]), int(parts[1])) != REQUIRED_PY:
        return ["Python 版本 %s.%s，本项目要求 %d.%d（gsplat 只有 cp310 预编译/源码树）"
                % (parts[0], parts[1], REQUIRED_PY[0], REQUIRED_PY[1])]
    return []


def check_imports(py):
    problems = []
    for pkg, mod in IMPORT_CHECKS:
        ok, out = py_check(py, "import %s;print(getattr(%s,'__version__','?'))" % (mod, mod))
        if ok:
            print("  %-14s %s" % (pkg, out))
        else:
            print("  %-14s 缺失" % pkg)
            problems.append("%s 不可 import" % pkg)
    return problems


def check_cuda(py):
    """必须真跑一次 kernel：sm_120 上 cu124 的 is_available() 也是 True，直到启动内核才报错。"""
    ok, out = py_check(py, "import torch;a=torch.randn(256,256,device='cuda');"
                           "print(torch.__version__, torch.version.cuda,"
                           "torch.cuda.get_device_capability(0), float((a@a).sum()))")
    if ok:
        print("  torch CUDA 内核: %s" % out)
        return []
    print("  torch CUDA 内核: 不可用")
    tail = out.strip().splitlines()[-1:] if out.strip() else []
    if tail:
        print("  %s" % tail[0])
    return ["CUDA 内核跑不起来（is_available() 可能是假阳性）"]


def check_torchvision(py):
    """torchvision 与 torch 必须同代：版本错配时 import 才报 torchvision::nms 不存在。"""
    ok, out = py_check(py, "from torchvision.ops import nms;print('nms ok')")
    if ok:
        print("  torchvision.ops.nms: ok")
        return []
    print("  torchvision.ops.nms: 失败（torch/torchvision 版本错配）")
    return ["torchvision 与 torch 不匹配（FastSAM 分割会直接崩）"]


def check_gsplat(py):
    ok, out = py_check(py, "import gsplat;print(gsplat.__version__)")
    if not ok:
        return ["gsplat 不可 import"]
    if not out.startswith(GSPLAT_SPEC):
        return ["gsplat 版本 %s，期望 %s" % (out, GSPLAT_SPEC)]
    print("  gsplat: %s" % out)
    return []


def self_check(py, label):
    print("[%s] %s" % (label, py))
    problems = []
    problems += check_python(py)
    if problems:
        return problems
    problems += check_imports(py)
    problems += check_cuda(py)
    problems += check_torchvision(py)
    problems += check_gsplat(py)
    return problems


def ensure_env(args, conda):
    py = env_python(conda)
    if py is not None:
        return py
    if args.check_only:
        print("! conda 环境 %s 不存在（--check-only 不创建）" % ENV_NAME)
        return None
    print("  创建 conda 环境 %s (python=%d.%d) ..." % ((ENV_NAME,) + REQUIRED_PY))
    ok, _ = run([conda, "create", "-n", ENV_NAME,
                 "python=%d.%d" % REQUIRED_PY, "-y"], timeout=1800)
    return env_python(conda) if ok else None


def install_requirements(py, args):
    cmd = [py, "-m", "pip", "install", "--disable-pip-version-check",
           "-r", REQUIREMENTS]
    if args.wheels:
        cmd += ["--no-index", "--find-links", args.wheels]
    else:
        cmd += ["-f", TORCH_INDEX, "-i", PYPI_INDEX]
    return run(cmd, timeout=7200)[0]


def install_gsplat_hint(py):
    """Windows 上没有 cp310+cu128 的 gsplat 预编译 wheel，只能源码编译。"""
    cuda_home = os.environ.get("CUDA_HOME", r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8")
    print("  gsplat 需要源码编译（pip 装不了）。可复现的批处理：")
    print(r'    call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"')
    print('    set CUDA_HOME=%s' % cuda_home)
    print("    set TORCH_CUDA_ARCH_LIST=12.0")
    print("    set MAX_JOBS=8")
    print("    set DISTUTILS_USE_SDK=1")
    print("    set MSSdk=1")
    print(r'    set PATH=%s\Scripts;%PATH' % os.path.dirname(py))
    print("    cd /d <gsplat-1.5.3 源码目录>   # 本机曾用 %TEMP%\\opencode\\gsplat-src")
    print('    "%s" -m pip install . --no-build-isolation' % py)


def main():
    p = argparse.ArgumentParser(description="本项目唯一环境 s2m310 的自检 / 安装器。")
    p.add_argument("--check-only", action="store_true", help="只自检，不修改")
    p.add_argument("--require", action="store_true", help="当前解释器必须是 s2m310（守卫用）")
    p.add_argument("--wheels", default=None, help="离线 wheel 目录（配合 --no-index 安装）")
    args = p.parse_args()

    print("=== splat-to-model 单环境自检（%s）===" % ENV_NAME)
    if args.wheels and not os.path.isdir(args.wheels):
        print("! --wheels 目录不存在: %s" % args.wheels)
        return 2

    conda = find_conda()
    py = env_python(conda) if conda else None

    if args.require:
        target = os.path.normcase(os.path.realpath(py or ""))
        current = os.path.normcase(os.path.realpath(sys.executable))
        if not py or target != current:
            print("! 当前解释器不是项目环境：")
            print("    当前: %s" % sys.executable)
            print("    应当: %s" % (py or "conda %s 不存在" % ENV_NAME))
            print("  本项目禁止跨环境执行代码（AGENTS.md §3）。")
            return 3
        print("解释器: %s" % sys.executable)

    if conda is None:
        print("! 未找到 conda。请安装 Miniconda 或把 conda 加入 PATH。")
        return 4
    print("conda: %s" % conda)

    arch = gpu_compute_major()
    print("GPU compute capability: %s" % (("%d.0" % arch) if arch is not None else "未知"))
    if arch is not None and arch < 12:
        print("! 本机不是 Blackwell：requirements.txt 里的 cu128 两行需换成 cu124。")

    py = ensure_env(args, conda)
    if py is None:
        return 4

    if args.check_only:
        problems = self_check(py, "自检")
    else:
        problems = self_check(py, "自检-安装前")
        if problems:
            print("\n[安装] pip install -r requirements.txt")
            install_requirements(py, args)
            problems = self_check(py, "自检-安装后")
        if problems and any("gsplat" in x for x in problems):
            print("\n[gsplat] 需要手工源码编译：")
            install_gsplat_hint(py)
            problems = self_check(py, "自检-编译提示后")

    print("\n=== 结果 ===")
    print("解释器: %s" % py)
    if problems:
        print("不满足: " + "; ".join(problems))
        return 1
    print("全部满足。调用示例:")
    print('  "%s" tools/splat_render_gpu.py --ply data\\splat.ply --out ref.png '
          '--eye 0,-2.6,1.6 --target 0,0,1.2 --fov-deg 65 --res 900' % py)
    return 0


if __name__ == "__main__":
    sys.exit(main())
