"""3DGS .ply -> 抽稀点云预览（Blender 5.x 无原生高斯导入时的降级方案）。

用法:
    blender -b --python tools/splat_preview.py -- --ply data/splat.ply --out work/splat_preview.blend
    blender -b --python tools/splat_preview.py -- --ply data/splat.ply --out work/splat_preview.blend \
        --top-view renders/survey/splat_top.png

用途: 在 Blender 内做「位置 / 尺度 / 朝向」的粗对照。不做精度比对。

实现: memmap 读 3DGS ply -> SH DC 转 RGB -> opacity sigmoid 过滤 -> exp(scale) 定半径
     -> 随机抽稀 -> 每个高斯生成一个八面体（6 顶点 8 面）-> 顶点色 + 自发光材质。

局限: 忽略旋转（用 max(scale) 当球半径），所以是「团块预览」而非椭球；
      不重建球谐高阶项，颜色只取 DC 分量。
"""
import argparse
import os
import sys

import bpy
import numpy as np

SH_C0 = 0.28209479177387814  # Y_0^0


def open_ply_memmap(ply_path):
    """把二进制小端 PLY 的 vertex 表映射为只读 NumPy 数组，不整体读入内存。"""
    type_map = {
        "float": "<f4", "float32": "<f4",
        "double": "<f8", "float64": "<f8",
        "uchar": "u1", "uint8": "u1",
        "int": "<i4", "int32": "<i4",
    }
    props = []
    n_verts = 0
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
                if typ not in type_map:
                    raise ValueError("Unsupported property type %r (property %r)" % (typ, name))
                props.append((name, type_map[typ]))
            elif s == "end_header":
                offset = f.tell()
                break
    return np.memmap(ply_path, dtype=np.dtype(props), mode="r", offset=offset, shape=(n_verts,))


def to_zup(x, y, z, ply_up="Y"):
    """原始顶点坐标 -> Z-up 米制（Y-up 时用右手系保持的 (x, -z, y)）。"""
    if ply_up.upper() == "Y":
        return x, -z, y
    return x, y, z


def sigmoid(v):
    return 1.0 / (1.0 + np.exp(-v))


def octahedra(points, radii):
    """把每个点展开成一个八面体（6 顶点 / 8 面），返回 (verts, tris)。"""
    n = len(points)
    r = radii[:, None]
    # 6 个方向轴
    dirs = np.array([
        [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0], [0.0, -1.0, 0.0],
        [0.0, 0.0, 1.0], [0.0, 0.0, -1.0],
    ])
    verts = (points[:, None, :] + r[:, :, None] * dirs[None, :, :]).reshape(-1, 3)

    base = np.arange(n) * 6
    local = np.array([
        [0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4],
        [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5],
    ])
    tris = (base[:, None, None] + local[None, :, :]).reshape(-1, 3)
    return verts, tris


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Build a decimated 3DGS point-cloud preview inside Blender.")
    p.add_argument("--ply", required=True, help="Path to the 3DGS .ply")
    p.add_argument("--out", required=True, help="Output .blend path")
    p.add_argument("--max-points", type=int, default=100000, help="Random subsample cap")
    p.add_argument("--up", default="Y", choices=["Y", "Z"], help="Up axis of the ply")
    p.add_argument("--opacity-min", type=float, default=0.05, help="Drop gaussians below this opacity")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--top-view", default=None, help="Optional: render an orthographic top view PNG here")
    p.add_argument("--top-res", type=int, default=1080)
    return p.parse_args(argv)


