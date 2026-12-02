"""模块化场景装配器（由 scene_config.json 驱动）。

相对上游的三处修补（见 docs/PLAN.md §8.1）：
  1. --only <ids>   只装配指定 part（单区预览必需，否则每次都要等全场景）
  2. 每模块 try/except 隔离：一个 part 崩了不拖垮整次装配，失败项写进报告
  3. --report json  机器可读的装配报告，供闸门判定

用法:
    blender -b --python template/assemble_scene.py -- --config scenes/x/scene_config.json
    blender -b --python template/assemble_scene.py -- --config ... --only desk_area,chair \
        --out work/preview_desk.blend --report work/assemble.json
"""
import argparse
import importlib.util
import json
import math
import os
import sys
import traceback

import bpy

TEMPLATE_DIR = os.path.dirname(os.path.abspath(__file__))
if TEMPLATE_DIR not in sys.path:
    sys.path.insert(0, TEMPLATE_DIR)

import scene_helpers

# parts/ 下的契约模块：被各 part import，但自身不是 part（没有 build）
HELPER_MODULES = {"seams", "materials"}


def load_part_module(path):
    name = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Assemble modular part scripts into a Blender scene.")
    p.add_argument("--config", required=True)
    p.add_argument("--only", default=None, help="逗号分隔的 part id（= 文件名去扩展名）")
    p.add_argument("--out", default=None, help="覆盖 output_blend")
    p.add_argument("--report", default=None, help="装配报告 json 路径")
    p.add_argument("--skip-pack", action="store_true", help="不打包贴图（预览用，更快）")
    args = p.parse_args(argv)

    cfg = scene_helpers.load_scene_config(args.config)
    bpy.ops.wm.read_factory_settings(use_empty=True)

    root = bpy.data.objects.new("SCENE_ROOT", None)
    bpy.context.scene.collection.objects.link(root)
    yaw_deg = cfg.get("coordinate_system", {}).get("room_yaw_deg", 0.0)
    root.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))

    parts_dir = cfg["paths"]["parts_dir"]
    if not os.path.isabs(parts_dir):
        parts_dir = os.path.abspath(parts_dir)
    # part 之间互相 import（seams / materials）需要 parts 目录在 sys.path
    if parts_dir not in sys.path:
        sys.path.insert(0, parts_dir)
    only = set(s.strip() for s in args.only.split(",")) if args.only else None

    report = {"parts_dir": parts_dir, "only": sorted(only) if only else None,
              "built": [], "failed": [], "skipped": [], "objects": 0}
    if not os.path.isdir(parts_dir):
        report["failed"].append({"file": parts_dir, "error": "parts_dir does not exist"})
    else:
        for fname in sorted(os.listdir(parts_dir)):
            if not fname.endswith(".py") or fname.startswith("_"):
                continue
            part_id = fname[:-3]
            if part_id in HELPER_MODULES:
                continue
            if only is not None and part_id not in only:
                report["skipped"].append(part_id)
                continue
            mod_path = os.path.join(parts_dir, fname)
            try:
                mod = load_part_module(mod_path)
                if not hasattr(mod, "build"):
                    report["failed"].append({"file": fname, "error": "no build(root, cfg)"})
                    continue
                print("Building %s..." % fname)
                mod.build(root, cfg)
                report["built"].append(part_id)
            except Exception as e:
                tb = traceback.format_exc().strip().splitlines()[-3:]
                report["failed"].append({"file": fname, "error": "%s: %s" % (type(e).__name__, e),
                                         "trace": tb})
                print("! FAILED %s: %s" % (fname, e))

    device = scene_helpers.configure_cycles(bpy.context.scene, cfg)
    if not args.skip_pack:
        try:
            bpy.ops.file.pack_all()
        except Exception as e:
            print("WARN: pack_all failed: %s" % e)

    out_blend = args.out or cfg["paths"]["output_blend"]
    out_blend = os.path.abspath(out_blend)
    os.makedirs(os.path.dirname(out_blend), exist_ok=True)
    report["objects"] = len(bpy.data.objects)
    report["device"] = device
    report["output"] = out_blend
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    print("Assembled %d modules (%d failed), Cycles %s -> %s (%d objects)"
          % (len(report["built"]), len(report["failed"]), device, out_blend, report["objects"]))

    if args.report:
        rp = os.path.abspath(args.report)
        os.makedirs(os.path.dirname(rp), exist_ok=True)
        with open(rp, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("Report ->", rp)

    if report["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
