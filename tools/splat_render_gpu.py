"""3DGS .ply 参考图渲染（gsplat CUDA 光栅化）。

环境要求（见 docs/ENV_NOTES.md）:
  conda env s2m310 (Python 3.10) + torch 2.7.1+cu128 + gsplat 1.5.3（源码编译，CUDA_ARCH 12.0）
  运行: C:\\Users\\zxq\\miniconda3\\envs\\s2m310\\python.exe tools/splat_render_gpu.py ...
  （旧机是 torch 2.4.1+cu124 + 预编译 wheel；本机 RTX 5060 是 sm_120，cu124 内核不可用）

相机约定与 tools/splat_render.py、Blender 一致:
  c2w 为 OpenGL 相机系（+X 右, +Y 上, -Z 前），本工具内部转成 gsplat/COLMAP 的 world-to-camera。
  ply 上轴通过 --ply-up 声明，Y-up 时绕 X 轴 +90° 转到 Blender Z-up。

用法:
    # look-at 单帧
    python tools/splat_render_gpu.py --ply data/splat.ply --out ref.png \
        --eye 0,-2.6,1.6 --target 0.4,1.6,1.2 --fov-deg 65 --res 1024

    # 米制 + 地板归零（模型以米建模时必给，否则参考图与模型整体错位）
    python tools/splat_render_gpu.py --ply data/splat.ply --out ref.png \
        --up-vector=0.009154,0.915860,0.401393 --unit-scale 0.3384 --floor-units=-3.9811 \
        --eye 0,-2.2,1.6 --target 0,1.5,1.2 --fov-deg 65 --res 900

    # 相机清单批量
    python tools/splat_render_gpu.py --ply data/splat.ply --cameras cameras.json --out-dir renders/ref
"""
import argparse
import json
import math
import os

import numpy as np
import torch

from gsplat import rasterization

sys_path_tools = os.path.dirname(os.path.abspath(__file__))
if sys_path_tools not in __import__("sys").path:
    __import__("sys").path.insert(0, sys_path_tools)
import ply_io


def open_ply_memmap(ply_path):
    types = {"float": "<f4", "float32": "<f4", "double": "<f8", "float64": "<f8",
             "uchar": "u1", "uint8": "u1", "char": "i1", "int8": "i1",
             "int": "<i4", "int32": "<i4"}
    props, n_verts, offset = [], 0, 0
    with open(ply_path, "rb") as f:
        while True:
            line = f.readline()
            if not line:
                raise ValueError("Unexpected EOF before end_header")
            s = line.decode("ascii", "replace").strip()
            if s.startswith("element vertex"):
                n_verts = int(s.split()[-1])
            elif s.startswith("property"):
                _, typ, name = s.split()
                if typ not in types:
                    raise ValueError("Unsupported property type %r (%s)" % (typ, name))
                props.append((name, types[typ]))
            elif s == "end_header":
                offset = f.tell()
                break
    return np.memmap(ply_path, dtype=np.dtype(props), mode="r", offset=offset, shape=(n_verts,))


def up_matrix(ply_up):
    if ply_up.upper() == "Y":
        return np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float64)
    return np.eye(3, dtype=np.float64)


