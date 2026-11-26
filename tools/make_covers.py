"""Book covers and tab thumbnails cut from the supplied Swipas colorway images.

    python tools/make_covers.py

Writes, for every colorway in static/swipas/source/swipas_<name>.jpg:
    static/swipas/covers/<name>.webp   600x800 portrait crop (poetry book covers)
    static/swipas/thumbs/<name>.webp   240x240 square crop   (landing link tabs)
The crops are centred on the logo (globe + signature + INTERNATIONAL), measured on the
2100 px references. Originals are never modified.
"""
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'static', 'swipas', 'source')
CX, CY = 1040, 1150          # logo centre in the 2100x2100 references
JOBS = [('covers', 1200, 1600, (600, 800)), ('thumbs', 1000, 1000, (240, 240))]


def main():
    for folder, w, h, size in JOBS:
        os.makedirs(os.path.join(ROOT, 'static', 'swipas', folder), exist_ok=True)
    n = 0
    for name in sorted(os.listdir(SRC)):
        if not (name.startswith('swipas_') and name.endswith('.jpg')) or 'cropped' in name:
            continue
        colorway = name[len('swipas_'):-4]
        with Image.open(os.path.join(SRC, name)) as im:
            im = im.convert('RGB')
            if im.size != (2100, 2100):
                continue
            for folder, w, h, size in JOBS:
                box = (CX - w // 2, CY - h // 2, CX + w // 2, CY + h // 2)
                out = os.path.join(ROOT, 'static', 'swipas', folder, colorway + '.webp')
                im.crop(box).resize(size, Image.LANCZOS).save(out, 'WEBP', quality=82, method=6)
                n += 1
    print('written', n)


if __name__ == '__main__':
    main()
