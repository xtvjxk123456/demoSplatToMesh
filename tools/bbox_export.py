"""从 blockout_edit.blend 导出 bbox：用户在 Blender 里拖过/改过顶点后的值。

用法：
    blender -b scenes/playroom/work/blockout_edit.blend --python tools/bbox_export.py -- \
        --scene scenes/playroom --out scenes/playroom/work/inventory_from_blend.json

加 --write 会直接写回 inventory.json（先备份）。
"""
import argparse
import json
import os
import shutil
import sys

import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--scene", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--write", action="store_true")
    return p.parse_args(argv)


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    a = parse_args()
    scene_dir = os.path.abspath(a.scene)
    inv_path = os.path.join(scene_dir, "work", "inventory.json")
    inv = read_json(inv_path)
    old = {o["id"]: list(o["bbox_m"]) for o in inv.get("objects", []) if o.get("bbox_m")}
    root = bpy.data.objects.get("SCENE_ROOT")
    if not root:
        raise SystemExit("找不到 SCENE_ROOT")
    to_local = root.matrix_world.inverted()

    result = {}
    for obj in bpy.data.objects:
        if not obj.name.startswith("BO_") or obj.type != "MESH":
            continue
        oid = obj.get("object_id")
        if not oid:
            continue
        ws = [obj.matrix_world @ v.co for v in obj.data.vertices]
        ls = [to_local @ p for p in ws]
        lo = [min(p[i] for p in ls) for i in range(3)]
        hi = [max(p[i] for p in ls) for i in range(3)]
        result[oid] = [round(v, 4) for v in (lo + hi)]

    out = {"schema": "inventory_from_blend/1", "scene": inv.get("scene"), "objects": result}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("EXPORT -> %s  (%d objects)" % (a.out, len(result)))

    for oid in sorted(result):
        if oid in old:
            d = [round(result[oid][i] - old[oid][i], 3) for i in range(6)]
            if any(abs(v) >= 0.005 for v in d):
                print("  %-26s %s -> %s  delta=%s" % (oid, old[oid], result[oid], d))

    if a.write:
        shutil.copyfile(inv_path, inv_path + ".bak")
        for o in inv.get("objects", []):
            oid = o.get("id")
            if oid in result:
                o["bbox_m"] = result[oid]
                o["bbox_revision"] = {
                    "date": "2026-12-05",
                    "by": "blender-editor",
                    "old_bbox_m": old.get(oid),
                    "new_bbox_m": result[oid],
                    "reason": "用户在 blockout_edit.blend 里手动拖动/编辑 bbox 后导出。",
                }
        with open(inv_path, "w", encoding="utf-8") as f:
            json.dump(inv, f, ensure_ascii=False, indent=1)
        print("WROTE ->", inv_path, "(backup: %s.bak)" % inv_path)


if __name__ == "__main__":
    main()
