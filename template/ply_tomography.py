"""3DGS .ply 诊断与断层切片（memmap，不整体读入内存）。

相对上游的修补：stats 支持 --json，便于下游闸门解析。

用法:
    python template/ply_tomography.py stats data/splat.ply --json work/ply_stats.json
    python template/ply_tomography.py slab data/splat.ply --z-min 0.70 --z-max 0.85 --out slab.png
"""
import argparse
import json
import os

import numpy as np


def open_ply_memmap(ply_path):
    type_map = {
        "float": "<f4", "float32": "<f4",
        "double": "<f8", "float64": "<f8",
        "uchar": "u1", "uint8": "u1",
        "char": "i1", "int8": "i1",
        "int": "<i4", "int32": "<i4",
    }
    props, n_verts, offset = [], 0, 0
    with open(ply_path, "rb") as f:
        while True:
            line = f.readline()
            if not line:
                raise ValueError("Unexpected EOF before end_header")
            s = line.decode("ascii", "replace").strip()
            if s.startswith("element vertex"):
                n_verts = int(s.split()[-1])
            elif s.startswith("property"):
                parts = s.split()
                if len(parts) != 3:
                    raise ValueError("Unsupported property: %r" % s)
                _, typ, name = parts
                if typ not in type_map:
                    raise ValueError("Unsupported type %r (%s)" % (typ, name))
                props.append((name, type_map[typ]))
            elif s == "end_header":
                offset = f.tell()
                break
    return np.memmap(ply_path, dtype=np.dtype(props), mode="r", offset=offset, shape=(n_verts,))


def to_zup(arr, ply_up="Y"):
    x = arr["x"].astype(np.float32)
    y = arr["y"].astype(np.float32)
    z = arr["z"].astype(np.float32)
    if ply_up.upper() == "Y":
        return x, -z, y
    return x, y, z


def cmd_stats(args):
    arr = open_ply_memmap(args.ply)
    x, y, z = to_zup(arr, args.up)
    result = {"ply": os.path.abspath(args.ply), "points": int(len(arr)), "up": args.up}
    print("Points: %s" % format(len(arr), ","))
    for name, v in [("X", x), ("Y", y), ("Z", z)]:
        p1, p50, p99 = [float(t) for t in np.percentile(v, [1, 50, 99])]
        result[name] = {"p01": p1, "p50": p50, "p99": p99}
        print("  %s (m): p01=%+.3f  p50=%+.3f  p99=%+.3f" % (name, p1, p50, p99))

    if "scale_0" in (arr.dtype.names or ()):
        smax = np.maximum.reduce([np.exp(arr["scale_%d" % i].astype(np.float32)) for i in range(3)])
        pcts = {str(p): float(np.percentile(smax, p)) for p in [50, 90, 95, 98, 99, 99.5, 99.9, 100]}
        result["max_scale_m"] = pcts
        print("Max Gaussian scale percentiles (m):")
        for p, val in pcts.items():
            print("  p%-5s: %.4f m" % (p, val))
    if "opacity" in (arr.dtype.names or ()):
        op = 1.0 / (1.0 + np.exp(-arr["opacity"].astype(np.float32)))
        pcts = {str(p): float(np.percentile(op, p)) for p in [5, 25, 50, 75, 95]}
        result["opacity"] = pcts
        print("Opacity percentiles:")
        for p, val in pcts.items():
            print("  p%-4s: %.4f" % (p, val))

    if args.json:
        out = os.path.abspath(args.json)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("Stats -> %s" % out)


def cmd_slab(args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    arr = open_ply_memmap(args.ply)
    x, y, z = to_zup(arr, args.up)
    mask = (z >= args.z_min) & (z <= args.z_max)
    if "opacity" in (arr.dtype.names or ()) and args.min_opacity > 0:
        op = 1.0 / (1.0 + np.exp(-arr["opacity"].astype(np.float32)))
        mask &= (op >= args.min_opacity)

    xs, ys = x[mask], y[mask]
    print("Slab Z=[%.3f, %.3f] m -> %s points" % (args.z_min, args.z_max, format(len(xs), ",")))
    if len(xs) == 0:
        return
    if len(xs) > 150000:
        rng = np.random.default_rng(0)
        sel = rng.choice(len(xs), 150000, replace=False)
        xs, ys = xs[sel], ys[sel]

    fig, ax = plt.subplots(figsize=(8, 8), dpi=150)
    ax.scatter(xs, ys, s=0.5, alpha=0.4, color="#1f77b4", linewidths=0)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_title("Point-Cloud Slab Z in [%.2f, %.2f] m" % (args.z_min, args.z_max))
    ax.grid(True, ls="--", lw=0.5, alpha=0.5)
    fig.tight_layout()
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print("Saved slab plot -> %s" % out)


def main():
    p = argparse.ArgumentParser(description="3DGS PLY diagnostics and slab tomography.")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("stats")
    ps.add_argument("ply")
    ps.add_argument("--up", default="Y", choices=["Y", "Z"])
    ps.add_argument("--json", default=None)
    ps.set_defaults(func=cmd_stats)

    pl = sub.add_parser("slab")
    pl.add_argument("ply")
    pl.add_argument("--z-min", type=float, required=True)
    pl.add_argument("--z-max", type=float, required=True)
    pl.add_argument("--min-opacity", type=float, default=0.1)
    pl.add_argument("--up", default="Y", choices=["Y", "Z"])
    pl.add_argument("--out", default="slab.png")
    pl.set_defaults(func=cmd_slab)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
