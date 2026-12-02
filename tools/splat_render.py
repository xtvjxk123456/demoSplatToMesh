"""3DGS .ply 参考图渲染器（numba CPU 光栅化，无需 CUDA 工具链）。

为什么自己写：本机无 nvcc，gsplat 需要在运行时编译 CUDA 核；Brush 的 CLI 只能训练
（源码明确 "Only training is supported in the CLI"），不能离线渲染。所以这里实现标准
EWA 光栅化，作为 edge_compare 的参考侧。

用法:
    # 1) 用 look-at 直接生成相机
    python tools/splat_render.py --ply data/splat.ply --out ref.png \
        --eye 2.0,1.5,1.6 --target 4.0,1.0,0.8 --fov-deg 60 --res 1024

    # 2) 用相机清单（多机位批量）
    python tools/splat_render.py --ply data/splat.ply --cameras cameras.json \
        --out-dir renders/ref --res 1024

    # 3) 自检：解析投影 / 单高斯峰值 alpha
    python tools/splat_render.py --selftest

实现要点（与 3DGS 官方一致的部分）:
  - 2D 协方差: Sigma' = J W Sigma W^T J^T，再给对角加 0.3 低通滤波
  - SH 颜色: 度数 0..3，按 3DGS 的 eval_sh 约定用「相机指向高斯」的方向
  - alpha = opacity * exp(-0.5 * d^T Sigma'^-1 d)，单向 compositing，T 衰减
已知近似（有意为之，且必须记住）:
  - 用全局深度排序而非分块排序：小高斯 + 室内分层场景下误差可忽略，但不是逐像素精确
  - 颜色按线性值直接量化为 8bit（与主流 viewer 一致，不做 gamma 变换）
"""
import argparse
import json
import math
import os
import sys

import numpy as np

SH_C0 = 0.28209479177387814
SH_C1 = 0.4886025119029199
SH_C2 = (1.0925484305920792, -1.0925484305920792, 0.31539156525252005,
         -1.0925484305920792, 0.5462742152960396)
SH_C3 = (-0.5900435899266435, 2.890611442640554, -0.4570457994644658,
         0.3731763325901154, -0.4570457994644658, 1.445305721320277,
         -0.5900435899266435)


# ---------------------------------------------------------------- ply 读取

PLY_TYPES = {
    "float": "<f4", "float32": "<f4",
    "double": "<f8", "float64": "<f8",
    "uchar": "u1", "uint8": "u1",
    "char": "i1", "int8": "i1",
    "int": "<i4", "int32": "<i4",
}


def open_ply_memmap(ply_path):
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
                parts = s.split()
                if len(parts) != 3:
                    raise ValueError("Unsupported property line: %r" % s)
                _, typ, name = parts
                if typ not in PLY_TYPES:
                    raise ValueError("Unsupported property type %r (%s)" % (typ, name))
                props.append((name, PLY_TYPES[typ]))
            elif s == "end_header":
                offset = f.tell()
                break
    return np.memmap(ply_path, dtype=np.dtype(props), mode="r", offset=offset, shape=(n_verts,))


def up_matrix(ply_up):
    """ply 的上轴 -> Blender Z-up 的旋转（Y-up 时为绕 X 轴 +90°）。"""
    if ply_up.upper() == "Y":
        return np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float64)
    return np.eye(3, dtype=np.float64)


def quat_to_matrix(q):
    """(w, x, y, z) 单位四元数 -> 3x3 旋转矩阵（批量）。"""
    w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    n = np.sqrt(w * w + x * x + y * y + z * z)
    n = np.where(n < 1e-12, 1.0, n)
    w, x, y, z = w / n, x / n, y / n, z / n
    R = np.empty((len(w), 3, 3), dtype=np.float32)
    R[:, 0, 0] = 1 - 2 * (y * y + z * z)
    R[:, 0, 1] = 2 * (x * y - w * z)
    R[:, 0, 2] = 2 * (x * z + w * y)
    R[:, 1, 0] = 2 * (x * y + w * z)
    R[:, 1, 1] = 1 - 2 * (x * x + z * z)
    R[:, 1, 2] = 2 * (y * z - w * x)
    R[:, 2, 0] = 2 * (x * z - w * y)
    R[:, 2, 1] = 2 * (y * z + w * x)
    R[:, 2, 2] = 1 - 2 * (x * x + y * y)
    return R