def load_splats(ply_path, ply_up="Y", up_vector=None, device="cuda",
                unit_scale=1.0, floor_units=None):
    """返回 gsplat 需要的 carries。up_vector 优先于 ply_up（支持任意倾斜模型）。

    unit_scale: ply 单位 → 米，`means` 与 `scales` 同乘（四元数不缩放）。
    floor_units: 旋转后 ply 单位下的地面 z；给定时把地板平移到 z=0，
                 使渲染帧与「模型以地板为 0」的约定一致（否则整体差 floor_units*scale）。
    """
    arr = open_ply_memmap(ply_path)
    names = arr.dtype.names or ()
    for k in ("x", "y", "z", "scale_0", "scale_1", "scale_2", "opacity"):
        if k not in names:
            raise ValueError("Not a 3DGS ply, missing %r" % k)

    if up_vector:
        R_up = ply_io.rotation_from_up_vector([float(v) for v in up_vector.split(",")])
    else:
        R_up = up_matrix(ply_up)
    Rq_wxyz = arr["rot_0"], arr["rot_1"], arr["rot_2"], arr["rot_3"] if all(
        k in names for k in ("rot_0", "rot_1", "rot_2", "rot_3")) else None

    means = np.stack([arr["x"], arr["y"], arr["z"]], axis=1).astype(np.float32) @ R_up.T.astype(np.float32)
    scales = np.stack([np.exp(arr["scale_%d" % i]) for i in range(3)], axis=1).astype(np.float32)
    if unit_scale != 1.0:
        means = means * np.float32(unit_scale)
        scales = scales * np.float32(unit_scale)
    if floor_units is not None:
        means[:, 2] -= np.float32(floor_units * unit_scale)

    if Rq_wxyz is None:
        quats = np.zeros((len(arr), 4), np.float32)
        quats[:, 0] = 1.0
    else:
        w, x, y, z = [np.asarray(v, np.float32) for v in Rq_wxyz]
        n = np.sqrt(w * w + x * x + y * y + z * z)
        n = np.where(n < 1e-12, 1.0, n)
        # ply 存 (w,x,y,z)；转到 Z-up 需要左乘 R_up，用四元数乘法实现
        q = np.stack([w / n, x / n, y / n, z / n], axis=1)
        quats = (quat_mul(quat_from_matrix(R_up), q)).astype(np.float32)

    opacities = (1.0 / (1.0 + np.exp(-arr["opacity"].astype(np.float32)))).astype(np.float32)

    dc = np.stack([arr["f_dc_%d" % i] for i in range(3)], axis=1).astype(np.float32)
    rest_names = [n for n in ("f_rest_%d" % i for i in range(45)) if n in names]
    k = len(rest_names) // 3
    if k > 0:
        rest = np.stack([arr[n] for n in rest_names[: k * 3]], axis=1).astype(np.float32)
        # 排布: f_rest[c*15 + j] = 通道 c 的第 j 个非 DC 系数
        rest = rest.reshape(len(arr), 3, 15)[:, :, :k].transpose(0, 2, 1)
        sh = np.concatenate([dc[:, None, :], rest], axis=1)
    else:
        sh = dc[:, None, :]

    t = lambda a: torch.as_tensor(a, device=device)
    return {"means": t(means), "quats": t(quats), "scales": t(scales),
            "opacities": t(opacities), "colors": t(sh), "count": len(arr)}


