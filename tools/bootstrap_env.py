"""一键初始化本项目所需的两套 Python 环境（幂等，可重复执行）。

背景：gsplat 的预编译 wheel 只有 cp310，而系统 Python 是 3.13；本机也没有 nvcc，
所以源码编译路线不可行。因此需要：
  - 系统 Python：numpy / scipy / pillow / numba（图像、切片、闸门）
  - conda s2m310：Python 3.10 + torch 2.4.1+cu124 + gsplat 1.5.3+pt24cu124（渲染）

用法:
    python tools/bootstrap_env.py                 # 在线安装（缺什么补什么）
    python tools/bootstrap_env.py --check-only     # 只体检，不改环境
    python tools/bootstrap_env.py --wheels D:\\wheels  # 离线：只从本地 wheels 目录装

退出码非 0 表示环境仍不满足要求，输出里会指出缺什么。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

TORCH_VERSION = "2.4.1"
TORCH_INDEX = "https://download.pytorch.org/whl/cu124"
# Blackwell（sm_120+）没有 cu124 内核，必须换 cu128 的 torch；gsplat 则只能源码编译
TORCH_VERSION_MODERN = "2.7.1"
TORCH_INDEX_MODERN = "https://download.pytorch.org/whl/cu128"
GSPLAT_SPEC = "gsplat==1.5.3"
GSPLAT_WHEEL_URL = ("https://github.com/nerfstudio-project/gsplat/releases/download/v1.5.3/"
                    "gsplat-1.5.3%2Bpt24cu124-cp310-cp310-win_amd64.whl")
ENV_NAME = "s2m310"
SYSTEM_PKGS = ["numpy", "scipy", "pillow", "numba"]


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


def find_conda():
    exe = shutil.which("conda")
    if exe:
        return exe
    # 常见安装位置：%LOCALAPPDATA%\miniconda3 与 %USERPROFILE%\miniconda3
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("USERPROFILE", "")):
        cand = os.path.join(base, "miniconda3", "Scripts", "conda.exe")
        if base and os.path.exists(cand):
            return cand
    return None


def gpu_compute_major():
    """首块显卡的 compute capability 主版本号；查不到返回 None。"""
    ok, out = run(["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"], quiet=True)
    if not ok:
        return None
    try:
        return int(float(out.strip().splitlines()[0]))
    except Exception:
        return None


def env_python(conda, name):
    """解析 conda 环境里的 python 路径（不依赖 conda run，避免其输出污染）。"""
    ok, out = run([conda, "env", "list", "--json"], quiet=True)
    if ok:
        try:
            for p in json.loads(out).get("envs", []):
                if os.path.basename(p).lower() == name.lower():
                    py = os.path.join(p, "python.exe")
                    if os.path.exists(py):
                        return py
        except Exception:
            pass
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "miniconda3", "envs", name)
    py = os.path.join(base, "python.exe")
    return py if os.path.exists(py) else None


def py_check(py, code):
    ok, out = run([py, "-c", code], quiet=True)
    return ok, out.strip()


def pip_install(py, specs, wheels=None, extra_index=None):
    cmd = [py, "-m", "pip", "install", "--disable-pip-version-check"]
    if wheels:
        cmd += ["--no-index", "--find-links", wheels]
    elif extra_index:
        cmd += ["--index-url", extra_index]
    cmd += list(specs)
    return run(cmd)[0]


def ensure_system(args):
    print("[1/3] 系统 Python 依赖: %s" % ", ".join(SYSTEM_PKGS))
    missing = []
    for pkg, mod in [("numpy", "numpy"), ("scipy", "scipy"), ("pillow", "PIL"), ("numba", "numba")]:
        ok, _ = py_check(sys.executable, "import %s" % mod)
        if not ok:
            missing.append(pkg)
    if not missing:
        print("  已满足")
        return True
    if args.check_only:
        print("  缺少: %s" % ", ".join(missing))
        return False
    return pip_install(sys.executable, missing, wheels=args.wheels)


def ensure_render_env(args, conda):
    print("[2/3] 渲染环境: conda %s (Python 3.10)" % ENV_NAME)
    py = env_python(conda, ENV_NAME)
    if py is None:
        if args.check_only:
            print("  环境不存在")
            return None
        print("  创建环境中（conda create）...")
        ok, _ = run([conda, "create", "-n", ENV_NAME, "python=3.10", "-y"], timeout=1800)
        py = env_python(conda, ENV_NAME)
        if py is None:
            print("  ! 创建失败。请检查 conda 是否可用、能否联网。")
            return None
    print("  python: %s" % py)
    return py


def ensure_render_pkgs(args, py):
    arch = gpu_compute_major()
    modern = arch is not None and arch >= 12        # Blackwell: cu124 内核不存在
    torch_pin = TORCH_VERSION_MODERN if modern else TORCH_VERSION
    torch_index = TORCH_INDEX_MODERN if modern else TORCH_INDEX
    print("[3/3] 渲染依赖: torch %s, %s" % (torch_pin, GSPLAT_SPEC))

    ok, ver = py_check(py, "import torch;print(torch.__version__)")
    torch_ok = ok and ver.startswith(torch_pin)
    if torch_ok:
        print("  torch 已满足: %s" % ver)
    elif args.check_only:
        print("  torch 缺失或版本不符: %s (期望 %s)" % (ver or "missing", torch_pin))
    elif modern:
        print("  ! 显卡是 Blackwell (sm_%d.0)，预编译的 cu124 路线不可用，已跳过安装。" % arch)
        print("    见 docs/ENV_NOTES.md §2.1：装 torch %s+cu128，再用 vcvars64 源码编译 gsplat。"
              % TORCH_VERSION_MODERN)
        return False
    else:
        pip_install(py, ["torch==%s" % torch_pin], wheels=args.wheels, extra_index=torch_index)

    ok, ver = py_check(py, "import gsplat;print(gsplat.__version__)")
    if ok and ver.startswith("1.5.3"):
        print("  gsplat 已满足: %s" % ver)
    elif args.check_only:
        print("  gsplat 缺失或版本不符: %s" % (ver or "missing"))
    elif modern:
        print("  ! Blackwell 没有可用的 gsplat 预编译 wheel，需源码编译（见 docs/ENV_NOTES.md §2.1）。")
        return False
    else:
        spec = GSPLAT_WHEEL_URL
        if args.wheels:
            spec = GSPLAT_SPEC           # 从本地 wheel 目录解析
        pip_install(py, [spec], wheels=args.wheels)

    if not args.check_only:
        pip_install(py, ["numpy", "pillow"], wheels=args.wheels)

    # 必须真跑一次 kernel：cu124 在 sm_120 上 torch.cuda.is_available() 仍返回 True，
    # 直到真正启动内核才报 "no kernel image is available"。
    ok, out = py_check(py, "import torch;a=torch.randn(256,256,device='cuda');print("
                           "torch.cuda.get_device_name(0), float((a@a).sum()))")
    if ok:
        print("  CUDA 内核: %s" % out)
    else:
        print("  CUDA 内核不可用（注意 is_available() 可能是假阳性）")
        tail = out.strip().splitlines()[-1:] if out.strip() else []
        if tail:
            print("  %s" % tail[0])
    return ok and torch_ok


def main():
    p = argparse.ArgumentParser(description="Bootstrap Python environments for splat-to-model.")
    p.add_argument("--check-only", action="store_true", help="只体检，不修改")
    p.add_argument("--wheels", default=None, help="离线 wheel 目录（配合 --no-index 安装）")
    p.add_argument("--skip-system", action="store_true")
    args = p.parse_args()

    print("=== splat-to-model 环境初始化 ===")
    if args.wheels and not os.path.isdir(args.wheels):
        print("! --wheels 目录不存在: %s" % args.wheels)
        return 2

    conda = find_conda()
    if conda is None:
        print("! 未找到 conda。请安装 Miniconda 或把 conda 加入 PATH。")
        return 3
    print("conda: %s" % conda)

    ok_sys = True if args.skip_system else ensure_system(args)
    py = ensure_render_env(args, conda)
    if py is None:
        print("\n结论: 渲染环境不可用")
        return 4
    ok_cuda = ensure_render_pkgs(args, py)

    print("\n=== 结果 ===")
    print("系统 Python: %s" % ("OK" if ok_sys else "不满足"))
    print("渲染 Python: %s" % py)
    print("CUDA 可用: %s" % ("是" if ok_cuda else "否/未检查"))
    print("\n渲染调用示例:")
    print('  "%s" tools/splat_render_gpu.py --ply data\\splat.ply --out ref.png '
          '--eye 0,-2.6,1.6 --target 0,0,1.2 --fov-deg 65 --res 900' % py)
    return 0 if (ok_sys and ok_cuda) else 1


if __name__ == "__main__":
    sys.exit(main())