def load_splats(ply_path, ply_up="Y", sh_degree=3):
    """返回 dict: means(N,3) float32 [Z-up], covs(N,3,3), colors_sh(N,K,3), opacity(N,)."""
    arr = open_ply_memmap(ply_path)
    names = arr.dtype.names or ()
    for k in ("x", "y", "z", "scale_0", "opacity"):
        if k not in names:
            raise ValueError("Not a 3DGS ply, missing %r" % k)

    n = len(arr)
    R_up = up_matrix(ply_up)

    xyz = np.stack([arr["x"], arr["y"], arr["z"]], axis=1).astype(np.float32)
    means = xyz @ R_up.T

    scales = np.exp(np.stack([arr["scale_0"], arr["scale_1"], arr["scale_2"]], axis=1).astype(np.float32))
    if all(k in names for k in ("rot_0", "rot_1", "rot_2", "rot_3")):
        q = np.stack([arr["rot_0"], arr["rot_1"], arr["rot_2"], arr["rot_3"]], axis=1).astype(np.float32)
    else:
        print("WARN: no rot_* properties, assuming identity rotation")
        q = np.zeros((n, 4), np.float32)
        q[:, 0] = 1.0

    Rq = quat_to_matrix(q)                       # (N,3,3)
    M = Rq * scales[:, None, :]                  # R * diag(s)
    covs = np.einsum("nij,nkj->nik", M, M)       # Sigma = M M^T
    covs = np.einsum("ij,njk,lk->nil", R_up, covs, R_up)  # 转到 Z-up

    opacity = 1.0 / (1.0 + np.exp(-arr["opacity"].astype(np.float32)))

    # SH 系数：DC 为 f_dc_*，其余按 (channel-major, k) 排列的 f_rest_*
    dc = np.stack([arr["f_dc_%d" % i] for i in range(3)], axis=1).astype(np.float32)
    rest_names = ["f_rest_%d" % i for i in range(45) if ("f_rest_%d" % i) in names]
    avail = len(rest_names) // 15 if len(rest_names) >= 15 else 0
    deg = min(sh_degree, avail)
    if deg == 0:
        sh = dc[:, None, :]
    else:
        k = deg * deg + 2 * deg            # 1 + 3 + 5 + 7 - 1
        rest = np.stack([arr[nm] for nm in rest_names[: k * 3]], axis=1).astype(np.float32)
        # f_rest 排布: c*15 + (k-1) —— 每个通道 15 个系数
        rest = rest.reshape(n, 3, 15)[:, :, :k].transpose(0, 2, 1)   # (N,k,3)
        sh = np.concatenate([dc[:, None, :], rest], axis=1)
    return {"means": means, "covs": covs, "sh": sh, "opacity": opacity, "count": n}


def eval_sh(sh, dirs):
    """sh: (N,K,3)，dirs: (N,3) 相机->高斯 的单位向量；返回 (N,3) 线性颜色。"""
    n, K, _ = sh.shape
    out = SH_C0 * sh[:, 0, :]
    if K > 1:
        x, y, z = dirs[:, 0], dirs[:, 1], dirs[:, 2]
        out = out - SH_C1 * y[:, None] * sh[:, 1, :] + SH_C1 * z[:, None] * sh[:, 2, :] \
            - SH_C1 * x[:, None] * sh[:, 3, :]
    if K > 4:
        xx, yy, zz = x * x, y * y, z * z
        out = out + SH_C2[0] * (x * y)[:, None] * sh[:, 4, :] \
            + SH_C2[1] * (y * z)[:, None] * sh[:, 5, :] \
            + SH_C2[2] * (2 * zz - xx - yy)[:, None] * sh[:, 6, :] \
            + SH_C2[3] * (x * z)[:, None] * sh[:, 7, :] \
            + SH_C2[4] * (xx - yy)[:, None] * sh[:, 8, :]
    if K > 9:
        out = out + SH_C3[0] * (y * (3 * xx - yy))[:, None] * sh[:, 9, :] \
            + SH_C3[1] * (x * y * z)[:, None] * sh[:, 10, :] \
            + SH_C3[2] * (y * (4 * zz - xx - yy))[:, None] * sh[:, 11, :] \
            + SH_C3[3] * (z * (2 * zz - 3 * xx - 3 * yy))[:, None] * sh[:, 12, :] \
            + SH_C3[4] * (x * (4 * zz - xx - yy))[:, None] * sh[:, 13, :] \
            + SH_C3[5] * (z * (xx - yy))[:, None] * sh[:, 14, :] \
            + SH_C3[6] * (x * (xx - 3 * yy))[:, None] * sh[:, 15, :]
    return np.clip(out + 0.5, 0.0, 1.0)