def quat_from_matrix(R):
    """3x3 旋转矩阵 -> (w,x,y,z)。"""
    tr = R[0, 0] + R[1, 1] + R[2, 2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        return np.array([0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s])
    i = int(np.argmax([R[0, 0], R[1, 1], R[2, 2]]))
    if i == 0:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        return np.array([(R[2, 1] - R[1, 2]) / s, 0.25 * s, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s])
    if i == 1:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        return np.array([(R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s, 0.25 * s, (R[1, 2] + R[2, 1]) / s])
    s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
    return np.array([(R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, 0.25 * s])


def quat_mul(a, b):
    """(w,x,y,z) x (w,x,y,z)，a 可广播到 b 的行数。"""
    a = np.atleast_2d(a)
    b = np.atleast_2d(b)
    aw, ax, ay, az = a[:, 0], a[:, 1], a[:, 2], a[:, 3]
    bw, bx, by, bz = b[:, 0], b[:, 1], b[:, 2], b[:, 3]
    return np.stack([
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    ], axis=1)


def camera_from_lookat(eye, target, up, fov_deg, width, height):
    eye = np.asarray(eye, np.float64)
    target = np.asarray(target, np.float64)
    fwd = target - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.asarray(up, np.float64))
    right /= np.linalg.norm(right)
    true_up = np.cross(right, fwd)
    R = np.stack([right, true_up, -fwd], axis=1)      # OpenGL 基
    c2w = np.eye(4)
    c2w[:3, :3] = R
    c2w[:3, 3] = eye
    fy = 0.5 * height / math.tan(math.radians(fov_deg) / 2.0)
    return {"id": "lookat", "c2w": c2w.tolist(), "fx": fy, "fy": fy,
            "cx": width / 2.0, "cy": height / 2.0, "width": width, "height": height}


def render(splats, cam, bg=(0.0, 0.0, 0.0), scale=1.0):
    W = int(round(cam["width"] * scale))
    H = int(round(cam["height"] * scale))
    fx, fy = cam["fx"] * scale, cam["fy"] * scale
    cx, cy = cam["cx"] * scale, cam["cy"] * scale

    c2w = torch.as_tensor(np.asarray(cam["c2w"], np.float32), device=splats["means"].device)
    # gsplat 期望 world-to-camera，且相机系为 COLMAP 约定（+Z 前, +Y 下）。
    # 我们的 c2w 是 OpenGL（-Z 前, +Y 上），左乘 diag(1,-1,-1) 完成约定切换。
    flip = torch.diag(torch.tensor([1.0, -1.0, -1.0, 1.0], device=c2w.device))
    w2c = torch.inverse(c2w @ flip)

    Ks = torch.tensor([[fx, 0.0, cx], [0.0, fy, cy], [0.0, 0.0, 1.0]],
                      dtype=torch.float32, device=c2w.device).unsqueeze(0)

    colors = splats["colors"]
    sh_degree = int(round(math.sqrt(colors.shape[1]))) - 1

    img, alpha, _ = rasterization(
        means=splats["means"], quats=splats["quats"], scales=splats["scales"],
        opacities=splats["opacities"], colors=colors,
        viewmats=w2c.unsqueeze(0), Ks=Ks, width=W, height=H,
        sh_degree=sh_degree, render_mode="RGB+ED",   # RGB + 期望深度（相机 z）
    )
    out = img[0]
    rgb, depth = out[..., :3], out[..., 3]          # 先拆再 clamp，否则深度会被夹到 1
    rgb = rgb.clamp(0, 1)
    a = alpha[0].clamp(0, 1)                       # (H,W,1)
    bg_t = torch.tensor(bg, dtype=torch.float32, device=rgb.device).view(1, 1, 3)
    rgb = rgb + (1.0 - a) * bg_t                   # 手工合成背景，避开 gsplat 的 backgrounds 形状约束
    rgb = rgb.clamp(0, 1).cpu().numpy()
    return ((rgb * 255.0 + 0.5).astype(np.uint8), a[..., 0].cpu().numpy(),
            depth.cpu().numpy().astype(np.float32), int(splats["count"]))


def parse_args():
    p = argparse.ArgumentParser(description="Render 3DGS .ply with gsplat (CUDA).")
    p.add_argument("--ply", required=True)
    p.add_argument("--out")
    p.add_argument("--out-dir")
    p.add_argument("--cameras")
    p.add_argument("--depth", action="store_true",
                   help="同时保存每像素期望深度（<id>_depth.npy，相机 z 方向，单位=场景米）")
    p.add_argument("--eye")
    p.add_argument("--target")
    p.add_argument("--up-world", default="0,0,1")
    p.add_argument("--fov-deg", type=float, default=60.0)
    p.add_argument("--res", type=int, default=1024)
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--ply-up", default="Y", choices=["Y", "Z"])
    p.add_argument("--up-vector", default=None, help="任意上方向 x,y,z（优先级高于 --ply-up）")
    p.add_argument("--unit-scale", type=float, default=1.0,
                   help="ply 单位 → 米（means 与 scales 同乘）。米制建模时必须给")
    p.add_argument("--floor-units", type=float, default=None,
                   help="旋转后 ply 单位下的地面 z；给定则把地板平移到 z=0（配合 --unit-scale）")
    p.add_argument("--bg", default="0,0,0")
    return p.parse_args()


def main():
    args = parse_args()
    from PIL import Image

    bg = tuple(float(v) for v in args.bg.split(","))
    print("Loading %s ..." % args.ply)
    if args.floor_units is not None and args.unit_scale == 1.0:
        raise SystemExit("--floor-units 需要配合 --unit-scale（否则平移量单位不明）")
    print("frame: unit_scale=%g floor_units=%s up=%s"
          % (args.unit_scale, args.floor_units, args.up_vector or ("ply-up " + args.ply_up)))
    splats = load_splats(args.ply, ply_up=args.ply_up, up_vector=args.up_vector,
                         unit_scale=args.unit_scale, floor_units=args.floor_units)
    print("Loaded %d gaussians, SH degree %d" % (splats["count"], int(round(math.sqrt(splats["colors"].shape[1]))) - 1))

    if args.cameras:
        with open(args.cameras, "r", encoding="utf-8") as f:
            cams = json.load(f)
        if isinstance(cams, dict):
            cams = cams.get("cameras", [])
        out_dir = os.path.abspath(args.out_dir or "renders/ref")
        os.makedirs(out_dir, exist_ok=True)
        for cam in cams:
            img, alpha, depth, n = render(splats, cam, bg=bg, scale=args.scale)
            dst = os.path.join(out_dir, "%s.png" % cam.get("id", "cam"))
            Image.fromarray(img).save(dst)
            if args.depth:
                np.save(os.path.join(out_dir, "%s_depth.npy" % cam.get("id", "cam")), depth)
            print("  %-24s coverage %.1f%% -> %s" % (cam.get("id", "cam"), 100.0 * float((alpha > 0.05).mean()), dst))
        return

    if not (args.eye and args.target and args.out):
        raise SystemExit("need --cameras/--out-dir or --eye/--target/--out")
    cam = camera_from_lookat(
        [float(v) for v in args.eye.split(",")],
        [float(v) for v in args.target.split(",")],
        [float(v) for v in args.up_world.split(",")],
        args.fov_deg, args.res, args.res)
    img, alpha, depth, n = render(splats, cam, bg=bg, scale=args.scale)
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    Image.fromarray(img).save(out)
    if args.depth:
        np.save(os.path.splitext(out)[0] + "_depth.npy", depth)
    print("Rendered -> %s (coverage %.1f%%)" % (out, 100.0 * float((alpha > 0.05).mean())))


if __name__ == "__main__":
    main()
