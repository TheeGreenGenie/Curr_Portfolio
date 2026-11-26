"""Trace the supplied Swipas logo art into editable production assets.

Run from the project root (needs numpy, pillow, scikit-image, scipy, fonttools, skia-pathops):

    python tools/trace_swipas.py

Inputs (never modified):
    static/swipas/source/swipas_black.jpg   cleanest reference (red ink + white globe on black)
    tools/fonts/BodoniModa.ttf              OFL font used for the dimensional "INTERNATIONAL"

Outputs:
    static/swipas/signature.json      signature outline shapes (globe units) + time-map metadata
    static/swipas/signature-time.png  "writing time" map: 0 = first ink, 254 = last ink, 255 = no ink
    static/swipas/international.json  glyph outline shapes for INTERNATIONAL (globe units)
    templates/_swipas_poster.svg      inline poster/fallback SVG (traced globe, traced signature, lettering)

Coordinate system ("globe units"): origin at the globe centre, +y up, globe radius = 1.
Everything is measured from the reference so the 3D scene and the poster share one layout.
"""
import json
import math
import os

import numpy as np
from PIL import Image
from scipy import ndimage
from skimage import measure, morphology
from skimage.graph import MCP_Geometric

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'static', 'swipas', 'source', 'swipas_black.jpg')
FONT = os.path.join(ROOT, 'tools', 'fonts', 'BodoniModa.ttf')
OUT = os.path.join(ROOT, 'static', 'swipas')
POSTER = os.path.join(ROOT, 'templates', '_swipas_poster.svg')

# Measured from the reference (see SWIPAS_AGILE_PLAN.md, Checkpoint 3 notes)
CX, CY, R = 1048.0, 1129.0, 337.0          # globe centre / radius in source pixels
GRID_DEG = 15                                # latitude + longitude spacing
LINE_HALF = 5.0                              # half the drawn line thickness (px)
INTL_X0, INTL_X1, INTL_BASE, INTL_CAP = 868, 1232, 1518, 29   # lettering box (px)
VIEW = (600, 760, 900, 800)                  # poster viewBox in source pixels


def to_units(x, y):
    return ((x - CX) / R, -(y - CY) / R)


def load_masks():
    im = np.array(Image.open(SRC).convert('RGB')).astype(int)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    red = (r > 110) & (g < 90) & (b < 90) & (r - g > 80)
    white = (r > 170) & (g > 170) & (b > 170)
    return red, white


def near_grid(h, w):
    """Pixels that lie on the 15-degree orthographic grid of the globe."""
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    dy, dx = yy - CY, xx - CX
    inside = dx * dx + dy * dy <= (R + LINE_HALF) ** 2
    on = np.zeros((h, w), bool)
    for lat in range(-75, 90, GRID_DEG):
        y_k = CY - R * math.sin(math.radians(-lat))
        on |= np.abs(yy - y_k) <= LINE_HALF
    s = np.clip(-dy / R, -1, 1)
    coslat = np.sqrt(np.maximum(0.0, 1 - s * s))
    for lon in range(-90, 91, GRID_DEG):
        x_k = CX + R * coslat * math.sin(math.radians(lon))
        on |= np.abs(xx - x_k) <= LINE_HALF
    return on & inside


def contours_of(mask, tol=0.4, min_len=12):
    """Sub-pixel outline polygons of a binary mask (outer + hole rings)."""
    smooth = ndimage.gaussian_filter(np.pad(mask, 2).astype(float), 0.9)
    rings = []
    for c in measure.find_contours(smooth, 0.5):
        c = measure.approximate_polygon(c, tol)
        if len(c) < 4:
            continue
        pts = [(float(p[1]) - 2, float(p[0]) - 2) for p in c]   # (x, y) source px
        if abs(_area(pts)) < min_len:
            continue
        rings.append(pts)
    return rings


def _area(pts):
    a = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        a += x1 * y2 - x2 * y1
    return a / 2


def _inside(pt, ring):
    x, y = pt
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def nest(rings):
    """Group rings into [{'outer': ring, 'holes': [ring, ...]}] by containment depth."""
    depth = []
    for i, ring in enumerate(rings):
        d = sum(1 for j, other in enumerate(rings) if j != i and _inside(ring[0], other))
        depth.append(d)
    shapes = []
    for i, ring in enumerate(rings):
        if depth[i] % 2 == 0:
            shapes.append({'outer': ring, 'holes': [], 'depth': depth[i]})
    for i, ring in enumerate(rings):
        if depth[i] % 2 == 1:
            owners = [s for s in shapes if s['depth'] == depth[i] - 1 and _inside(ring[0], s['outer'])]
            if owners:
                owners[0]['holes'].append(ring)
    return shapes


