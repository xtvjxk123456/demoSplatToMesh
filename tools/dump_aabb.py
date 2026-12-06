"""Blender 侧：把每个 mesh 的世界 AABB 导出成 json（review_part 复用）。"""
import json
import os
import sys
import tempfile

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[0] if argv else os.path.join(tempfile.gettempdir(), "opencode", "model_aabb.json")

data = {}
for o in bpy.data.objects:
    if o.type != "MESH":
        continue
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    data[o.name] = {
        "mn": [min(v[i] for v in bb) for i in range(3)],
        "mx": [max(v[i] for v in bb) for i in range(3)],
        "owner": o.users_collection[0].name if o.users_collection else "Scene",
    }
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
with open(out, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
print("wrote %d objects -> %s" % (len(data), out))
