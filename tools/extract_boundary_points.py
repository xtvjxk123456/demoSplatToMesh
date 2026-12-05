r"""从掩膜自动提取外边界候选点，简化人工标注。

用途：用户不再需要在 Blender 或图片里手工读像素，这个工具自动找掩膜轮廓上的
特征点（角、曲率变化、极值点），然后让用户在 Blender 或小图上只需要**修正**而不是全手工。

用法：
    python tools/extract_boundary_points.py --masks %TEMP%\opencode\masks_seg \
        --labels "rug,mat" --out work/footprint_boundary_points.json \
        --preview-dir reviews/evidence/boundary_preview

输出：work/footprint_boundary_points.json
    {
      "000_rug.png": [[u, v], [u, v], ...],  # 自动检测的候选点
      ...
    }

工作流：
    1. 分割得到掩膜 → 本工具自动提取角点/极值
    2. 用户在小图或 Blender 中查看、验证、修改 → 保存回 JSON
    3. footprint_z0.py 读此 JSON 做边界校验
"""
import argparse
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

try:
    from scipy import ndimage
    from scipy.ndimage import distance_transform_edt
except ImportError:
    print("Error: scipy not found. Install with:")
    print("  python -m pip install scipy")
    raise


def extract_boundary_candidates(mask, num_candidates=4):
    """
    从掩膜中提取候选外边界点。

    策略：
    1. 距离变换找内部
    2. 轮廓上按梯度方向找曲率变化
    3. 加上 x/y 极值点
    """
    # 轮廓提取
    kernel = ndimage.generate_binary_structure(2, 2)
    boundary = mask & ~ndimage.binary_erosion(mask, structure=kernel)

    # 获取轮廓像素
    ys, xs = np.nonzero(boundary)
    if len(xs) < 10:
        return []

    pts = np.stack([xs, ys], axis=1).astype(float)

    # 1. 四个极值点
    extremes = [
        pts[np.argmin(pts[:, 0])],  # 左
        pts[np.argmax(pts[:, 0])],  # 右
        pts[np.argmin(pts[:, 1])],  # 上
        pts[np.argmax(pts[:, 1])],  # 下
    ]

    # 2. 曲率变化点（粗略）
    # 计算轮廓点的法向（内侧），然后找法向变化最大的点
    dist = distance_transform_edt(mask).astype(float)
    dist_at_boundary = dist[ys, xs]

    # 法向变化（Sobel）
    grad_y = ndimage.sobel(dist, axis=0)[ys, xs]
    grad_x = ndimage.sobel(dist, axis=1)[ys, xs]
    grad_mag = np.hypot(grad_x, grad_y)

    # 曲率（梯度方向变化）
    if len(grad_mag) > 10:
        grad_x_norm = grad_x / np.maximum(grad_mag, 1e-6)
        grad_y_norm = grad_y / np.maximum(grad_mag, 1e-6)
        curvature = np.hypot(
            np.gradient(grad_x_norm), np.gradient(grad_y_norm)
        )
        # 取最大曲率的几个点
        top_curv_idx = np.argsort(-curvature)[:max(2, num_candidates // 2)]
        for idx in top_curv_idx:
            extremes.append(pts[idx])

    # 去重（距离 < 20px）
    unique = []
    for p in extremes:
        if not any(np.linalg.norm(p - u) < 20 for u in unique):
            unique.append(p)

    return unique[:num_candidates]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--masks", required=True, help="分割输出目录（含 index.json）")
    ap.add_argument("--labels", default=None, help="标签过滤（可选）")
    ap.add_argument("--out", required=True, help="输出 JSON 文件")
    ap.add_argument("--preview-dir", default=None, help="预览图输出目录")
    ap.add_argument("--num-points", type=int, default=4, help="每个掩膜的候选点数")
    args = ap.parse_args()

    masks_dir = Path(args.masks)
    index_file = masks_dir / "index.json"

    if not index_file.exists():
        print(f"✗ No index.json in {masks_dir}")
        return 1

    with open(index_file, encoding="utf-8") as f:
        index = json.load(f)

    output = {}

    for entry in index:
        filename = entry["file"]
        label = entry.get("label", "")

        # 标签过滤
        if args.labels:
            if not any(l.lower() in label.lower() for l in args.labels.split(",")):
                continue

        mask_path = masks_dir / filename
        if not mask_path.exists():
            print(f"⚠ Missing: {filename}")
            continue

        # 读掩膜
        mask = np.asarray(Image.open(mask_path).convert("L")) > 127

        # 提取候选点
        candidates = extract_boundary_candidates(mask, num_candidates=args.num_points)

        if not candidates:
            print(f"⚠ {filename}: no boundary candidates found")
            continue

        # 转为列表（JSON 序列化）
        output[filename] = [[float(x), float(y)] for x, y in candidates]
        print(f"✓ {filename}: {len(candidates)} candidates")

        # 预览图
        if args.preview_dir:
            os.makedirs(args.preview_dir, exist_ok=True)
            im = Image.open(mask_path).convert("RGB")
            d = ImageDraw.Draw(im)

            # 绘制掩膜轮廓
            boundary_mask = mask & ~ndimage.binary_erosion(mask)
            im_boundary = Image.new("RGB", mask.shape[::-1], color="black")
            im_boundary.paste((0, 255, 100), mask=Image.fromarray(boundary_mask.astype(np.uint8) * 255))

            # 绘制候选点
            for x, y in candidates:
                d.ellipse((x-6, y-6, x+6, y+6), outline="red", width=2)
                d.text((x+8, y+8), "●", fill="red")

            # 添加标签
            d.text((8, 8), f"{label} ({len(candidates)} pts)", fill="white")

            out_path = Path(args.preview_dir) / f"{Path(filename).stem}_candidates.jpg"
            im.save(out_path, quality=90)
            print(f"  preview -> {out_path}")

    # 保存 JSON
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n✓ Saved {len(output)} masks to {args.out}")
    print(f"\n用法：")
    print(f"  1. 检查预览图 (--preview-dir)")
    print(f"  2. 修改 {args.out} 中的坐标")
    print(f"  3. 运行 footprint_z0.py --boundary-points {args.out}")

    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
