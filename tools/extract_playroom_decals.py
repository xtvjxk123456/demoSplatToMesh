"""从已标定的两张 splat 参考图提取墙面贴花。请在项目根目录用 s2m310 执行。"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


SCENE = Path("scenes/playroom")
OUT = SCENE / "data/detail_decals"
SPEC = SCENE / "work/wall_decals.json"


def project_wall(rgb, camera, rect, fixed_axis, plane, pixels_per_metre, rotation):
    u0, u1, z0, z1 = rect
    width = round((u1 - u0) * pixels_per_metre)
    height = round((z1 - z0) * pixels_per_metre)
    u, z = np.meshgrid(u0 + (np.arange(width) + .5) / pixels_per_metre,
                      z1 - (np.arange(height) + .5) / pixels_per_metre)
    coords = [u, u, z]
    coords[fixed_axis] = np.full_like(u, plane)
    world = np.stack(coords, axis=-1) @ rotation.T
    c2w = np.asarray(camera["c2w"])
    x, y, depth = ((world - c2w[:3, 3]) @ c2w[:3, :3]).transpose(2, 0, 1)
    depth = -depth
    valid = depth > .1
    d = np.maximum(depth, .1)
    px = np.where(valid, camera["cx"] + camera["fx"] * x / d - .5, -1)
    py = np.where(valid, camera["cy"] - camera["fy"] * y / d - .5, -1)
    return cv2.remap(rgb, px.astype(np.float32), py.astype(np.float32), cv2.INTER_LINEAR)


def srgb_to_linear(rgb):
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)


def linear_to_srgb(rgb):
    return np.where(rgb <= .0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - .055)


def decal_layers(images, wall_color):
    background = [cv2.medianBlur(image, 61) for image in images]
    a, b = [(image.astype(np.float32) - bg) / np.maximum(bg, 30)
            for image, bg in zip(images, background)]
    divergence = np.linalg.norm(a - b, axis=2)
    signal = np.minimum(np.max(np.abs(a), axis=2), np.max(np.abs(b), axis=2))
    valid = (divergence < .46) & (images[0].max(axis=2) > 14) & (images[1].max(axis=2) > 14)
    alpha = np.clip((signal - .085) / .12, 0, 1) * valid
    rgb = srgb_to_linear(images[0] / 255.0)
    bg = srgb_to_linear(np.maximum(background[0], 30) / 255.0)
    base = np.clip(rgb / bg * np.asarray(wall_color), 0, 1)
    return np.round(255 * linear_to_srgb(base)).astype(np.uint8), alpha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mats-reference', type=Path, help='Optional calibrated overhead image for the block-box lid')
    parser.add_argument('--wall', choices=('north', 'east', 'west'), help='Regenerate only the selected wall atlas')
    args = parser.parse_args()
    spec = json.loads(SPEC.read_text(encoding="utf8"))
    camera_list = json.loads((SCENE / "work/poses.json").read_text(encoding="utf8"))["cameras"]
    cameras = {cam["id"]: cam for cam in camera_list}
    angle = np.deg2rad(json.loads((SCENE / "scene_config.json").read_text(encoding="utf8"))
                         ["coordinate_system"]["room_yaw_deg"])
    c, s = np.cos(angle), np.sin(angle)
    rotation = np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))
    OUT.mkdir(parents=True, exist_ok=True)
    for key, wall in spec["walls"].items():
        if args.wall and key != args.wall:
            continue
        supplemental = wall.get("supplemental_view")
        images = []
        aligned_images = []
        for view in wall["views"]:
            if supplemental and view == supplemental["id"]:
                extra_poses = json.loads((SCENE / supplemental["pose_file"]).read_text(encoding="utf8"))
                camera = next(pose for pose in extra_poses["cameras"] if pose["id"] == view)
                image_path = SCENE / supplemental["image"]
            else:
                camera = cameras[view]
                image_path = SCENE / "renders/ref" / f"{view}.png"
            ref = Image.open(image_path).convert("RGB")
            if ref.size != (camera["width"], camera["height"]):
                raise ValueError(f"Reference resolution mismatch: {view}")
            images.append(project_wall(np.asarray(ref), camera, wall["atlas_rect_m"],
                                       wall["fixed_axis"], wall["plane_m"], spec["pixels_per_m"], rotation))
            if "aligned_regions" in wall:
                aligned_images.append(project_wall(np.asarray(ref), camera, wall["atlas_rect_m"],
                                                   wall["fixed_axis"], wall["source_plane_m"],
                                                   spec["pixels_per_m"], rotation))
        display, alpha = decal_layers(images, spec["wall_linear_rgb"])
        atlas = np.zeros((*alpha.shape, 4), dtype=np.uint8)
        regions = [(display, alpha, rect, (0, 0)) for rect in wall["regions_px"]]
        if aligned_images:
            color, mask = decal_layers(aligned_images, spec["wall_linear_rgb"])
            regions.extend((color, mask, item["source_rect_px"], item["offset_px"])
                           for item in wall["aligned_regions"])
        for display, alpha, (x, y, w, h), (dx, dy) in regions:
            region = np.s_[y:y+h, x:x+w]
            target = np.s_[y+dy:y+dy+h, x+dx:x+dx+w]
            mask = cv2.GaussianBlur(alpha[region], (5, 5), .85)
            atlas[target][:, :, :3] = display[region]
            atlas[target][:, :, 3] = np.round(255 * mask).astype(np.uint8)
            if np.count_nonzero(mask > .35) < 12:
                raise ValueError(f"Insufficient overlap in {key}: {x, y, w, h}")
        Image.fromarray(atlas).save(OUT / f"{key}.png")

    if args.wall:
        return

    # 已登记的储物间画框。把同一张原尺寸参考图里的四角透视拉正。
    measurements = json.loads((SCENE / "work/spec_batch2.json").read_text(encoding="utf8"))
    frame = next(entry for entry in measurements["items"] if entry["id"] == "storage.picture")
    view = "ref_east_window"
    corners = np.asarray(frame["observations"][view]["pixels_uv"], dtype=np.float32)
    width, height = 192, 112
    destination = np.array(((0, 0), (width-1, 0), (width-1, height-1), (0, height-1)), dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(corners, destination)
    image = np.asarray(Image.open(SCENE / "renders/ref" / f"{view}.png").convert("RGB"))
    picture = cv2.warpPerspective(image, matrix, (width, height), flags=cv2.INTER_CUBIC)
    Image.fromarray(picture[6:-6, 9:-9]).save(OUT / "storage_picture.png")

    # 东墙下方黑画：按两机位量测中的正视四角，生成可重复的贴图。
    frame_spec = json.loads((SCENE / "work/east_lower_picture.json").read_text(encoding="utf8"))
    view = frame_spec["source_view"]
    corners = np.asarray(frame_spec["reference_uv"][view], dtype=np.float32)
    image = np.asarray(Image.open(SCENE / "renders/ref" / f"{view}.png").convert("RGB"))
    matrix = cv2.getPerspectiveTransform(corners, destination)
    picture = cv2.warpPerspective(image, matrix, (width, height), flags=cv2.INTER_CUBIC)
    Image.fromarray(picture[4:-4, 6:-6]).save(OUT / "east_lower_picture.png")

    # 小桌上转块板的彩色正面，来源为冻结总览；以可见边角拉正到供 UV 采样的矩形。
    view = "ref_overview_nw"
    corners = np.asarray(((249, 553), (296, 549), (298, 591), (250, 595)), dtype=np.float32)
    destination = np.asarray(((0, 0), (159, 0), (159, 159), (0, 159)), dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(corners, destination)
    image = np.asarray(Image.open(SCENE / "renders/ref" / f"{view}.png").convert("RGB"))
    picture = cv2.warpPerspective(image, matrix, (160, 160), flags=cv2.INTER_CUBIC)
    Image.fromarray(picture).save(OUT / "kids_activity.png")


    if args.mats_reference:
        # 同一张俯视参考中的积木盒。物体四角已登记在 spec_batch2。
        box = next(item for item in measurements["measurements"] if item["id"] == "floor.block_box")
        corners = np.asarray(box["observations"]["meas_mats"]["pixels_uv"], dtype=np.float32)
        photo = Image.open(args.mats_reference).convert("RGB")
        corners *= photo.width / 900
        dst = np.asarray(((0, 0), (255, 0), (255, 255), (0, 255)), dtype=np.float32)
        matrix = cv2.getPerspectiveTransform(corners, dst)
        print_rgb = cv2.warpPerspective(np.asarray(photo), matrix, (256, 256), flags=cv2.INTER_CUBIC)
        print_rgb = np.clip(print_rgb * (1.0, 1.11, 1.27), 0, 255).astype(np.uint8)
        Image.fromarray(print_rgb).save(OUT / "rug_block_box.png")


if __name__ == "__main__":
    main()
