"""向 work/metrics.jsonl 追加一行指标（幂等：同键覆盖）。

为什么单独一个工具：收敛判断需要跨轮次可比的数据，而"这一轮 match 从 78 涨到 86"
这种话必须落在文件里，否则下一轮谁都不记得。

用法:
    python tools/metrics_log.py --scene scenes/my_room --wave 2 --stage edge \
        --metric median_edge_px --value 1.32 --note "desk_area 修完"
    python tools/metrics_log.py --scene scenes/my_room --show
"""
import argparse
import datetime
import json
import os
import sys


def load_rows(path):
    rows = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
    return rows


def main():
    ap = argparse.ArgumentParser(description="Append a metric row to work/metrics.jsonl.")
    ap.add_argument("--scene", required=True)
    ap.add_argument("--wave", type=int, default=None)
    ap.add_argument("--stage", default=None)
    ap.add_argument("--metric", default=None)
    ap.add_argument("--value", type=float, default=None)
    ap.add_argument("--part", default=None)
    ap.add_argument("--note", default=None)
    ap.add_argument("--show", action="store_true", help="打印现有指标并按轮次汇总")
    args = ap.parse_args()

    path = os.path.join(os.path.abspath(args.scene), "work", "metrics.jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = load_rows(path)

    if args.show:
        if not rows:
            print("（暂无指标）")
            return 0
        print("%-6s %-10s %-22s %-10s %s" % ("wave", "stage", "metric", "value", "note"))
        for r in rows:
            print("%-6s %-10s %-22s %-10s %s" % (r.get("wave"), r.get("stage", ""),
                                                r.get("metric", ""), r.get("value", ""),
                                                r.get("note") or ""))
        return 0

    if args.metric is None or args.value is None:
        raise SystemExit("need --metric and --value (or --show)")

    key = (args.wave, args.stage, args.metric, args.part)
    row = {"wave": args.wave, "stage": args.stage, "metric": args.metric,
           "part": args.part, "value": float(args.value),
           "ts": datetime.datetime.now().isoformat(timespec="seconds")}
    if args.note:
        row["note"] = args.note

    def same_key(r):
        return (r.get("wave"), r.get("stage"), r.get("metric"), r.get("part")) == key

    idx = next((i for i, r in enumerate(rows) if same_key(r)), None)
    if idx is None:
        rows.append(row)
        action = "appended"
    else:
        rows[idx] = row
        action = "replaced"

    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("%s %s = %.4f -> %s" % (action, args.metric, args.value, path))

    # 简单的趋势提示：同一 metric 的多轮对比
    series = [(r.get("wave"), r.get("value")) for r in rows if r.get("metric") == args.metric]
    if len(series) >= 2:
        series.sort()
        print("trend %s: %s" % (args.metric, " -> ".join("%s:%g" % (w, v) for w, v in series[-5:])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
