"""Extract the visible yellow handprint and desk package surfaces from calibrated splat views."""
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


ROOT = Path('scenes/playroom')


def main():
    spec = json.loads((ROOT / 'work/desk_top_refit.json').read_text(encoding='utf8'))
    source = ROOT / spec['evidence_dir'] / 'reference/meas_desk_top_front.png'
    image = np.asarray(Image.open(source).convert('RGB'))
    dest = np.asarray(((0, 0), (159, 0), (159, 207), (0, 207)), dtype=np.float32)
    quad = np.asarray([(701, 551), (784, 552), (782, 657), (701, 658)], dtype=np.float32)
    homography = cv2.getPerspectiveTransform(quad, dest)
    print_rgb = cv2.warpPerspective(image, homography, (160, 208), flags=cv2.INTER_CUBIC)
    print_rgb = np.clip(print_rgb * (1.0, 1.14, 1.33), 0, 255).astype(np.uint8)
    Image.fromarray(print_rgb).save(ROOT / 'data/detail_decals/desk_handprint.png')


if __name__ == '__main__':
    main()
