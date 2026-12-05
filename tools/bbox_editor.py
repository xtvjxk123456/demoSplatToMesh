"""生成一个 Blender 对位文件：每个物体一个可编辑线框 bbox，每个机位一个带参考图背景的相机。

用法：
    blender -b --python tools/bbox_editor.py -- --scene scenes/playroom \
        --out scenes/playroom/work/blockout_edit.blend

打开后：
1. 小键盘 0 进相机视图；背景就是该机位渲的 splat 参考图。
2. Outliner 选相机（CAM_*），Ctrl+小键盘 0 切换场景相机。
3. 选 BO_<object_id>，G 移动 / S 缩放 / Tab 进编辑模式拖顶点。
4. 调完 Ctrl+S 保存；再跑 tools/bbox_export.py 把数值写回。

注意：线框 bbox 挂在 SCENE_ROOT 下，和 parts/ 的装配方式一致。
"""
import argparse
import json
import math
import os
import sys
import tempfile

import bpy
from mathutils import Matrix


COLORS = {
    "high": (0.30, 0.95, 0.55, 1.0),
    "medium": (1.00, 0.80, 0.25, 1.0),
    "low": (1.00, 0.35, 0.30, 1.0),
    "unknown": (0.70, 0.70, 0.70, 1.0),
}

MEASURE_IMAGES = {
    "meas_hall_side": ("hall_probe", "meas_hall_side.png"),
    "meas_wardrobe_front": ("wardrobe_views", "meas_wardrobe_front.png"),
    "meas_wardrobe_side": ("wardrobe_views", "meas_wardrobe_side.png"),
    "meas_stroller_front": ("stroller_views", "meas_stroller_front.png"),
    "meas_stroller_side": ("stroller_views", "meas_stroller_side.png"),
    "meas_floor_wide": ("meas_ref", "meas_floor_wide.png"),
    "meas_mats": ("meas_ref", "meas_mats.png"),
}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--scene", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--pose", default="ref_overview_se")
    return p.parse_args(argv)


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def add_box(name, center, size, mat, collection, root):
    verts = [(-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
             (-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5)]
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
             (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.scale = size
    obj.data.materials.append(mat)
    obj.display_type = "WIRE"
    obj.show_in_front = True
    collection.objects.link(obj)
    obj.parent = root
    return obj


def make_camera(cid, cam, collection, ref_path):
    c2w = cam["c2w"]
    data = bpy.data.cameras.new("CAMDATA_" + cid)
    data.sensor_fit = "HORIZONTAL"
    data.sensor_width = 36.0
    data.lens = float(cam["fx"]) / float(cam["width"]) * data.sensor_width
    data.clip_start = 0.01
    data.clip_end = 100.0
    obj = bpy.data.objects.new("CAM_" + cid, data)
    obj.matrix_world = Matrix(c2w)
    collection.objects.link(obj)
    if ref_path and os.path.exists(ref_path):
        data.show_background_images = True
        bg = data.background_images.new()
        bg.image = bpy.data.images.load(ref_path, check_existing=True)
        bg.display_depth = "BACK"
        bg.alpha = 0.65
        bg.frame_method = "FIT"
    else:
        print("WARN 背景图不存在：", ref_path)
    return obj


def main():
    a = parse_args()
    scene_dir = os.path.abspath(a.scene)
    cfg = read_json(os.path.join(scene_dir, "scene_config.json"))
    inv = read_json(os.path.join(scene_dir, "work", "inventory.json"))
    poses = read_json(os.path.join(scene_dir, "work", "poses.json"))
    try:
        poses_measure = read_json(os.path.join(scene_dir, "work", "poses_measure.json"))
    except Exception:
        poses_measure = {"cameras": []}

    yaw = float(cfg.get("coordinate_system", {}).get("room_yaw_deg", 0.0))
    ref_dir = os.path.join(scene_dir, "renders", "ref")
    tmp = os.path.join(tempfile.gettempdir(), "opencode")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    col = bpy.data.collections.new("BLOCKOUT")
    scene.collection.children.link(col)
    cam_col = bpy.data.collections.new("CAMERAS")
    scene.collection.children.link(cam_col)

    root = bpy.data.objects.new("SCENE_ROOT", None)
    root.rotation_euler[2] = math.radians(yaw)
    scene.collection.objects.link(root)

    mats = {}
    for k, rgba in COLORS.items():
        mat = bpy.data.materials.new("BO_" + k)
        mat.use_nodes = True
        mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = rgba
        mats[k] = mat

    count = 0
    for o in inv.get("objects", []):
        b = o.get("bbox_m")
        if not b or len(b) != 6:
            continue
        x0, x1 = sorted((float(b[0]), float(b[3])))
        y0, y1 = sorted((float(b[1]), float(b[4])))
        z0, z1 = sorted((float(b[2]), float(b[5])))
        center = [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2]
        size = [max(x1 - x0, 0.01), max(y1 - y0, 0.01), max(z1 - z0, 0.01)]
        conf = o.get("confidence") if o.get("confidence") in mats else "unknown"
        obj = add_box("BO_" + o["id"].replace(".", "_"), center, size, mats[conf], col, root)
        obj["object_id"] = o["id"]
        obj["zone"] = o.get("zone") or ""
        obj["confidence"] = o.get("confidence") or ""
        count += 1

    cams = {}
    for cam in poses.get("cameras", []):
        cid = cam["id"]
        cams[cid] = make_camera(cid, cam, cam_col,
                                os.path.join(ref_dir, cid + ".png"))
    for cam in poses_measure.get("cameras", []):
        cid = cam["id"]
        sub, name = MEASURE_IMAGES.get(cid, ("", ""))
        ref_path = os.path.join(tmp, sub, name) if sub else None
        cams[cid] = make_camera(cid, cam, cam_col, ref_path)

    if a.pose in cams:
        scene.camera = cams[a.pose]
    elif cams:
        scene.camera = next(iter(cams.values()))

    scene.render.resolution_x = 900
    scene.render.resolution_y = 900
    scene.render.resolution_percentage = 100

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    print("EDITOR   -> %s  (%d boxes, %d cameras, active=%s)" % (
        a.out, count, len(cams), scene.camera.name if scene.camera else "-"))


if __name__ == "__main__":
    main()
