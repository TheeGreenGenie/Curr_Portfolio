"""Render static/swipas/og-image.png (1200x630 social preview) from the traced poster SVG.

    python tools/make_og_image.py [colorway]      # default: black

Needs playwright + an installed Edge/Chrome. Re-run after re-tracing the logo.
"""
import os
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from content import COLORWAYS, LOGO_INK  # noqa: E402


def main():
    cw = COLORWAYS[sys.argv[1] if len(sys.argv) > 1 else 'black']
    svg = open(os.path.join(ROOT, 'templates', '_swipas_poster.svg'), encoding='utf-8').read().split('#}', 1)[1]
    html = f"""<!doctype html><html><body style="margin:0;width:1200px;height:630px;display:grid;place-items:center;
      background:radial-gradient(130% 95% at 50% 38%, {cw['bg']} 0%, {cw['bg']} 42%, {cw['deep']} 100%)">
      <style>.sw-poster{{height:580px;width:auto}}.sw-poster-globe{{fill:#fff}}
      .sw-poster-intl,.sw-poster-signature{{fill:{LOGO_INK}}}</style>{svg}</body></html>"""
    with sync_playwright() as p:
        b = p.chromium.launch(channel='msedge', headless=True)
        page = b.new_page(viewport={'width': 1200, 'height': 630})
        page.set_content(html)
        page.screenshot(path=os.path.join(ROOT, 'static', 'swipas', 'og-image.png'))
        b.close()
    print('wrote static/swipas/og-image.png')


if __name__ == '__main__':
    main()
