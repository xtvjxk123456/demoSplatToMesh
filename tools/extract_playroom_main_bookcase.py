"""Project annotated Playroom bookcase contents and pack their front artwork."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw


SHELF_LOW = (2.131, 1.817, 1.507, 1.199, .870)
SHELF_HIGH = (2.410, 2.106, 1.792, 1.482, 1.174)
TILE = (96, 144)
COLUMNS = 12


def separate_depths(contents):
    """Keep the measured faces close while separating volumes with overlapping XZ profiles."""
    clearance = .002
    for tier in range(len(SHELF_LOW)):
        ordered = sorted((entry for entry in contents if entry['tier'] == tier),
                         key=lambda entry: entry['front_local_m'][0][1])
        outlines = [np.asarray(entry['front_local_m'], dtype='float32')[:, [0, 2]]
                    for entry in ordered]
        layers = [entry['front_local_m'][0][1] for entry in ordered]
        minimum = [.005 if entry['kind'] == 'paper' else .014 for entry in ordered]
        clashes = [[] for _ in ordered]
        for i, face in enumerate(outlines):
            for j in range(i):
                area, _ = cv2.intersectConvexConvex(face, outlines[j])
                if area > 1e-8:
                    clashes[j].append(i)
                    layers[i] = max(layers[i], layers[j] + minimum[j] + clearance)
        for i, entry in enumerate(ordered):
            y = layers[i]
            limit = min((layers[j] - clearance for j in clashes[i]), default=1.679)
            entry['model_thickness_m'] = min(entry['thickness_m'], limit - y)
            if entry['model_thickness_m'] <= 0:
                raise ValueError(f"No depth available for {entry['label']} in tier {tier}")
            for point in entry['front_local_m']:
                point[1] = round(y, 6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', type=Path, required=True)
    args = parser.parse_args()
    root = args.scene
    spec_file = root / 'work/main_bookcase.json'
    spec = json.loads(spec_file.read_text(encoding='utf8'))
    cameras = json.loads((root / spec['pose_file']).read_text(encoding='utf8'))['cameras']
    camera = next(c for c in cameras if c['id'] == spec['source_view'])
    evidence = root / spec['evidence_dir']
    source = evidence / 'reference' / spec['source_view']
    image = Image.open(source.with_suffix('.png')).convert('RGB')
    rgb = np.asarray(image)
    depth = np.load(source.with_name(source.name + '_depth.npy'))
    pose = np.asarray(camera['c2w'])
    yaw = json.loads((root / 'scene_config.json').read_text(encoding='utf8'))['coordinate_system']['room_yaw_deg']
    angle = np.deg2rad(yaw)
    c, s = np.cos(angle), np.sin(angle)
    room = np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))
    origin = pose[:3, 3] @ room

    def ray(uv):
        x = (uv[:, 0] - camera['cx']) / camera['fx']
        y = -(uv[:, 1] - camera['cy']) / camera['fy']
        return np.column_stack((x, y, -np.ones_like(x))) @ pose[:3, :3].T @ room

    tile_w, tile_h = TILE
    rows = (len(spec['contents']) + COLUMNS - 1) // COLUMNS
    atlas = Image.new('RGB', (COLUMNS * tile_w, rows * tile_h), (94, 72, 49))
    overlay = image.copy()
    draw = ImageDraw.Draw(overlay)
    for i, record in enumerate(spec['contents']):
        uv = np.asarray(record['front_quad_px'], dtype='float32')
        tier = record['tier']
        low, high = SHELF_LOW[tier], SHELF_HIGH[tier]
        mask = np.zeros(depth.shape, dtype='uint8')
        cv2.fillConvexPoly(mask, np.rint(uv).astype('int32'), 1)
        yy, xx = np.where(cv2.erode(mask, np.ones((5, 5), np.uint8)))
        samples = origin + ray(np.column_stack((xx + .5, yy + .5))) * depth[yy, xx, None]
        samples = samples[(samples[:, 1] > 1.36) & (samples[:, 1] < 1.71)]
        face_depth = float(np.clip(np.median(samples[:, 1]) if len(samples) else 1.55, 1.396, 1.648))
        corner_rays = ray(uv)
        corners = origin + corner_rays * ((face_depth - origin[1]) / corner_rays[:, 1])[:, None]
        corners[:, 0] = np.clip(corners[:, 0], spec['x_bounds'][0] + .0195, spec['x_bounds'][1] - .0205)
        corners[:, 2] = np.clip(corners[:, 2], low + .0007, high - .004)
        if record['supported']:
            corners[:2, 2] = low + .0007
        assert min(corners[2:, 2]) > max(corners[:2, 2]) + .002, (i, record['label'], corners)
        record['front_local_m'] = corners.round(6).tolist()
        record['depth_samples'] = len(samples)
        xy = ((i % COLUMNS) * tile_w + 3, (i // COLUMNS) * tile_h + 3)
        dst = np.array(((0, tile_h-7), (tile_w-7, tile_h-7), (tile_w-7, 0), (0, 0)), dtype='float32')
        matrix = cv2.getPerspectiveTransform(uv, dst)
        cropped = cv2.warpPerspective(rgb, matrix, (tile_w-6, tile_h-6), flags=cv2.INTER_CUBIC)
        atlas.paste(Image.fromarray(np.clip(cropped * (1.02, 1.13, 1.32), 0, 255).astype('uint8')), xy)
        left, top = xy
        record['atlas_uv_bounds'] = [(left + .5) / atlas.width, 1 - (top + tile_h - 6.5) / atlas.height,
                                     (left + tile_w - 6.5) / atlas.width, 1 - (top + .5) / atlas.height]
        draw.line([tuple(p) for p in list(uv) + [uv[0]]], fill=(0, 238, 197), width=1)
    for entry in spec['contents']:
        if 'stack_on' not in entry:
            continue
        support = next(item for item in spec['contents']
                       if item['tier'] == entry['tier'] and item['label'] == entry['stack_on'])
        support_top = max(point[2] for point in support['front_local_m'])
        for point in entry['front_local_m'][:2]:
            point[2] = max(point[2], support_top + .0005)
    separate_depths(spec['contents'])
    output = root / 'data/detail_decals/main_bookcase.png'
    output.parent.mkdir(parents=True, exist_ok=True)
    atlas.save(output)
    overlay.save(evidence / 'main_bookcase_annotations.jpg', quality=94)
    spec_file.write_text(json.dumps(spec, indent=2) + '\n', encoding='utf8')


if __name__ == '__main__':
    main()