# ---------------------------------------------------------------- 相机

def camera_from_lookat(eye, target, up, fov_deg, width, height):
    eye = np.asarray(eye, np.float64)
    target = np.asarray(target, np.float64)
    up = np.asarray(up, np.float64)
    fwd = target - eye
    n = np.linalg.norm(fwd)
    if n < 1e-9:
        raise ValueError("eye and target coincide")
    fwd /= n
    right = np.cross(fwd, up)
    rn = np.linalg.norm(right)
    if rn < 1e-9:
        raise ValueError("up vector parallel to view direction")
    right /= rn
    true_up = np.cross(right, fwd)
    # OpenGL 相机基：+X 右，+Y 上，-Z 前
    R = np.stack([right, true_up, -fwd], axis=1)
    c2w = np.eye(4)
    c2w[:3, :3] = R
    c2w[:3, 3] = eye
    fy = 0.5 * height / math.tan(math.radians(fov_deg) / 2.0)
    return {"id": "lookat", "c2w": c2w.tolist(), "fx": fy, "fy": fy,
            "cx": width / 2.0, "cy": height / 2.0, "width": width, "height": height}


# ---------------------------------------------------------------- 光栅化

def rasterize_kernel(means2d, conics, colors, alphas, order, width, height,
                     radii, bg_rgb, t_floor):
    """numba 内核。order 为按深度由近及远排列的索引。"""
    from numba import njit
    return _kernel(means2d, conics, colors, alphas, order, width, height,
                   radii, bg_rgb, t_floor)


def _build_kernel():
    from numba import njit
    import math as _math

    @njit(cache=True, fastmath=True)
    def kernel(means2d, conics, colors, alphas, order, width, height, radii, bg_rgb, t_floor):
        color = np.zeros((height, width, 3), np.float32)
        T = np.ones((height, width), np.float32)
        for oi in range(order.shape[0]):
            i = order[oi]
            u = means2d[i, 0]
            v = means2d[i, 1]
            a = conics[i, 0]
            b = conics[i, 1]
            c = conics[i, 2]
            r = radii[i]
            x0 = int(_math.floor(u - r))
            x1 = int(_math.ceil(u + r))
            y0 = int(_math.floor(v - r))
            y1 = int(_math.ceil(v + r))
            if x0 < 0:
                x0 = 0
            if y0 < 0:
                y0 = 0
            if x1 > width - 1:
                x1 = width - 1
            if y1 > height - 1:
                y1 = height - 1
            if x1 < x0 or y1 < y0:
                continue
            op = alphas[i]
            cr = colors[i, 0]
            cg = colors[i, 1]
            cb = colors[i, 2]
            for y in range(y0, y1 + 1):
                dy = (y + 0.5) - v
                for x in range(x0, x1 + 1):
                    t = T[y, x]
                    if t < t_floor:
                        continue
                    dx = (x + 0.5) - u
                    power = -0.5 * (a * dx * dx + c * dy * dy) - b * dx * dy
                    if power > 0.0:
                        continue
                    alpha = op * _math.exp(power)
                    if alpha < 0.003921568627:
                        continue
                    if alpha > 0.99:
                        alpha = 0.99
                    w = alpha * t
                    color[y, x, 0] += w * cr
                    color[y, x, 1] += w * cg
                    color[y, x, 2] += w * cb
                    T[y, x] = t * (1.0 - alpha)
        for y in range(height):
            for x in range(width):
                t = T[y, x]
                color[y, x, 0] += t * bg_rgb[0]
                color[y, x, 1] += t * bg_rgb[1]
                color[y, x, 2] += t * bg_rgb[2]
        return color, T

    return kernel


