"""3DGS .ply -> 抽稀点云预览（Blender 无原生高斯导入时的降级方案）。

定位：**粗对齐**层。用于判断位置 / 尺度 / 朝向，不用于精度比对。
高保真参考图请用 tools/splat_render_gpu.py（gsplat CUDA）。

用法:
    blender -b --python tools/splat_preview.py -- --ply data/splat.ply --out work/preview.blend
    blender -b --python tools/splat_preview.py -- --ply data/splat.ply --out work/preview.blend \
        --up auto --ortho-views renders/survey/ --top-view renders/survey/top.png

实现: memmap 读 3DGS ply -> SH DC 转 RGB -> opacity sigmoid 过滤 -> exp(scale) 定半径
     -> 随机抽稀 -> 每个高斯生成一个八面体（6 顶点 8 面）-> 顶点色 + 自发光材质。

约束（见 AGENTS.md）:
  - 上轴未知时不得默认蒙一个：--up auto 置信度不足会直接失败，要求显式指定。
  - 巨型高斯是「整图糊成雾」的主因，--drop-large 默认开启（0 关闭）。
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
import ply_io


def octahedra(points, radii):
    """每个点展开成一个八面体（6 顶点 / 8 面）。"""
    n = len(points)
    r = radii[:, None]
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
    p.add_argument("--ply", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--max-points", type=int, default=100000)
    p.add_argument("--up", default="auto", choices=["Y", "Z", "auto", "plane"],
                   help="Y/Z 轴对齐；plane 用主导平面法向做任意旋转；auto=plane 但支持不足则失败")
    p.add_argument("--up-vector", default=None, help="显式上方向 x,y,z（优先级最高）")
    p.add_argument("--opacity-min", type=float, default=0.05)
    p.add_argument("--drop-large", type=float, default=0.30,
                   help="剔除 3D 最大尺度超过该值（米）的巨型高斯；0 = 不剔除")
    p.add_argument("--radius-mode", default="geomean", choices=["geomean", "max"],
                   help="球半径取法：geomean 更接近椭球体积等效，max 会偏大")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--top-view", default=None)
    p.add_argument("--ortho-views", default=None, help="输出前/侧/顶三张正交图，用于人工确认上轴")
    p.add_argument("--view-res", type=int, default=900)
    p.add_argument("--report", default=None, help="把轴向分析与统计写成 json")
    return p.parse_args(argv)


def resolve_up(args, points_raw):
    """决定上轴/上方向。返回 (R, label, info)，R 把原始点云旋到 Z-up。

    - `--up Y|Z`：轴对齐约定（兼容上游 scene_config）
    - `--up plane`：用 RANSAC 主导平面法向做任意旋转（推荐，实测真实 ply 多为斜的）
    - `--up auto`：同 plane，但平面支持度不足时拒绝判定
    - `--up-vector x,y,z`：显式给上方向
    """
    if args.up_vector:
        v = [float(t) for t in args.up_vector.split(",")]
        return ply_io.rotation_from_up_vector(v), "vector(%s)" % args.up_vector, None

    info = ply_io.analyze_up_axis(points_raw)

    def describe():
        n = info["normal"] or (0, 0, 0)
        return ("plane inliers=%.1f%%, normal=(%.3f, %.3f, %.3f), angle-to-axis=%s, confidence=%.2f"
                % (100 * info["inlier_frac"], n[0], n[1], n[2],
                   info["angle_to_axes"], info["confidence"]))

    if args.up in ("Y", "Z"):
        print("up axis = %s (axis-aligned, explicit)" % args.up)
        return ply_io.up_matrix(args.up), args.up, info

    if args.up == "plane" or (args.up == "auto" and info["inlier_frac"] >= 0.15):
        print("up direction from dominant plane: %s" % describe())
        R = ply_io.rotation_from_up_vector(info["normal"])
        return R, "plane(%.3f,%.3f,%.3f)" % tuple(info["normal"]), info

    raise SystemExit(
        "Up direction is ambiguous.\n%s\n"
        "Pass --up Y | --up Z | --up plane | --up-vector x,y,z explicitly, "
        "and confirm with --ortho-views." % describe())


def main():
    args = parse_args()
    arr = ply_io.open_ply_memmap(args.ply)
    ply_io.require_3dgs(arr)

    names = arr.dtype.names or ()
    raw = np.stack([arr["x"], arr["y"], arr["z"]], axis=1).astype(np.float32)
    R, up_label, up_info = resolve_up(args, raw)
    points = raw @ R.T.astype(np.float32)

    if all(k in names for k in ("f_dc_0", "f_dc_1", "f_dc_2")):
        rgb = ply_io.sh_dc_to_rgb(np.stack([arr["f_dc_%d" % i] for i in range(3)], axis=1))
    else:
        print("WARN: no f_dc_1/f_dc_2, using grayscale from f_dc_0")
        rgb = np.repeat(ply_io.sh_dc_to_rgb(arr["f_dc_0"])[:, None], 3, axis=1)

    alpha = ply_io.sigmoid(arr["opacity"]) if "opacity" in names else np.ones(len(arr), np.float32)

    scales = np.stack([np.exp(arr["scale_%d" % i].astype(np.float32)) for i in range(3)], axis=1)
    if args.radius_mode == "geomean":
        radius = np.cbrt(np.prod(scales, axis=1))
    else:
        radius = np.max(scales, axis=1)

    keep = alpha >= args.opacity_min
    if args.drop_large > 0:
        large = np.max(scales, axis=1) > args.drop_large
        print("Drop %d gaussians with max scale > %.2fm" % (int(large.sum()), args.drop_large))
        keep &= ~large

    idx = np.flatnonzero(keep)
    print("Points: %d total, %d after filters (opacity>=%.2f, drop_large=%.2f)"
          % (len(arr), len(idx), args.opacity_min, args.drop_large))
    if len(idx) == 0:
        raise SystemExit("All gaussians filtered out; loosen --opacity-min / --drop-large")

    if len(idx) > args.max_points:
        rng = np.random.default_rng(args.seed)
        idx = rng.choice(idx, args.max_points, replace=False)
    print("Using %d points (cap %d)" % (len(idx), args.max_points))

    pts = points[idx]
    cols = rgb[idx] * alpha[idx][:, None]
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

    color_attr = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
    rgba = np.concatenate([np.repeat(cols, 6, axis=0),
                           np.ones((len(idx) * 6, 1), dtype=np.float32)], axis=1)
    color_attr.data.foreach_set("color", rgba.astype(np.float32).ravel())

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

    lo, hi = verts.min(axis=0), verts.max(axis=0)
    if args.report:
        rep = {
            "ply": os.path.abspath(args.ply),
            "up_label": up_label,
            "up_rotation": [[float(v) for v in row] for row in R],
            "up_axis_analysis": up_info,
            "bbox_min": [float(v) for v in lo],
            "bbox_max": [float(v) for v in hi],
            "extent": [float(v) for v in (hi - lo)],
            "points_total": int(len(arr)),
            "points_used": int(len(idx)),
            "radius_p50": float(np.percentile(rad, 50)),
            "radius_p99": float(np.percentile(rad, 99)),
        }
        rp = os.path.abspath(args.report)
        os.makedirs(os.path.dirname(rp), exist_ok=True)
        with open(rp, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print("Report ->", rp)

    if args.ortho_views:
        render_ortho(scene, lo, hi, args.ortho_views, args.view_res)
    if args.top_view:
        render_view(scene, "TOP", (float((lo[0] + hi[0]) / 2), float((lo[1] + hi[1]) / 2), float(hi[2] + 1.0)),
                    (0.0, 0.0, 0.0), lo, hi, args.top_view, args.view_res)


# ---------------------------------------------------------------- 正交视图

VIEWS = [
    ("FRONT", (0.5, -1.5, 0.5), (math.radians(90), 0.0, 0.0)),
    ("SIDE", (1.5, 0.5, 0.5), (math.radians(90), 0.0, math.radians(90))),
    ("TOP", (0.5, 0.5, 1.5), (0.0, 0.0, 0.0)),
]


def setup_engine(scene):
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    if scene.render.engine == "CYCLES":
        scene.cycles.samples = 8


def render_view(scene, name, cam_pos, cam_rot, lo, hi, out_png, res):
    span = np.maximum(hi - lo, 1e-6)
    center = (lo + hi) / 2.0
    cam_data = bpy.data.cameras.new("CAM_" + name)
    cam_data.type = "ORTHO"
    # 正交视图按当前朝向选择横竖跨度
    if name == "TOP":
        cam_data.ortho_scale = float(max(span[0], span[1]) * 1.05)
    elif name == "FRONT":
        cam_data.ortho_scale = float(max(span[0], span[2]) * 1.05)
    else:
        cam_data.ortho_scale = float(max(span[1], span[2]) * 1.05)
    cam = bpy.data.objects.new("CAM_" + name, cam_data)
    cam.location = (float(center[0]), float(center[1]), float(center[2])) if False else cam_pos
    cam.rotation_euler = cam_rot
    # 沿朝向把相机推到场景外
    dist = float(np.linalg.norm(span)) * 2.0
    forward = {
        "TOP": (0.0, 0.0, 1.0), "FRONT": (0.0, -1.0, 0.0), "SIDE": (1.0, 0.0, 0.0),
    }[name]
    cam.location = (float(center[0] + forward[0] * dist),
                    float(center[1] + forward[1] * dist),
                    float(center[2] + forward[2] * dist))
    scene.collection.objects.link(cam)
    scene.camera = cam
    setup_engine(scene)
    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    out = os.path.abspath(out_png)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("Rendered %s -> %s" % (name, out))
    bpy.data.objects.remove(cam, do_unlink=True)


def render_ortho(scene, lo, hi, out_dir, res):
    d = os.path.abspath(out_dir)
    os.makedirs(d, exist_ok=True)
    for name, _pos, rot in VIEWS:
        render_view(scene, name, (0, 0, 0), rot, lo, hi, os.path.join(d, "ortho_%s.png" % name.lower()), res)


if __name__ == "__main__":
    main()
