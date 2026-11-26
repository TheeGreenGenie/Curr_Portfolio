"""Generate lightweight WebP derivatives of project images (dev tool; needs Pillow).

    python tools/make_derivatives.py

For every image under static/images/projects/<id>/ it writes
    static/images/derived/projects/<id>/<stem>.thumb.webp     240 px wide  (archive cards)
    static/images/derived/projects/<id>/<stem>.preview.webp   1280 px wide (showcase, detail, galleries)
and for static/images/profile/*  ->  derived/profile/<stem>.{thumb 240, preview 640}.webp
Originals are never modified; the lightbox still opens the original file. The app uses a
derivative only when it exists (app.image_variant), so skipping this step is safe — pages
just get heavier. Re-run after adding screenshots. Existing up-to-date files are skipped.
"""
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGES = os.path.join(ROOT, 'static', 'images')
# (source folder under static/images, {label: max width})
SETS = [('projects', {'thumb': 240, 'preview': 1280}),
        ('profile', {'thumb': 240, 'preview': 640})]
EXTS = ('.png', '.jpg', '.jpeg', '.webp', '.gif')


def main():
    made = skipped = 0
    before = after = 0
    jobs = []
    for folder, sizes in SETS:
        base = os.path.join(IMAGES, folder)
        dirs = [os.path.join(base, d) for d in sorted(os.listdir(base))] + [base]
        jobs += [(d, sizes) for d in dirs if os.path.isdir(d)]
    for src_dir, sizes in jobs:
        rel_dir = os.path.relpath(src_dir, IMAGES)
        for name in sorted(os.listdir(src_dir)):
            if not name.lower().endswith(EXTS):
                continue
            src = os.path.join(src_dir, name)
            stem = os.path.splitext(name)[0]
            out_dir = os.path.join(IMAGES, 'derived', rel_dir)
            os.makedirs(out_dir, exist_ok=True)
            with Image.open(src) as im:
                im = im.convert('RGBA') if im.mode in ('P', 'LA', 'RGBA') else im.convert('RGB')
                for label, width in sizes.items():
                    out = os.path.join(out_dir, f'{stem}.{label}.webp')
                    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
                        skipped += 1
                        continue
                    w = min(width, im.width)
                    h = round(im.height * w / im.width)
                    im.resize((w, h), Image.LANCZOS).save(out, 'WEBP', quality=78 if label == 'preview' else 70, method=6)
                    made += 1
                    if label == 'preview':
                        before += os.path.getsize(src)
                        after += os.path.getsize(out)
    print(f'derivatives written: {made}, up to date: {skipped}')
    if before:
        print(f'preview weight {before / 1e6:.1f} MB -> {after / 1e6:.1f} MB')


if __name__ == '__main__':
    sys.exit(main())
