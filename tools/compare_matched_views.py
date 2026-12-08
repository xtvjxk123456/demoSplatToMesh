"""用冻结机位的同分辨率 PNG 生成并排对照和画面诊断指标。"""
import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw


def metrics(reference, render, region=None):
    a, b = [np.asarray(image, dtype=np.float32) for image in (reference, render)]
    error = np.abs(a - b).mean(axis=2)
    a, b = [cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) for image in (a, b)]

    def blur(image):
        return cv2.GaussianBlur(image, (11, 11), 1.5)

    u, v = blur(a), blur(b)
    c1, c2 = (.01 * 255) ** 2, (.03 * 255) ** 2
    ssim = (2 * u * v + c1) * (2 * (blur(a * b) - u * v) + c2)
    ssim /= (u * u + v * v + c1) * (blur(a * a) + blur(b * b) - u * u - v * v + c2)
    if region is not None:
        ssim, error = ssim[region], error[region]
    return {"luminance_ssim": float(ssim.mean()), "rgb_mae_255": float(error.mean())}


def comparison(images, labels, path):
    canvas = Image.new("RGB", (540 * len(images), 568), "white")
    draw = ImageDraw.Draw(canvas)
    for i, (image, label) in enumerate(zip(images, labels)):
        image = image.copy()
        image.thumbnail((540, 540), Image.Resampling.LANCZOS)
        draw.text((i * 540 + 8, 8), label, fill="black")
        canvas.paste(image, (i * 540, 28))
    canvas.save(path, quality=94)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--baseline-dir", type=Path)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    pose_file = args.scene / "work/poses.json"
    cameras = json.loads(pose_file.read_text(encoding="utf8"))["cameras"]
    report = {"poses_sha256": hashlib.sha256(pose_file.read_bytes()).hexdigest(),
              "scope": "Full-frame appearance diagnostics. Object criteria require separate evidence.",
              "views": {}}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    directories = {"Splat": args.scene / "renders/ref"}
    if args.baseline_dir:
        directories["Baseline"] = args.baseline_dir
    directories["Blender"] = args.model_dir
    for camera in cameras:
        name = camera["id"]
        images = {}
        for label, directory in directories.items():
            with Image.open(directory / f"{name}.png") as image:
                if image.size != (camera["width"], camera["height"]):
                    raise ValueError(f"Resolution does not match the frozen camera: {image.filename}")
                images[label] = image.convert("RGB")
        report["views"][name] = {label: metrics(images["Splat"], image)
                                 for label, image in images.items() if label != "Splat"}
        comparison(images.values(), [f"{name} | {label}" for label in images],
                   args.out_dir / f"compare_{name}.jpg")
    report["mean"] = {label: {key: float(np.mean([view[label][key] for view in report["views"].values()]))
                              for key in ("luminance_ssim", "rgb_mae_255")}
                      for label in directories if label != "Splat"}
    (args.out_dir / "image_metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report["mean"], indent=2))


if __name__ == "__main__":
    main()
