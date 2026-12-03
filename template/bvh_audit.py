"""全场景 BVHTree 跨 collection 穿模审计。

相对上游的修补：
  1. --json out      输出机器可读 findings（直接进 gate_check）
  2. owner 归属       以 mesh 所在 collection 作为 owner_part
  3. --include-same-collection  默认跳过同 collection 配对（同区内有意贴合不该报）

用法:
    blender -b scene.blend --python template/bvh_audit.py -- --min-overlap 8 --json work/bvh.json
"""
import argparse
import json
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def aabb_overlap(b1, b2, margin=0.002):
    return (b1[0].x <= b2[1].x + margin and b1[1].x >= b2[0].x - margin
            and b1[0].y <= b2[1].y + margin and b1[1].y >= b2[0].y - margin
            and b1[0].z <= b2[1].z + margin and b1[1].z >= b2[0].z - margin)


def world_aabb(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Audit cross-collection mesh intersections using BVHTree.")
    p.add_argument("--min-overlap", type=int, default=8, help="最少相交面片对才报")
    p.add_argument("--shrink", type=float, default=0.002,
                   help="审计前把每个网格沿法向缩小这么多米（默认 2mm）："
                        "贴面接触不算穿模，真实体积相交仍会报")
    p.add_argument("--json", default=None, help="findings 输出路径")
    p.add_argument("--include-same-collection", action="store_true")
    p.add_argument("--limit", type=int, default=60, help="最多打印多少条")
    args = p.parse_args(argv)

    deps = bpy.context.evaluated_depsgraph_get()

    def build_tree(obj):
        """世界坐标 + 按 AABB 中心等比缩小，避免「贴面」被判成穿模。"""
        mw = obj.matrix_world
        vs = [mw @ v.co for v in obj.data.vertices]
        faces = [tuple(p.vertices) for p in obj.data.polygons]
        if args.shrink > 0 and vs:
            mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
            mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
            c = (mn + mx) * 0.5
            f = []
            for i in range(3):
                size = mx[i] - mn[i]
                f.append(max(0.0, 1.0 - 2.0 * args.shrink / size) if size > 1e-6 else 0.0)
            vs = [Vector((c.x + (v.x - c.x) * f[0],
                          c.y + (v.y - c.y) * f[1],
                          c.z + (v.z - c.z) * f[2])) for v in vs]
        return BVHTree.FromPolygons(vs, faces, all_triangles=False)

    entries = []
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.hide_render or len(obj.data.polygons) == 0:
            continue
        owner = obj.users_collection[0].name if obj.users_collection else "Scene"
        entries.append((obj.name, owner, world_aabb(obj), build_tree(obj)))

    hits = []
    n = len(entries)
    for i in range(n):
        n1, c1, b1, t1 = entries[i]
        for j in range(i + 1, n):
            n2, c2, b2, t2 = entries[j]
            if c1 == c2 and not args.include_same_collection:
                continue
            if not aabb_overlap(b1, b2):
                continue
            ov = t1.overlap(t2)
            if len(ov) >= args.min_overlap:
                hits.append({"faces": len(ov), "a": n1, "a_owner": c1,
                             "b": n2, "b_owner": c2})
    hits.sort(key=lambda h: h["faces"], reverse=True)

    print("Audited %d meshes -> %d cross-collection overlaps (>= %d face pairs)"
          % (n, len(hits), args.min_overlap))
    for h in hits[: args.limit]:
        print("  [%5d faces] %s/%s  <->  %s/%s"
              % (h["faces"], h["a_owner"], h["a"], h["b_owner"], h["b"]))

    if args.json:
        out = os.path.abspath(args.json)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        findings = [{
            "id": "f.geo.%03d" % k, "lens": "geometry", "severity": "block",
            "owner_part": h["a_owner"],
            "summary": "%s 与 %s 相交（%d 面片对）" % (h["a"], h["b"], h["faces"]),
            "evidence": [], "metric": {"overlap_faces": h["faces"],
                                       "other_owner": h["b_owner"], "other_object": h["b"]},
            "fix_hint": "",
        } for k, h in enumerate(hits)]
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"lens": "geometry", "meshes": n, "findings": findings}, f,
                      ensure_ascii=False, indent=2)
        print("Findings -> %s" % out)


if __name__ == "__main__":
    main()
