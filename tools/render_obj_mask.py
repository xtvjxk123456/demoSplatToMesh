r"""在 Blender 里给一组物体渲「可见剪影」（structure_check 用）。

为什么要它：现在的 part 级指标只比「模型边是否靠近某条参考边」，缺内容不扣分
（详见 docs/TASKS.md §K）。要做双向检查，必须先知道**这些物体在画面里占哪些像素**，
才能把参考图的边分成「该由它们解释的」和「不该由它们解释的」。

关键：渲的是**可见**部分——目标物体白色、其余物体黑色（照样遮挡），背景黑。
用「只渲目标」会把手挡在后面的部分也算进去，于是别的物体的参考边也被算到它头上
（实测 West_Wardrobe 在 ref_north_stairs 把书架的边吃进了剪影）。

用法：
    blender -b scene.blend --python tools/render_obj_mask.py -- \
        --cameras scenes/playroom/work/poses.json \
        --objects "South_Door" --tag South_Door \
        --out-dir %TEMP%\opencode\masks

输出：<out-dir>/<pose>__<tag>.png（白=该组可见像素，黑=其它）。`前缀*` 表示前缀匹配。
"""
import argparse
import json
import os
import sys

import bpy
from mathutils import Matrix

SENSOR_WIDTH = 36.0


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--cameras", required=True)
    p.add_argument("--objects", required=True)
    p.add_argument("--tag", default=None, help="输出文件名标签；默认取第一个物体名")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--only-poses", default=None, help="逗号列表：只渲这些机位")
    return p.parse_args(argv)


def setup_workbench(scene):
    """Workbench 平光 + 物体色 + 纯黑背景：最快也最稳的可见剪影做法。"""
    for eng in ("BLENDER_WORKBENCH", "BLENDER_WORKBENCH_NEXT"):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    else:
        raise SystemExit("no workbench engine available")
    sh = scene.display.shading
    sh.light = "FLAT"
    sh.color_type = "OBJECT"
    sh.show_shadows = False
    sh.show_cavity = False
    sh.show_specular_highlight = False
    sh.background_type = "VIEWPORT"
    sh.background_color = (0.0, 0.0, 0.0)
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "BW"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"


def make_camera(spec, name):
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
    return cam


def expand(names, all_names):
    out = []
    for n in names:
        n = n.strip()
        if not n:
            continue
        if n.endswith("*"):
            hit = [x for x in all_names if x.startswith(n[:-1])]
            if not hit:
                raise SystemExit("object prefix %r matched nothing" % n)
            out.extend(sorted(hit))
        else:
            if n not in all_names:
                raise SystemExit("object %r not in scene" % n)
            out.append(n)
    return sorted(set(out))


def main():
    a = parse()
    scene = bpy.context.scene
    setup_workbench(scene)

    with open(a.cameras, "r", encoding="utf-8") as f:
        doc = json.load(f)
    cams = doc.get("cameras", []) if isinstance(doc, dict) else doc
    only = set(x.strip() for x in a.only_poses.split(",")) if a.only_poses else None

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    targets = expand(a.objects.split(","), [o.name for o in meshes])
    tag = a.tag or targets[0].replace("*", "star")
    # FONT 等非网格物体也参与遮挡，必须用黑色，避免混入目标掩膜。
    for obj in scene.objects:
        obj.color = (1.0, 1.0, 1.0, 1.0) if obj.name in targets else (0.0, 0.0, 0.0, 1.0)
    for obj in meshes:
        obj.hide_render = False
    os.makedirs(a.out_dir, exist_ok=True)

    for spec in cams:
        cid = spec.get("id", "cam")
        if only and cid not in only:
            continue
        cam = make_camera(spec, "MASK_" + cid)
        scene.render.resolution_x = int(spec.get("width", 900))
        scene.render.resolution_y = int(spec.get("height", 900))
        scene.render.resolution_percentage = 100
        scene.camera = cam
        out = os.path.join(a.out_dir, "%s__%s.png" % (cid, tag))
        scene.render.filepath = os.path.abspath(out)
        bpy.ops.render.render(write_still=True)
        print("MASK ->", out)


if __name__ == "__main__":
    main()
