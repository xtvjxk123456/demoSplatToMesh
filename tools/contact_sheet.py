"""把分割出的每个物簇拼成一张 contact sheet（证据帧裁剪 + 标签 + 尺寸）。

输入是 segment_objects.py 的输出（每个物体带 evidence.view / bbox2d / conf）。
人只需扫这一张图，标「过/不过」。
"""
import argparse
import json
import os

from PIL import Image, ImageDraw, ImageFont

THUMB = 360
PAD = 0.18
COLS = 4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--segments", required=True)
    ap.add_argument("--renders-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cols", type=int, default=COLS)
    args = ap.parse_args()

    doc = json.load(open(args.segments, encoding="utf-8"))
    objs = [o for o in doc["objects"] if o.get("evidence", {}).get("view")]
    if not objs:
        raise SystemExit("没有带 evidence 的物体；重跑 segment_objects.py")

    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 18)
        small = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 15)
    except Exception:
        font = small = ImageFont.load_default()

    tiles = []
    for o in objs:
        ev = o["evidence"]
        img = Image.open(os.path.join(args.renders_dir, ev["view"])).convert("RGB")
        x1, y1, x2, y2 = ev["bbox2d"]
        w, h = x2 - x1, y2 - y1
        pad = max(w, h) * PAD
        box = (max(0, int(x1 - pad)), max(0, int(y1 - pad)),
               min(img.width, int(x2 + pad)), min(img.height, int(y2 + pad)))
        crop = img.crop(box)
        # 让裁剪接近方形
        side = max(crop.width, crop.height)
        sq = Image.new("RGB", (side, side), (24, 24, 24))
        sq.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
        tile = sq.resize((THUMB, THUMB), Image.Resampling.LANCZOS)

        b = o["aabb_world"]
        ext = [b[3] - b[0], b[4] - b[1], b[5] - b[2]]
        d = ImageDraw.Draw(tile)
        d.rectangle([0, 0, THUMB, 46], fill=(0, 0, 0))
        d.text((6, 4), "%s  x%.2f" % (o["label"], ev.get("conf") or 0), fill=(255, 255, 0), font=font)
        d.text((6, 25), "%.2f x %.2f x %.2f m  s=%d" % (ext[0], ext[1], ext[2], o["support"]),
               fill=(200, 220, 255), font=small)
        tiles.append(tile)

    cols = max(1, args.cols)
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * THUMB, rows * THUMB), (24, 24, 24))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * THUMB, (i // cols) * THUMB))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    sheet.save(args.out, quality=90)
    print("%d 个物簇 -> %s (%dx%d)" % (len(tiles), args.out, sheet.width, sheet.height))


if __name__ == "__main__":
    main()
