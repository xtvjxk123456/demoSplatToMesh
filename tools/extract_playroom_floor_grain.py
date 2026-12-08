"""Extract repeatable wood-grain detail from calibrated Playroom reference frames."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', required=True, type=Path)
    parser.add_argument('--spec', required=True, type=Path)
    parser.add_argument('--masks', required=True, type=Path)
    parser.add_argument('--evidence', required=True, type=Path)
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text(encoding='utf8'))
    config = json.loads((args.scene / 'scene_config.json').read_text(encoding='utf8'))
    yaw = np.deg2rad(config['coordinate_system']['room_yaw_deg'])
    c, s = np.cos(yaw), np.sin(yaw)
    rotation = np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))
    x0, y0, x1, y1 = spec['bounds_local_m']
    n = spec['atlas_resolution']
    u = (np.arange(n) + .5) / n
    x, y = np.meshgrid(x0 + u*(x1-x0), y1 - u*(y1-y0))
    world = np.stack((x, y, np.zeros_like(x)), axis=-1) @ rotation.T
    detail, valid, names = [], [], []
    for group in spec['sources']:
        base = args.scene / group['directory']
        cameras = json.loads((args.scene / group['poses']).read_text(encoding='utf8'))['cameras']
        for camera in cameras:
            name = camera['id']
            if name not in group['views']:
                continue
            image = np.asarray(Image.open(base / f'{name}.png').convert('RGB'))
            depth = np.load(base / f'{name}_depth.npy')
            mask = cv2.imread(str(args.masks / f'{name}__floor.png'), cv2.IMREAD_GRAYSCALE)
            c2w = np.asarray(camera['c2w'])
            q = (world - c2w[:3, 3]) @ c2w[:3, :3]
            z = -q[:, :, 2]
            safe_z = np.maximum(.1, z)
            px = camera['cx'] + camera['fx']*q[:, :, 0]/safe_z
            py = camera['cy'] - camera['fy']*q[:, :, 1]/safe_z
            mx = (px * image.shape[1] / camera['width'] - .5).astype('float32')
            my = (py * image.shape[0] / camera['height'] - .5).astype('float32')
            rgb = cv2.remap(image, mx, my, cv2.INTER_LINEAR).astype('float32')
            dep = cv2.remap(depth, mx, my, cv2.INTER_NEAREST)
            m = cv2.remap(mask, (px-.5).astype('float32'), (py-.5).astype('float32'), cv2.INTER_NEAREST)
            red, green, blue = rgb.transpose(2, 0, 1)
            ok = ((m > 240) & (z > .1) & (abs(dep-z) < .095) & (red > 65)
                  & (red > green * 1.20) & (blue < green * .62))
            ok = cv2.erode(ok.astype('uint8'), np.ones((5, 5), np.uint8)).astype(bool)
            linear = ((.60*red + .40*green) / 255) ** 2.2
            weights = cv2.GaussianBlur(ok.astype('float32'), (0, 0), 17)
            average = cv2.GaussianBlur(linear * ok, (0, 0), 17) / np.maximum(weights, .005)
            contrast = np.clip(linear / np.maximum(average, .01), .35, 1.7)
            detail.append(np.where(ok, contrast, 0))
            valid.append(ok)
            names.append(name)
    valid = np.stack(valid)
    count = valid.sum(0)
    avg = np.sum(detail, axis=0) / np.maximum(count, 1)
    variance = np.sum((np.stack(detail) - avg) ** 2 * valid, axis=0) / np.maximum(count, 1)
    # The alpha channel is a confidence weight. One-view features and unresolved texture use the procedural floor.
    accepted = (count >= 2) & (variance < .10)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(accepted.astype('uint8'))
    keep = stats[:, cv2.CC_STAT_AREA] > 100
    keep[0] = False
    accepted = keep[labels]
    distance = cv2.distanceTransform(accepted.astype('uint8'), cv2.DIST_L2, 5)
    alpha = np.clip(distance / 8.0, 0, 1)
    gray = np.clip((.58 + .42*avg)/1.4, 0, 1)
    rgba = np.dstack((gray, gray, gray, alpha))
    out = args.scene / 'data/detail_decals/floor_grain.png'
    out.parent.mkdir(parents=True, exist_ok=True)
    img = Image.fromarray(np.rint(rgba*255).astype('uint8'))
    img.save(out)
    args.evidence.mkdir(parents=True, exist_ok=True)
    Image.fromarray((accepted*255).astype('uint8')).save(args.evidence / 'floor_grain_confidence.png')
    Image.fromarray(np.rint(np.where(accepted, gray, .5)*255).astype('uint8')).save(args.evidence / 'floor_grain_preview.png')
    report = {'views': names, 'accepted_texels': int(accepted.sum()), 'atlas_texels': n*n,
              'support_per_view_texels': {name: int(m.sum()) for name,m in zip(names,valid)}}
    (args.evidence / 'floor_grain_stats.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print(report)


if __name__ == '__main__':
    main()