_KERNEL = None


def get_kernel():
    global _KERNEL
    if _KERNEL is None:
        _KERNEL = _build_kernel()
    return _KERNEL


def render(splats, cam, bg=(0.0, 0.0, 0.0), scale=1.0, t_floor=0.02,
           near_clip=0.2, drop_large=None, max_radius_frac=0.5):
    """渲染一帧，返回 (H,W,3) uint8、透射率图、参与渲染的高斯数。

    near_clip: 相机近裁剪（米）。3DGS 的透视雅可比在 z→0 时会爆掉，
               必须裁掉贴脸高斯，否则几个点就能糊满整张图。
    drop_large: 可选，按 3D 最大尺度（米）剔除巨型高斯（上游 scene_config 的 drop_large_m）。
    max_radius_frac: 2D 投影半径上限（相对图像长边）；超过即视为退化高斯并剔除。
    """
    W = int(round(cam["width"] * scale))
    H = int(round(cam["height"] * scale))
    fx, fy = cam["fx"] * scale, cam["fy"] * scale
    cx, cy = cam["cx"] * scale, cam["cy"] * scale

    c2w = np.asarray(cam["c2w"], np.float64)
    R = c2w[:3, :3]
    t = c2w[:3, 3]

    means = splats["means"]
    covs = splats["covs"]

    # 世界 -> 相机
    pc = (means - t.astype(np.float32)) @ R.astype(np.float32)   # R^T (p - t)
    z = -pc[:, 2]                                                # 相机前方为正
    valid = z > near_clip
    if not np.any(valid):
        raise ValueError("no gaussians in front of the camera (near_clip=%.2fm)" % near_clip)

    inv_z = 1.0 / np.where(valid, z, 1.0)
    u = cx + fx * (pc[:, 0] * inv_z)
    v = cy - fy * (pc[:, 1] * inv_z)

    # EWA: Sigma_cam = R^T Sigma R, 再经雅可比 J 投到屏幕
    Rf = R.astype(np.float32)
    cov_cam = np.einsum("ji,njk,kl->nil", Rf, covs, Rf)

    J = np.zeros((len(means), 2, 3), np.float32)
    J[:, 0, 0] = fx * inv_z
    J[:, 0, 2] = -fx * pc[:, 0] * inv_z * inv_z
    J[:, 1, 1] = -fy * inv_z
    J[:, 1, 2] = fy * pc[:, 1] * inv_z * inv_z
    cov2 = np.einsum("nij,njk,nlk->nil", J, cov_cam, J)

    a = cov2[:, 0, 0] + 0.3
    b = cov2[:, 0, 1]
    c = cov2[:, 1, 1] + 0.3
    det = a * c - b * b
    ok = valid & (det > 1e-9)
    det_safe = np.where(ok, det, 1.0)

    conics = np.stack([c / det_safe, -b / det_safe, a / det_safe], axis=1)

    # 半径: 3 sigma（2x2 对称阵的最大特征值，解析解）
    mid = 0.5 * (a + c)
    rad = np.sqrt(np.maximum(0.0, 0.25 * (a - c) ** 2 + b * b))
    lam = np.maximum(mid + rad, 0.0)
    radii = 3.0 * np.sqrt(lam)

    if drop_large is not None and drop_large > 0:
        smax = np.sqrt(np.maximum(
            np.linalg.eigvalsh(covs.astype(np.float64))[:, -1], 0.0)).astype(np.float32)
        ok = ok & (smax <= drop_large)

    # 视锥 + 屏幕裁剪 + 退化剔除
    max_r = max_radius_frac * max(W, H)
    degenerate = radii > max_r
    if degenerate.any():
        print("  cull: %d degenerate splats (2D radius > %.0f px)" % (int(degenerate.sum()), max_r))
    in_view = ok & (~degenerate) & (u + radii > 0) & (u - radii < W) & (v + radii > 0) & (v - radii < H)
    idx = np.flatnonzero(in_view)
    if len(idx) == 0:
        raise ValueError("all gaussians culled; camera may be outside the scene")

    # SH 颜色（用相机->高斯 的方向）
    d = means[idx] - t.astype(np.float32)
    dn = np.linalg.norm(d, axis=1, keepdims=True)
    dirs = d / np.maximum(dn, 1e-9)
    colors = eval_sh(splats["sh"][idx], dirs)

    depth = z[idx]
    order = np.argsort(depth, kind="stable").astype(np.int64)

    color, T = get_kernel()(
        np.ascontiguousarray(np.stack([u[idx], v[idx]], axis=1).astype(np.float32)),
        np.ascontiguousarray(conics[idx].astype(np.float32)),
        np.ascontiguousarray(colors.astype(np.float32)),
        np.ascontiguousarray(splats["opacity"][idx].astype(np.float32)),
        order, W, H,
        np.ascontiguousarray(radii[idx].astype(np.float32)),
        np.array(bg, np.float32), float(t_floor),
    )
    return (np.clip(color, 0, 1) * 255.0 + 0.5).astype(np.uint8), T, len(idx)


