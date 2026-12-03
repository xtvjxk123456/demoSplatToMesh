"""交叉验证 / 单区评审渲染：在 Blender 里用与 splat_render_gpu 相同的相机参数出图。

用途：
  1. 双渲染器一致性验证（同一 eye/target/fov 下和 gsplat 代理图比对）；
  2. P2-E 单区闭环：把 poses.json 里冻结的机位在模型上重渲，交 edge_compare。

背景与光照：参考图（splat）是黑底 + 已烘焙光照。这里用「相机射线看到纯黑、
其余方向吃灰环境光」的世界，加一盏太阳做明暗，保证边缘可见且背景与参考一致。

    # 单机位
    blender -b work/preview.blend --python tools/blender_cam_render.py -- \
        --eye 0,-2.6,1.6 --target 0.4,1.6,1.2 --fov-deg 65 --res 900 --out x.png

    # 批量（poses.json 的相机直接喂进来）
    blender -b work/preview_shell.blend --python tools/blender_cam_render.py -- \
        --cameras work/poses.json --out-dir renders/parts/shell
"""
import argparse
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "template")
if TEMPLATE_DIR not in sys.path:
    sys.path.insert(0, TEMPLATE_DIR)

SENSOR_WIDTH = 36.0


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--eye")
    p.add_argument("--target")
    p.add_argument("--up", default="0,0,1")
    p.add_argument("--fov-deg", type=float, default=None)
    p.add_argument("--res", type=int, default=900)
    p.add_argument("--out")
    p.add_argument("--cameras", default=None, help="相机清单 json（含 c2w / fx / fy / cx / cy）")
    p.add_argument("--out-dir", default=None)
    p.add_argument("--samples", type=int, default=32)
    p.add_argument("--no-light", action="store_true", help="不自动加环境光与太阳")
    p.add_argument("--engine", default="auto", choices=["auto", "eevee", "cycles"])
    p.add_argument("--fill-energy", type=float, default=40.0, help="室内顶灯面光功率(W)")
    p.add_argument("--exposure", type=float, default=-1.5,
                   help="曝光档。默认 -1.5：太阳2.2+顶灯40W 在 Standard 视图下会把白墙推到 255，"
                        "实测模型平均亮度 235 而参考图 143，约差 1.5 档")
    a = p.parse_args(argv)
    if not a.cameras and not (a.eye and a.target and a.fov_deg and a.out):
        raise SystemExit("need --cameras/--out-dir, or --eye/--target/--fov-deg/--out")
    return a


