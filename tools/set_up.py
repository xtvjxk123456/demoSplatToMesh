"""把选定的「上方向」写入 calibration.json（人工/agent 选择的落地入口）。

三种来源，优先级从高到低：
  1. --rotation-file R.json    直接给 3x3（旧标定的复用、或外部工具算出的矩阵）
  2. --pick <id> --candidates 从 orient_candidates.py 的产物里选一个
  3. --up-vector x,y,z         直接给上方向

写入后可选重渲一张确认图，避免"改完不知道对不对"。

用法:
    python tools/set_up.py --calib work/calibration.json --candidates work/orientation_candidates.json --pick 0
    python tools/set_up.py --calib work/calibration.json --up-vector=-0.017,-0.921,-0.389 --ply data/splat.ply --verify ref.png
"""
import argparse
import datetime
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ply_io


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    p = argparse.ArgumentParser(description="Write the chosen up-direction into calibration.json.")
    p.add_argument("--calib", required=True, help="calibration.json（不存在则新建）")
    p.add_argument("--candidates", default=None, help="orientation_candidates.json")
    p.add_argument("--pick", type=int, default=None, help="候选 id")
    p.add_argument("--up-vector", default=None, help="上方向 x,y,z")
    p.add_argument("--rotation-file", default=None, help="3x3 或 4x4 旋转矩阵 json")
    p.add_argument("--source", default=None, help="覆盖来源标注：geometry / agent-visual / human")
    p.add_argument("--note", default=None, help="为什么选它（写进标定，便于复核）")
    p.add_argument("--note-file", default=None, help="从 UTF-8 文件读 note，避免命令行编码问题")
    p.add_argument("--ply", default=None, help="配合 --up-vector 做一次对齐闸门检查")
    p.add_argument("--force", action="store_true", help="闸门不过也写入")
    args = p.parse_args()

    if args.rotation_file:
        R = np.asarray(load_json(args.rotation_file), dtype=np.float64)
        if R.shape == (4, 4):
            R = R[:3, :3]
        if R.shape != (3, 3):
            raise SystemExit("rotation file must be 3x3 or 4x4, got %s" % (R.shape,))
        label, source = "rotation-file", (args.source or "human")
        normal = None
    elif args.pick is not None:
        cands = (load_json(args.candidates) or {}).get("candidates") or []
        hit = [c for c in cands if c.get("id") == args.pick]
        if not hit:
            raise SystemExit("candidate id %d not found in %s" % (args.pick, args.candidates))
        c = hit[0]
        R = np.asarray(c["rotation"], dtype=np.float64)
        normal = c.get("normal")
        label = "candidate#%d(%s)" % (c["id"], c.get("source", "?"))
        source = args.source or "human"
        gate = c.get("gate")
    elif args.up_vector:
        vec = [float(t) for t in args.up_vector.split(",")]
        R = ply_io.rotation_from_up_vector(vec)
        normal = vec
        label, source = "up-vector(%s)" % args.up_vector, (args.source or "human")
        gate = None
    else:
        raise SystemExit("need one of --rotation-file / --pick / --up-vector")

    if args.note_file:
        with open(args.note_file, "r", encoding="utf-8") as f:
            args.note = f.read().strip()

    # 正交性自检：写进去的矩阵必须是合法旋转，否则下游全部歪
    if not np.allclose(R @ R.T, np.eye(3), atol=1e-5) or abs(np.linalg.det(R) - 1.0) > 1e-5:
        raise SystemExit("rotation is not a proper rotation matrix (det=%.6f)" % np.linalg.det(R))

    if args.ply and gate is None:
        arr = ply_io.open_ply_memmap(args.ply)
        ply_io.require_3dgs(arr)
        n = len(arr)
        idx = np.arange(n)
        if n > 200000:
            rng = np.random.default_rng(0)
            idx = np.sort(rng.choice(n, 200000, replace=False))
        raw = np.stack([arr["x"][idx], arr["y"][idx], arr["z"][idx]], axis=1).astype(np.float32)
        op = ply_io.sigmoid(arr["opacity"][idx])
        smax = ply_io.max_scales(arr)[idx]
        core = raw[(op >= 0.3) & (smax <= 0.35)]
        if len(core) < 1000:
            core = raw
        gate = ply_io.check_alignment(core @ R.T.astype(np.float32))

    calib = load_json(args.calib, default={}) or {}
    calib["up"] = {
        "label": label,
        "source": source,
        "rotation": [[float(v) for v in row] for row in R],
        "normal": None if normal is None else [float(v) for v in normal],
        "note": args.note,
        "gate": gate,
        "chosen_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }

    ok = True
    if gate is not None:
        ok = bool(gate.get("pass"))
        print("gate: %s" % ("PASS" if ok else "FAIL -> " + "; ".join(gate.get("reasons", []))))
        if not ok:
            print("  horizontal_planes=%d vertical_planes=%d support=%.3f above=%s"
                  % (gate.get("horizontal_planes", -1), gate.get("vertical_planes", -1),
                     gate.get("horizontal_support", -1.0), gate.get("mass_above_floor")))
    if not ok and not args.force:
        raise SystemExit("Refusing to write a calibration that fails the alignment gate. Use --force to override.")

    out = os.path.abspath(args.calib)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(calib, f, ensure_ascii=False, indent=2)
    print("calibration -> %s  (up=%s, source=%s)" % (out, label, source))


if __name__ == "__main__":
    main()