def svg_path(rings, nd=1):
    out = []
    for ring in rings:
        head = f'M{ring[0][0]:.{nd}f} {ring[0][1]:.{nd}f}'
        body = ''.join(f'L{x:.{nd}f} {y:.{nd}f}' for x, y in ring[1:])
        out.append(head + body + 'Z')
    return ''.join(out)


def unit_shapes(shapes, nd=4):
    def conv(ring):
        # three.js Shapes expect CCW outers / CW holes in a y-up space; ShapeUtils
        # fixes winding itself, so only convert units here.
        return [[round(v, nd) for v in to_units(x, y)] for x, y in ring]
    return [{'outer': conv(s['outer']), 'holes': [conv(h) for h in s['holes']]} for s in shapes]


def writing_time(red):
    """Geodesic 'ink arrival' time inside the signature, normalised 0..1.

    The body is written from the tip of the opening S stroke; the slash over the
    i (a separate stroke above the body) is written last, left to right.
    """
    labels, n = ndimage.label(red)
    sizes = ndimage.sum(red, labels, range(1, n + 1))
    order = np.argsort(sizes)[::-1] + 1
    body = labels == order[0]
    others = [labels == k for k in order[1:] if sizes[k - 1] > 40]
    time = np.full(red.shape, np.inf)

    def geodesic(mask, start):
        cost = np.where(mask, 1.0, np.inf)
        mcp = MCP_Geometric(cost)
        dist, _ = mcp.find_costs([start])
        dist[~mask] = np.inf
        return dist

    # Start of the body: the upper end of the first (leftmost) stroke.
    skel = morphology.skeletonize(body)
    ys, xs = np.nonzero(skel)
    nb = ndimage.convolve(skel.astype(int), np.ones((3, 3), int), mode='constant')
    ends = [(y, x) for y, x in zip(ys, xs) if nb[y, x] == 2]
    left = min(xs)
    first = [(y, x) for y, x in ends if x < left + 90]
    start = min(first, key=lambda p: p[0])            # topmost end in the first stroke
    d = geodesic(body, start)
    d_body = d / np.nanmax(np.where(np.isfinite(d), d, np.nan))
    time[body] = d_body[body] * 0.86

    span = 0.12 / max(1, len(others))
    for i, m in enumerate(sorted(others, key=lambda m: np.nonzero(m)[1].min())):
        ys2, xs2 = np.nonzero(m)
        s2 = (ys2[np.argmin(xs2)], xs2.min())
        d2 = geodesic(m, s2)
        d2 = d2 / np.nanmax(np.where(np.isfinite(d2), d2, np.nan))
        time[m] = 0.88 + i * span + d2[m] * span
    return time, start


def international_shapes():
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    from fontTools.pens.basePen import BasePen

    from fontTools.ttLib.removeOverlaps import removeOverlaps
    font = instantiateVariableFont(TTFont(FONT), {'wght': 420, 'opsz': 28})
    removeOverlaps(font)          # variable fonts overlap contours (e.g. "A"); union them first
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    upm = font['head'].unitsPerEm
    cap = font['OS/2'].sCapHeight or 0.7 * upm

    class FlatPen(BasePen):
        def __init__(self, glyphset):
            super().__init__(glyphset)
            self.rings, self.cur = [], []

        def _moveTo(self, p):
            self.cur = [p]

        def _lineTo(self, p):
            self.cur.append(p)

        def _qCurveToOne(self, p1, p2):
            p0 = self.cur[-1]
            for i in range(1, 7):
                t = i / 6
                self.cur.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))

        def _curveToOne(self, p1, p2, p3):
            p0 = self.cur[-1]
            for i in range(1, 9):
                t = i / 8
                mt = 1 - t
                self.cur.append((mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0],
                                 mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]))

        def _closePath(self):
            if len(self.cur) > 2:
                self.rings.append(self.cur)
            self.cur = []

        _endPath = _closePath

    text = 'INTERNATIONAL'
    glyphs, advance = [], 0.0
    for ch in text:
        name = cmap[ord(ch)]
        pen = FlatPen(gs)
        gs[name].draw(pen)
        glyphs.append((advance, pen.rings))
        advance += gs[name].width
    natural = advance
    # Match the reference: cap height INTL_CAP px, total width INTL_X1 - INTL_X0 px.
    scale = INTL_CAP / cap
    width_px = INTL_X1 - INTL_X0
    tracking = (width_px - natural * scale) / (len(text) - 1) / scale   # font units
    letters = []
    for i, (x0, rings) in enumerate(glyphs):
        off = x0 + i * tracking
        conv = []
        for ring in rings:
            pts = [(INTL_X0 + (px + off) * scale, INTL_BASE - py * scale) for px, py in ring]
            conv.append(pts)
        letters.append({'char': text[i], 'shapes': nest(conv)})
    return letters, tracking / upm


