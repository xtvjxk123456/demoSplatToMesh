"""Prepare the local Playroom cloud cushion atlas from its calibrated reference crop."""
import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--mask', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    rgb = np.asarray(Image.open(args.image).convert('RGB'))
    mask = np.asarray(Image.open(args.mask).convert('L'))
    inside = cv2.erode(mask, np.ones((5, 5), np.uint8)) > 127
    indices = distance_transform_edt(~inside, return_distances=False, return_indices=True)
    capture = rgb[tuple(indices)][685:843,318:619]
    scaled = np.clip(capture * np.array((1.04,1.17,1.30)),0,255).astype('uint8')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(scaled).save(args.out)


if __name__ == '__main__':
    main()