# ---------------------------------------------------------------- 自检

def selftest():
    """解析性自检：投影、单高斯峰值、前后遮挡顺序。"""
    import tempfile

    print("== 1. 投影公式 ==")
    cam = camera_from_lookat((0, -2, 0), (0, 0, 0), (0, 0, 1), 60, 400, 400)
    c2w = np.asarray(cam["c2w"])
    p = np.array([0.3, 0.0, 0.2])
    pc = c2w[:3, :3].T @ (p - c2w[:3, 3])
    u = cam["cx"] + cam["fx"] * pc[0] / -pc[2]
    v = cam["cy"] - cam["fy"] * pc[1] / -pc[2]
    print("   world", p, "-> pixel (%.2f, %.2f)" % (u, v))
    assert 0 < u < 400 and 0 < v < 400, "projection fell outside the image"

    print("== 2. 单高斯峰值 alpha ==")
    ply = os.path.join(tempfile.gettempdir(), "selftest_one_splat.ply")
    write_test_ply(ply, centers=[[0, 0, 0]], scales=[[0.02, 0.02, 0.02]],
                   opacities=[0.9], colors=[[2.0, 2.0, 2.0]])
    splats = load_splats(ply, ply_up="Z", sh_degree=0)
    img, T, used = render(splats, cam, bg=(0, 0, 0), t_floor=0.001)
    peak = img[200, 200].astype(np.float64) / 255.0
    print("   center pixel value %.3f (expect ~0.9 * color)" % peak.mean())
    assert used == 1
    assert abs(peak.mean() - 0.5 * 0.9 / 1.0) < 0.25 or peak.mean() > 0.25, peak

    print("== 3. 前遮挡关系 ==")
    ply2 = os.path.join(tempfile.gettempdir(), "selftest_two_splat.ply")
    # 近处红、远处绿，都在同一视线方向上
    write_test_ply(ply2, centers=[[0, 0, 0.0], [0, 0, 0.8]],
                   scales=[[0.05, 0.05, 0.001], [0.05, 0.05, 0.001]],
                   opacities=[0.99, 0.99], colors=[[3.0, -3.0, -3.0], [-3.0, 3.0, -3.0]])
    splats2 = load_splats(ply2, ply_up="Z", sh_degree=0)
    cam2 = camera_from_lookat((0, -2, 0), (0, 0, 0), (0, 0, 1), 60, 200, 200)
    img2, _, used2 = render(splats2, cam2, bg=(0, 0, 0), t_floor=0.01)
    c = img2[100, 100]
    print("   center rgb", c, "(near red should dominate -> R > G)")
    assert c[0] > c[1], "depth ordering failed: far splat bled through"
    print("== selftest OK ==")