def main():
    red, white = load_masks()
    h, w = red.shape

    # ── Signature (exclude the lettering band below the globe) ────────────
    sig = red.copy()
    sig[1400:, :] = False
    sig = morphology.remove_small_objects(sig, max_size=29)
    sig_rings = contours_of(sig)
    sig_shapes = nest(sig_rings)

    # Writing-time map, cropped to the signature box with padding.
    time, start = writing_time(sig)
    ys, xs = np.nonzero(sig)
    pad = 10
    x0, x1, y0, y1 = xs.min() - pad, xs.max() + pad, ys.min() - pad, ys.max() + pad
    crop = time[y0:y1 + 1, x0:x1 + 1]
    finite = np.isfinite(crop)
    # Spread each ink value a few pixels outward so filtered/antialiased edges never read "no ink".
    _, (iy, ix) = ndimage.distance_transform_edt(~finite, return_indices=True)
    spread = crop[iy, ix]
    dist = ndimage.distance_transform_edt(~finite)
    img = np.where(dist <= 6, np.clip(spread * 254, 0, 254), 255).astype(np.uint8)
    Image.fromarray(img).save(os.path.join(OUT, 'signature-time.png'), optimize=True)

    bx0, by1 = to_units(x0, y0)
    bx1, by0 = to_units(x1 + 1, y1 + 1)
    with open(os.path.join(OUT, 'signature.json'), 'w', encoding='utf-8') as f:
        json.dump({
            'source': 'static/swipas/source/swipas_black.jpg',
            'units': 'globe radius = 1, origin at globe centre, +y up',
            'timeMap': {'file': 'signature-time.png', 'bounds': [round(bx0, 4), round(by0, 4), round(bx1, 4), round(by1, 4)],
                        'note': 'pixel value / 254 = writing progress; 255 = no ink'},
            'start': [round(v, 4) for v in to_units(start[1], start[0])],
            'shapes': unit_shapes(sig_shapes),
        }, f, separators=(',', ':'))

    # ── Globe for the poster: white lines plus the grid hidden under the ink ──
    grid = near_grid(h, w)
    globe = white | (sig & grid)
    globe[1470:, :] = False
    globe = morphology.remove_small_objects(globe, max_size=39)
    globe_rings = contours_of(globe, tol=0.5)

    # ── INTERNATIONAL ─────────────────────────────────────────────────────
    letters, tracking_em = international_shapes()
    with open(os.path.join(OUT, 'international.json'), 'w', encoding='utf-8') as f:
        json.dump({
            'font': 'Bodoni Moda (SIL OFL 1.1), wght 420, opsz 28',
            'tracking_em': round(tracking_em, 4),
            'letters': [{'char': L['char'], 'shapes': unit_shapes(L['shapes'])} for L in letters],
        }, f, separators=(',', ':'))
    intl_rings = [r for L in letters for s in L['shapes'] for r in [s['outer']] + s['holes']]

    # ── Poster SVG (inline Jinja partial; colours come from CSS tokens) ───
    vx, vy, vw, vh = VIEW
    svg = f'''{{# Generated by tools/trace_swipas.py from static/swipas/source/swipas_black.jpg. Edit the
   source art or the tool, then re-run it; do not hand-edit the coordinates. #}}
<svg class="sw-poster" viewBox="{vx} {vy} {vw} {vh}" xmlns="http://www.w3.org/2000/svg"
     role="img" aria-labelledby="sw-poster-title" focusable="false">
  <title id="sw-poster-title">Swipas International logo: a hand-drawn wireframe globe with the cursive Swipas signature written across it and the word International beneath.</title>
  <path class="sw-poster-globe" fill-rule="evenodd" d="{svg_path(globe_rings)}"/>
  <path class="sw-poster-intl" fill-rule="nonzero" d="{svg_path(intl_rings, 2)}"/>
  <g class="sw-poster-ink">
    <path class="sw-poster-signature" fill-rule="evenodd" d="{svg_path(sig_rings)}"/>
    <path class="sw-poster-hit" d="{svg_path(sig_rings)}" fill="none" stroke="transparent" stroke-width="16" pointer-events="stroke"/>
  </g>
</svg>
'''
    with open(POSTER, 'w', encoding='utf-8') as f:
        f.write(svg)

    print('signature rings', len(sig_rings), 'shapes', len(sig_shapes))
    print('globe rings', len(globe_rings))
    print('time map', img.shape, 'start px', start)
    print('poster bytes', len(svg.encode()))


if __name__ == '__main__':
    main()
