"""Rectify and pack visible Playroom children's book fronts for local verification."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', type=Path, required=True)
    parser.add_argument('--image', type=Path, required=True)
    args = parser.parse_args()
    data = json.loads((args.scene / 'work/kid_shelf.json').read_text(encoding='utf8'))
    image = np.asarray(Image.open(args.image).convert('RGB'))
    mask = np.zeros(image.shape[:2], dtype='uint8')
    for x0, y0, x1, y1 in data['views'][data['source_view']]:
        cv2.line(mask, (x0,y0), (x1,y1), 255, 20)
    clean = cv2.inpaint(image, mask, 6, cv2.INPAINT_TELEA)
    atlas = Image.new('RGB', (768, 768), (62, 44, 25))
    for index, (_, (x0,y0,x1,y1), _) in enumerate(data['books']):
        cropped = np.clip(clean[y0:y1, x0:x1] * np.array((.98,1.12,1.31)),0,255).astype('uint8')
        cover = Image.fromarray(cropped).resize((122,186),Image.Resampling.LANCZOS)
        atlas.paste(cover,(128*(index%6)+3,192*(index//6)+3))
    out = args.scene / 'data/detail_decals/kid_shelf_books.png'
    out.parent.mkdir(parents=True,exist_ok=True)
    atlas.save(out)


if __name__ == '__main__':
    main()