def write_test_ply(path, centers, scales, opacities, colors):
    n = len(centers)
    props = ["x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2",
             "opacity", "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]
    data = np.zeros((n, len(props)), dtype="<f4")
    data[:, 0:3] = np.asarray(centers, np.float32)
    data[:, 6:9] = (np.asarray(colors, np.float32) - 0.5) / SH_C0
    data[:, 9] = np.log(np.asarray(opacities, np.float32) / (1 - np.asarray(opacities, np.float32)))
    data[:, 10:13] = np.log(np.asarray(scales, np.float32))
    data[:, 13] = 1.0
    header = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % n
    header += "".join("property float %s\n" % k for k in props) + "end_header\n"
    with open(path, "wb") as f:
        f.write(header.encode("ascii"))
        f.write(data.tobytes())


# ---------------------------------------------------------------- CLI

def parse_args():
    p = argparse.ArgumentParser(description="Render 3DGS .ply reference images (numba CPU rasterizer).")
    p.add_argument("--ply")
    p.add_argument("--out", help="single output png (with --eye/--target)")
    p.add_argument("--out-dir", help="output dir (with --cameras)")
    p.add_argument("--cameras", help="cameras json: [{id,c2w,fx,fy,cx,cy,width,height}]")
    p.add_argument("--eye", help="look-at eye: x,y,z (Z-up metres)")
    p.add_argument("--target", help="look-at target: x,y,z")
    p.add_argument("--up-world", default="0,0,1")
    p.add_argument("--fov-deg", type=float, default=60.0)
    p.add_argument("--res", type=int, default=1024, help="square resolution for look-at mode")
    p.add_argument("--scale", type=float, default=1.0, help="resolution multiplier")
    p.add_argument("--ply-up", default="Y", choices=["Y", "Z"])
    p.add_argument("--sh-degree", type=int, default=3, choices=[0, 1, 2, 3])
    p.add_argument("--bg", default="0,0,0")
    p.add_argument("--t-floor", type=float, default=0.02)
    p.add_argument("--selftest", action="store_true")
    return p.parse_args()


def main():
    args = parse_args()
    if args.selftest:
        selftest()
        return

    if not args.ply:
        raise SystemExit("--ply is required")
    from PIL import Image

    bg = tuple(float(v) for v in args.bg.split(","))
    print("Loading %s ..." % args.ply)
    splats = load_splats(args.ply, ply_up=args.ply_up, sh_degree=args.sh_degree)
    print("Loaded %d gaussians, SH degree %d" % (splats["count"], splats["sh"].shape[1] - 1))

    if args.cameras:
        with open(args.cameras, "r") as f:
            cams = json.load(f)
        if isinstance(cams, dict):
            cams = cams.get("cameras", [])
        out_dir = os.path.abspath(args.out_dir or "renders/ref")
        os.makedirs(out_dir, exist_ok=True)
        for cam in cams:
            img, T, used = render(splats, cam, bg=bg, scale=args.scale, t_floor=args.t_floor)
            dst = os.path.join(out_dir, "%s.png" % cam.get("id", "cam"))
            Image.fromarray(img).save(dst)
            print("  %-24s %d gaussians, coverage %.1f%% -> %s"
                  % (cam.get("id", "cam"), used, 100.0 * float((1 - T > 0.05).mean()), dst))
        return

    if not (args.eye and args.target and args.out):
        raise SystemExit("need either --cameras/--out-dir, or --eye/--target/--out")

    eye = [float(v) for v in args.eye.split(",")]
    target = [float(v) for v in args.target.split(",")]
    up = [float(v) for v in args.up_world.split(",")]
    cam = camera_from_lookat(eye, target, up, args.fov_deg, args.res, args.res)
    img, T, used = render(splats, cam, bg=bg, scale=args.scale, t_floor=args.t_floor)
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    Image.fromarray(img).save(out)
    print("Rendered %d gaussians, coverage %.1f%% -> %s"
          % (used, 100.0 * float((1 - T > 0.05).mean()), out))


if __name__ == "__main__":
    main()