def main():
    args = parse_args()
    arr = open_ply_memmap(args.ply)
    names = arr.dtype.names or ()

    required = ("x", "y", "z", "f_dc_0", "scale_0")
    missing = [k for k in required if k not in names]
    if missing:
        raise ValueError("Not a 3DGS ply, missing properties: %s" % ", ".join(missing))

    x, y, z = to_zup(arr["x"], arr["y"], arr["z"], args.up)
    points = np.stack([x, y, z], axis=1).astype(np.float32)

    # 颜色: SH DC -> RGB
    if all(k in names for k in ("f_dc_0", "f_dc_1", "f_dc_2")):
        rgb = np.stack([arr["f_dc_0"], arr["f_dc_1"], arr["f_dc_2"]], axis=1).astype(np.float32)
    else:
        print("WARN: no f_dc_1/f_dc_2, using grayscale from f_dc_0")
        rgb = np.repeat(arr["f_dc_0"].astype(np.float32)[:, None], 3, axis=1)
    rgb = np.clip(SH_C0 * rgb + 0.5, 0.0, 1.0)

    # 不透明度
    if "opacity" in names:
        alpha = sigmoid(arr["opacity"].astype(np.float32))
    else:
        alpha = np.ones(len(arr), dtype=np.float32)

    # 半径: 取三个轴里最大的
    scales = []
    for k in ("scale_0", "scale_1", "scale_2"):
        if k in names:
            scales.append(np.exp(arr[k].astype(np.float32)))
    radius = np.max(np.stack(scales, axis=1), axis=1) if scales else np.full(len(arr), 0.01, np.float32)

    keep = alpha >= args.opacity_min
    idx = np.flatnonzero(keep)
    print("Points: %d total, %d after opacity filter (>= %.2f)" % (len(arr), len(idx), args.opacity_min))

    if len(idx) > args.max_points:
        rng = np.random.default_rng(args.seed)
        idx = rng.choice(idx, args.max_points, replace=False)
    print("Using %d points (cap %d)" % (len(idx), args.max_points))

    pts = points[idx]
    cols = rgb[idx] * alpha[idx][:, None]   # 用 alpha 压暗，近似半透明观感
    rad = radius[idx]
    print("Radius percentiles (m): p50=%.4f p90=%.4f p99=%.4f max=%.4f"
          % tuple(np.percentile(rad, [50, 90, 99, 100])))

    verts, tris = octahedra(pts, rad)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    mesh = bpy.data.meshes.new("SPLAT_PREVIEW")
    mesh.from_pydata(verts.tolist(), [], tris.tolist())
    mesh.update()

    obj = bpy.data.objects.new("SPLAT_PREVIEW", mesh)
    bpy.context.scene.collection.objects.link(obj)

    # 顶点色（每个八面体的 6 个顶点同色；FLOAT_COLOR 需要 RGBA）
    color_attr = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
    rgba = np.concatenate([np.repeat(cols, 6, axis=0),
                           np.ones((len(idx) * 6, 1), dtype=np.float32)], axis=1)
    color_attr.data.foreach_set("color", rgba.astype(np.float32).ravel())

    # 自发光材质：不受灯光影响，便于做轮廓/位置对照
    mat = bpy.data.materials.new("SPLAT_PREVIEW_EMIT")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Col"
    emit.inputs["Strength"].default_value = 1.0
    nt.links.new(vcol.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    mesh.materials.append(mat)

    scene = bpy.context.scene
    scene.view_settings.view_transform = "Standard"

    out_blend = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    print("Saved %s (%d verts / %d tris)" % (out_blend, len(mesh.vertices), len(mesh.polygons)))

    if args.top_view:
        render_top_view(scene, verts, args)


def render_top_view(scene, verts, args):
    """俯视正交渲染：测绘阶段看分区与脚印用。"""
    lo = verts.min(axis=0)
    hi = verts.max(axis=0)
    center = (lo + hi) / 2.0
    extent = float(max(hi[0] - lo[0], hi[1] - lo[1]))

    cam_data = bpy.data.cameras.new("TOP_CAM")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = extent * 1.05
    cam = bpy.data.objects.new("TOP_CAM", cam_data)
    cam.location = (float(center[0]), float(center[1]), float(hi[2] + 1.0))
    cam.rotation_euler = (0.0, 0.0, 0.0)
    scene.collection.objects.link(cam)
    scene.camera = cam

    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    if scene.render.engine == "CYCLES":
        scene.cycles.samples = 8

    scene.render.resolution_x = args.top_res
    scene.render.resolution_y = args.top_res
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    out_png = os.path.abspath(args.top_view)
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print("Rendered top view -> %s" % out_png)


if __name__ == "__main__":
    main()
