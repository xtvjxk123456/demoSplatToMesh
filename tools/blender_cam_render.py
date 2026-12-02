"""交叉验证：在 Blender 里用与 splat_render_gpu 完全相同的相机参数渲预览。

用途：确认两套渲染器（gsplat CUDA / Blender 八面体代理）对同一组
(eye, target, fov, 分辨率) 理解一致。若不一致，edge_compare 的前提就不成立。

    blender -b <preview.blend> --python tools/blender_cam_render.py -- \
        --eye 0,-2.6,1.6 --target 0.4,1.6,1.2 --fov-deg 65 --res 900 --out x.png
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--eye", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--up", default="0,0,1")
    p.add_argument("--fov-deg", type=float, required=True)
    p.add_argument("--res", type=int, default=900)
    p.add_argument("--out", required=True)
    p.add_argument("--samples", type=int, default=32)
    return p.parse_args(argv)


def main():
    a = parse()
    eye = Vector([float(v) for v in a.eye.split(",")])
    target = Vector([float(v) for v in a.target.split(",")])
    up = Vector([float(v) for v in a.up.split(",")])

    fwd = (target - eye).normalized()
    right = fwd.cross(up).normalized()
    true_up = right.cross(fwd).normalized()
    # Blender 相机：+X 右, +Y 上, -Z 前
    R = Matrix((
        (right.x, true_up.x, -fwd.x),
        (right.y, true_up.y, -fwd.y),
        (right.z, true_up.z, -fwd.z),
    ))
    cam_data = bpy.data.cameras.new("MATCH_CAM")
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = 36.0
    cam_data.lens = a.fov_deg and (36.0 * a.res / (2.0 * a.res * math.tan(math.radians(a.fov_deg) / 2.0)))
    cam = bpy.data.objects.new("MATCH_CAM", cam_data)
    cam.matrix_world = Matrix.Translation(eye) @ R.to_4x4()
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam

    scene = bpy.context.scene
    scene.render.resolution_x = a.res
    scene.render.resolution_y = a.res
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    if scene.render.engine == "CYCLES":
        scene.cycles.samples = a.samples

    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("BLENDER_CAM_RENDER ->", out, "engine:", scene.render.engine)


if __name__ == "__main__":
    main()
