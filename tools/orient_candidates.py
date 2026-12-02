"""枚举候选「上方向」，每个候选渲一张俯视图 + 正视图，供人/LLM 选择。

为什么需要这一步：实测 3DGS 的 COLMAP 世界系是任意朝向（地面法向与坐标轴差 22.9°），
且同一份点云用不同子集做平面判定会命中不同的面（地面 / 墙面）。单靠几何判据不可靠，
所以给出**可被推翻的候选 + 机检信号 + 图片证据**，由人（或看图 agent）选择。

用法:
    blender -b --python tools/orient_candidates.py -- \
        --ply data/splat.ply --out-dir work/orient --json work/orientation_candidates.json

输出:
    work/orientation_candidates.json   # id -> rotation / 来源 / 机检信号 / 图片路径
    work/orient/cand_00_top.png        # 俯视
    work/orient/cand_00_front.png      # 正视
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
from mathutils import Matrix, Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Render orientation candidates for a 3DGS ply.")
    p.add_argument("--ply", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--json", required=True)
    p.add_argument("--top-k", type=int, default=4)
    p.add_argument("--max-points", type=int, default=60000, help="每个候选参与渲染的点数")
    p.add_argument("--res", type=int, default=800)
    p.add_argument("--opacity-min", type=float, default=0.3)
    p.add_argument("--drop-large", type=float, default=0.35)
    p.add_argument("--seed", type=int, default=0)
    return p.parse_args(argv)


def build_preview(points, cols, radii, name):
    """把点云变成八面体代理对象（自发光顶点色），返回 object。"""
    n = len(points)
    dirs = np.array([
        [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
        [0.0, -1.0, 0.0], [0.0, 0.0, 1.0], [0.0, 0.0, -1.0],
    ])
    verts = (points[:, None, :] + radii[:, None, None] * dirs[None, :, :]).reshape(-1, 3)
    base = np.arange(n) * 6
    local = np.array([[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4],
                      [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]])
    tris = (base[:, None, None] + local[None, :, :]).reshape(-1, 3)

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts.tolist(), [], tris.tolist())
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)

    attr = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
    rgba = np.concatenate([np.repeat(cols, 6, axis=0),
                           np.ones((n * 6, 1), dtype=np.float32)], axis=1)
    attr.data.foreach_set("color", rgba.astype(np.float32).ravel())

    mat = bpy.data.materials.new(name + "_MAT")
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
    return obj


def render_ortho(scene, fwd, up_hint, lo, hi, out_png, res, label):
    center = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2))
    span = Vector((hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]))
    fwd = Vector(fwd).normalized()
    up_hint = Vector(up_hint).normalized()
    right = fwd.cross(up_hint)
    if right.length < 1e-6:
        up_hint = Vector((0, 1, 0)) if abs(fwd.z) > 0.9 else Vector((0, 0, 1))
        right = fwd.cross(up_hint)
    right.normalize()
    true_up = right.cross(fwd).normalized()

    cam_data = bpy.data.cameras.new("CAM_" + label)
    cam_data.type = "ORTHO"
    horizontal = "top" in label
    cam_data.ortho_scale = float(max(span.x, span.y) if horizontal else max(span.x, span.z)) * 1.05
    cam = bpy.data.objects.new("CAM_" + label, cam_data)
    dist = float(span.length) * 2.0 + 1.0
    cam.matrix_world = Matrix.Translation(center - fwd * dist) @ Matrix((
        (right.x, true_up.x, -fwd.x),
        (right.y, true_up.y, -fwd.y),
        (right.z, true_up.z, -fwd.z),
    )).to_4x4()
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

    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def main():
    args = parse_args()
    arr = ply_io.open_ply_memmap(args.ply)
    ply_io.require_3dgs(arr)

    n = len(arr)
    idx = np.arange(n)
    if n > 300000:
        rng = np.random.default_rng(args.seed)
        idx = np.sort(rng.choice(n, 300000, replace=False))

    raw = np.stack([arr["x"][idx], arr["y"][idx], arr["z"][idx]], axis=1).astype(np.float32)
    op = ply_io.sigmoid(arr["opacity"][idx])
    scales = np.stack([np.exp(arr["scale_%d" % i][idx].astype(np.float32)) for i in range(3)], axis=1)
    smax = scales.max(axis=1)
    keep = (op >= args.opacity_min) & (smax <= args.drop_large)
    if keep.sum() < 500:
        keep = np.ones(len(raw), bool)
    core = raw[keep]
    core_op = op[keep]
    core_smax = smax[keep]
    core_rgb = ply_io.sh_dc_to_rgb(np.stack([arr["f_dc_%d" % i][idx][keep] for i in range(3)], axis=1))
    core_rad = np.cbrt(np.prod(scales[keep], axis=1))
    print("core gaussians: %d / %d" % (len(core), len(raw)))

    cands = ply_io.orientation_candidates(core, seed=args.seed)
    print("candidates: %d" % len(cands))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.view_settings.view_transform = "Standard"
    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)

    rng = np.random.default_rng(args.seed)
    for cand in cands[: args.top_k]:
        R = np.asarray(cand["rotation"], np.float32)
        pts = core @ R.T
        sel = np.arange(len(pts))
        if len(sel) > args.max_points:
            sel = rng.choice(len(sel), args.max_points, replace=False)
        p = pts[sel]
        lo, hi = p.min(axis=0), p.max(axis=0)

        obj = build_preview(p, core_rgb[sel], core_rad[sel], "CAND_%02d" % cand["id"])
        top_png = os.path.join(out_dir, "cand_%02d_top.png" % cand["id"])
        front_png = os.path.join(out_dir, "cand_%02d_front.png" % cand["id"])
        render_ortho(scene, (0, 0, -1), (0, 1, 0), lo, hi, top_png, args.res, "top")
        render_ortho(scene, (0, 1, 0), (0, 0, 1), lo, hi, front_png, args.res, "front")
        bpy.data.objects.remove(obj, do_unlink=True)

        gate = ply_io.check_alignment(pts, seed=args.seed)
        cand["gate"] = gate
        cand["images"] = {"top": top_png, "front": front_png}
        cand["bbox"] = {"min": [float(v) for v in lo], "max": [float(v) for v in hi]}
        verdict = "PASS" if gate["pass"] else "fail: " + "; ".join(gate["reasons"])
        print("  cand %02d  source=%-5s support=%.3f  horiz=%d vert=%d above=%s  -> %s"
              % (cand["id"], cand["source"], cand["support"],
                 gate["horizontal_planes"], gate["vertical_planes"],
                 "n/a" if gate["mass_above_floor"] is None else "%.0f%%" % (100 * gate["mass_above_floor"]),
                 verdict))

    payload = {"ply": os.path.abspath(args.ply), "candidates": cands[: args.top_k],
               "note": "选一个 id 后用 tools/set_up.py --pick <id> 写入 calibration"}
    jp = os.path.abspath(args.json)
    os.makedirs(os.path.dirname(jp), exist_ok=True)
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print("Candidates -> %s" % jp)


if __name__ == "__main__":
    main()
