"""用 inventory 的 bbox 搭一个草模（blockout）：一物一方块，只对位置/体积。

用途：在抠细节之前，先用方块把整个房间摆出来，和 splat 参考图比。
    方块错了就改 bbox；bbox 稳定后再进 parts/ 建真几何。

输入：scenes/<scene>/work/inventory.json（bbox_m = [x0,y0,z0,x1,y1,z1]，房间本地系）
输出：blockout.blend + blockout_report.json

运行（Blender 后台）：
    blender -b --python tools/bbox_blockout.py -- --scene scenes/playroom \
        --out %TEMP%/opencode/blockout.blend --report scenes/playroom/work/blockout_report.json

注意：方块挂在 SCENE_ROOT 下，绕 Z 转 room_yaw_deg，和 parts/ 的装配方式一致。
"""
import argparse
import json
import math
import os
import sys

import bpy


COLORS = {
    "high": (0.45, 0.62, 0.50, 1.0),
    "medium": (0.78, 0.66, 0.34, 1.0),
    "low": (0.80, 0.45, 0.35, 1.0),
    "unknown": (0.55, 0.55, 0.55, 1.0),
}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--scene", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--report", required=True)
    p.add_argument("--only", default=None, help="逗号分隔的 id 前缀；默认全部")
    p.add_argument("--exclude", default=None, help="逗号分隔的 id 前缀；排除")
    p.add_argument("--min-size", type=float, default=0.01)
    return p.parse_args(argv)


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def material(name, rgba):
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = 0.9
    return mat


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
    collection.objects.link(obj)
    obj.parent = root
    return obj


def main():
    a = parse_args()
    scene_dir = os.path.abspath(a.scene)
    cfg = read_json(os.path.join(scene_dir, "scene_config.json"))
    inv = read_json(os.path.join(scene_dir, "work", "inventory.json"))
    yaw = float(cfg.get("coordinate_system", {}).get("room_yaw_deg", 0.0))

    only = [s.strip() for s in a.only.split(",")] if a.only else None
    exclude = [s.strip() for s in a.exclude.split(",")] if a.exclude else []
    objects = []
    for o in inv.get("objects", []):
        oid = o.get("id", "?")
        if only and not any(oid.startswith(p) for p in only):
            continue
        if any(oid.startswith(p) for p in exclude):
            continue
        b = o.get("bbox_m")
        if not b or len(b) != 6:
            continue
        x0, x1 = sorted((float(b[0]), float(b[3])))
        y0, y1 = sorted((float(b[1]), float(b[4])))
        z0, z1 = sorted((float(b[2]), float(b[5])))
        size = [max(x1 - x0, a.min_size), max(y1 - y0, a.min_size), max(z1 - z0, a.min_size)]
        center = [(x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0]
        objects.append({
            "id": oid, "zone": o.get("zone"), "kind": o.get("kind"),
            "confidence": o.get("confidence", "unknown"),
            "bbox_m": [x0, y0, z0, x1, y1, z1],
            "center_m": [round(v, 4) for v in center],
            "size_m": [round(v, 4) for v in size],
            "bbox_source": o.get("bbox_source"),
        })

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    col = bpy.data.collections.new("BLOCKOUT")
    scene.collection.children.link(col)

    root = bpy.data.objects.new("SCENE_ROOT", None)
    root.rotation_euler[2] = math.radians(yaw)
    scene.collection.objects.link(root)

    mats = {k: material("BO_" + k, v) for k, v in COLORS.items()}
    for r in objects:
        conf = r["confidence"] if r["confidence"] in mats else "unknown"
        obj = add_box("BO_" + r["id"].replace(".", "_"), r["center_m"], r["size_m"],
                      mats[conf], col, root)
        obj["object_id"] = r["id"]
        obj["zone"] = r["zone"] or ""
        obj["confidence"] = r["confidence"]

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))

    report = {
        "schema": "blockout/1",
        "scene": inv.get("scene"),
        "source": os.path.abspath(os.path.join(scene_dir, "work", "inventory.json")),
        "coordinate_frame": "room-local metres, boxes parented to SCENE_ROOT (yaw=%.3f deg)" % yaw,
        "note": "一物一方块，只用于整体位置/体积对位；不是交付几何。",
        "room_yaw_deg": yaw,
        "count": len(objects),
        "objects": objects,
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True)
    with open(a.report, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("BLOCKOUT -> %s  (%d boxes)" % (a.out, len(objects)))
    print("REPORT   -> %s" % a.report)


if __name__ == "__main__":
    main()