def world_light(scene):
    """相机射线 -> 纯黑（与参考图背景一致）；其余方向 -> 灰环境光。"""
    world = bpy.data.worlds.new("MATCH_WORLD")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    amb = nt.nodes.new("ShaderNodeBackground")
    amb.inputs[0].default_value = (0.80, 0.78, 0.74, 1.0)
    amb.inputs[1].default_value = 1.1
    cam = nt.nodes.new("ShaderNodeBackground")
    cam.inputs[0].default_value = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(amb.outputs["Background"], mix.inputs[1])
    nt.links.new(cam.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    if not any(o.type == "LIGHT" for o in scene.objects):
        sd = bpy.data.lights.new("MATCH_SUN", type="SUN")
        sd.energy = 2.2
        sd.angle = math.radians(20.0)
        sun = bpy.data.objects.new("MATCH_SUN", sd)
        sun.rotation_euler = (math.radians(52.0), 0.0, math.radians(38.0))
        scene.collection.objects.link(sun)


def add_fill_light(scene, room=None, energy=40.0):
    """室内顶灯面光。

    封闭房间（本例的 shell 是六面盒子）在 Cycles 下世界光进不来，只有楼梯口漏一点，
    渲出来几乎是黑的。补一盏贴天花的面光把室内照亮，让墙角/地脚有真实 GI 过渡。
    """
    x0, x1, y0, y1, z0, z1 = room or (-2.16, 1.76, -1.70, 1.72, 0.0, 2.714)
    sd = bpy.data.lights.new("MATCH_FILL", type="AREA")
    sd.shape = "RECTANGLE"
    sd.size = (x1 - x0) * 0.75
    sd.size_y = (y1 - y0) * 0.75
    sd.energy = float(energy)
    sd.color = (1.0, 0.96, 0.90)
    fill = bpy.data.objects.new("MATCH_FILL", sd)
    fill.location = ((x0 + x1) / 2.0, (y0 + y1) / 2.0, z1 - 0.10)
    # 面光沿自身 -Z 发光，默认朝下即可
    scene.collection.objects.link(fill)
    return fill


def setup_render(scene, res, samples, engine="auto", exposure=0.0):
    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = float(exposure)

    if engine == "cycles":
        # GI 会在墙角/地脚产生自然明暗，边缘对比才够；EEVEE 平光下一个空房间几乎没有边
        scene.render.engine = "CYCLES"
        try:
            import scene_helpers
            scene_helpers.configure_cycles(scene, {"render": {"samples_preview": samples}}, samples)
        except Exception as e:
            print("WARN: configure_cycles failed (%s), fallback CPU" % e)
            scene.cycles.samples = samples
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.cycles.use_denoising = True
        return

    if engine == "eevee":
        for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                scene.render.engine = eng
                return
            except TypeError:
                continue
        engine = "auto"

    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    if scene.render.engine == "CYCLES":
        scene.cycles.samples = samples


def cam_from_lookat(eye, target, up, fov_deg, res):
    fwd = (target - eye).normalized()
    right = fwd.cross(up).normalized()
    true_up = right.cross(fwd).normalized()
    R = Matrix(((right.x, true_up.x, -fwd.x),
                (right.y, true_up.y, -fwd.y),
                (right.z, true_up.z, -fwd.z)))
    c2w = Matrix.Translation(eye) @ R.to_4x4()
    fx = 0.5 * res / math.tan(math.radians(fov_deg) / 2.0)
    return {"c2w": [list(r) for r in c2w], "fx": fx, "fy": fx,
            "cx": res / 2.0, "cy": res / 2.0, "width": res, "height": res}


def cam_from_intrinsics(spec, name):
    w = int(spec.get("width", 900))
    h = int(spec.get("height", w))
    cd = bpy.data.cameras.new(name)
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = SENSOR_WIDTH
    cd.lens = SENSOR_WIDTH * float(spec["fx"]) / w
    cd.shift_x = (float(spec.get("cx", w / 2.0)) - w / 2.0) / w
    cd.shift_y = -(float(spec.get("cy", h / 2.0)) - h / 2.0) / h
    cam = bpy.data.objects.new(name, cd)
    cam.matrix_world = Matrix(spec["c2w"])
    bpy.context.scene.collection.objects.link(cam)
    return cam, w, h


def render_to(scene, cam, out_path):
    scene.camera = cam
    out = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("BLENDER_CAM_RENDER ->", out, "engine:", scene.render.engine)


def main():
    a = parse()
    scene = bpy.context.scene
    if not a.no_light:
        world_light(scene)
        add_fill_light(scene, energy=a.fill_energy)
    setup_render(scene, a.res, a.samples, a.engine, a.exposure)

    if a.cameras:
        with open(a.cameras, "r", encoding="utf-8") as f:
            doc = json.load(f)
        cams = doc.get("cameras", []) if isinstance(doc, dict) else doc
        out_dir = os.path.abspath(a.out_dir or "renders/parts")
        for spec in cams:
            cid = spec.get("id", "cam")
            cam, w, h = cam_from_intrinsics(spec, cid)
            scene.render.resolution_x = w
            scene.render.resolution_y = h
            render_to(scene, cam, os.path.join(out_dir, "%s.png" % cid))
        return

    eye = Vector([float(v) for v in a.eye.split(",")])
    target = Vector([float(v) for v in a.target.split(",")])
    up = Vector([float(v) for v in a.up.split(",")])
    spec = cam_from_lookat(eye, target, up, a.fov_deg, a.res)
    cam, w, h = cam_from_intrinsics(spec, "MATCH_CAM")
    render_to(scene, cam, a.out)


if __name__ == "__main__":
    main()
