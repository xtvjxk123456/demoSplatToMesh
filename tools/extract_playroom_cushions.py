"""Generate Playroom cushion front maps from the calibrated splat close-up and masks."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', type=Path, required=True)
    parser.add_argument('--evidence-dir', type=Path, required=True)
    args = parser.parse_args()
    work = args.scene / 'work'
    config = json.loads((args.scene / 'scene_config.json').read_text(encoding='utf8'))
    yaw = np.deg2rad(config['coordinate_system']['room_yaw_deg'])
    c, s = np.cos(yaw), np.sin(yaw)
    room = np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))
    cameras = {cam['id']: cam for cam in json.loads((work / 'poses_cushions.json').read_text())['cameras']}
    spec = json.loads((work / 'cushions.json').read_text())
    out = args.scene / 'data/detail_decals'
    out.mkdir(parents=True, exist_ok=True)
    size = 512
    line = (np.arange(size) + .5) / size * 2 - 1
    u, v = np.meshgrid(line, -line)
    radius = np.hypot(u, v)
    # Extend the front through the atlas padding so filtering cannot pick up the curtain.
    factor = np.maximum(radius / .992, 1)
    u, v = u / factor, v / factor
    w = np.sqrt(np.maximum(0, 1 - u*u - v*v))
    for key, part in spec['parts'].items():
        view = part['texture_view']
        camera = cameras[view]
        yaw, tilt = part['yaw_rad'], part['tilt_rad']
        forward = np.array((-np.cos(yaw)*np.cos(tilt), -np.sin(yaw)*np.cos(tilt), np.sin(tilt)))
        right = np.array((np.sin(yaw), -np.cos(yaw), 0))
        axes = np.stack((right, np.cross(forward, right), forward))
        surf = np.asarray(part['center_local_m']) + (np.stack((u, v, w), axis=-1) * part['radii_m']) @ axes
        surf[:, :, 2] = np.maximum(.0125, surf[:, :, 2])
        pose = np.asarray(camera['c2w'])
        x, y, z = ((surf @ room.T - pose[:3, 3]) @ pose[:3, :3]).transpose(2, 0, 1)
        uvx = (camera['cx'] - camera['fx']*x/z - .5).astype('float32')
        uvy = (camera['cy'] + camera['fy']*y/z - .5).astype('float32')
        image = np.asarray(Image.open(args.evidence_dir / 'reference' / f'{view}.png').convert('RGB'))
        mask = np.asarray(Image.open(args.evidence_dir / f'{view}_{key}_mask.png').convert('L'))
        inside = cv2.erode((mask > 128).astype('uint8'), np.ones((7, 7), np.uint8)) > 0
        nearest = distance_transform_edt(~inside, return_distances=False, return_indices=True)
        pixels = cv2.remap(image[tuple(nearest)], uvx, uvy, cv2.INTER_LINEAR).astype(float) / 255
        # Modest compensation for the warm reference illumination before rendering with Cycles.
        pixels = np.clip(pixels * np.array((.94, 1.07, 1.21)), 0, 1)
        back = np.asarray(part['back_srgb'])
        transition = np.clip((radius - .84) / .19, 0, 1)[:, :, None]
        pixels = pixels * (1 - transition) + back * transition
        Image.fromarray(np.rint(pixels * 255).astype('uint8')).save(out / f'cushion_{key}.png')


if __name__ == '__main__':
    main()
