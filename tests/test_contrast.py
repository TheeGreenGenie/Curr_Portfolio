"""Checkpoint 8 / test matrix "Color": WCAG 2.2 AA contrast for every colorway AND for
every intermediate colour a 2.5 s transition passes through.

Text never sits directly on the stage; it sits on translucent ink panels/chrome. So the
effective background is the panel composited over the (possibly mid-transition) stage.
"""
import itertools
import os
import re

import pytest

import content

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = open(os.path.join(ROOT, 'static', 'css', 'swipas.css'), encoding='utf-8').read()


def token(name):
    m = re.search(r'--' + re.escape(name) + r':\s*([^;]+);', CSS)
    return m.group(1).strip()


def parse(c):
    c = c.strip()
    if c.startswith('#'):
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (1.0,)
    m = re.match(r'rgba?\(([^)]+)\)', c)
    parts = [p.strip() for p in m.group(1).split(',')]
    return tuple(float(p) for p in parts[:3]) + (float(parts[3]) if len(parts) > 3 else 1.0,)


def over(top, bottom):
    a = top[3]
    return tuple(top[i] * a + bottom[i] * (1 - a) for i in range(3)) + (1.0,)


def lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def stages():
    """Every colorway plus 9 interpolation points between every pair of colorways."""
    cws = [parse(cw['bg']) for cw in content.COLORWAYS.values()]
    out = list(cws)
    for a, b in itertools.permutations(cws, 2):
        for k in range(1, 10):
            t = k / 10
            out.append(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)) + (1.0,))
    return out


STAGES = stages()
PANEL = parse(token('panel'))
CHROME = parse('rgba(8,8,10,.82)')            # .sw-chrome / .deck-controls background
WHITE, INK = parse('#FFFFFF'), parse('#0B0B0D')


@pytest.mark.parametrize('fg, minimum', [('fg', 4.5), ('fg-muted', 4.5), ('warn', 4.5), ('ok', 3.0)])
def test_text_on_panels_over_every_stage_colour(fg, minimum):
    colour = parse(token(fg))
    worst = min(ratio(colour, over(PANEL, s)) for s in STAGES)
    assert worst >= minimum, worst


def test_text_on_raised_chips():
    raise_ = parse(token('panel-raise'))
    worst = min(ratio(parse(token('fg-muted')), over(raise_, over(PANEL, s))) for s in STAGES)
    assert worst >= 4.5, worst


def test_floating_chrome_text():
    worst = min(ratio(WHITE, over(CHROME, s)) for s in STAGES)
    assert worst >= 4.5, worst


def test_buttons_and_key_reveal():
    assert ratio(INK, WHITE) >= 7


def test_focus_ring_is_visible_on_any_stage():
    # Dual ring: white outline + black shadow; at least one of them reaches 3:1 everywhere.
    worst = min(max(ratio(WHITE, s), ratio(parse('#000000'), s)) for s in STAGES)
    assert worst >= 3, worst


def test_transition_duration_token():
    assert token('dur-color') == '2500ms'
    assert 'cubic-bezier(.65, 0, .35, 1)' in token('ease-color')
