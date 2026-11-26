"""Screenshots for visual checks (dev tool; needs `pip install playwright` and an
installed Microsoft Edge or Chrome — no browser download required).

    python tools/shots.py OUT_DIR BASE_URL path[#hash][@WxH][~wait][!reduced] ...

Example:
    python tools/shots.py shots http://127.0.0.1:5055 /@390x844 /projects@1440x900~4
Viewport defaults to 1440x900, wait to 2.5 s. Prints console errors and any
horizontal/vertical page overflow it detects.
"""
import os
import sys

from playwright.sync_api import sync_playwright

OVERFLOW_JS = """() => {
  const d = document.documentElement;
  return {sw: d.scrollWidth, cw: d.clientWidth, sh: document.body.scrollHeight, ch: innerHeight,
          render: (document.querySelector('[data-render]') || {}).dataset?.render || null};
}"""


def main():
    out, base = sys.argv[1], sys.argv[2].rstrip('/')
    os.makedirs(out, exist_ok=True)
    channel = os.environ.get('SHOTS_CHANNEL', 'msedge')
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=channel, headless=True,
                                    args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        for spec in sys.argv[3:]:
            reduced = spec.endswith('!reduced')
            spec = spec.replace('!reduced', '')
            wait = 2.5
            if '~' in spec:
                spec, wait = spec.rsplit('~', 1)
                wait = float(wait)
            size = '1440x900'
            if '@' in spec:
                spec, size = spec.rsplit('@', 1)
            w, h = map(int, size.split('x'))
            ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=w < 700, has_touch=w < 700,
                                      reduced_motion='reduce' if reduced else 'no-preference')
            page = ctx.new_page()
            errors = []
            page.on('console', lambda m: errors.append(f'{m.type}: {m.text}') if m.type in ('error', 'warning') else None)
            page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
            page.goto(base + spec, wait_until='load')
            page.wait_for_timeout(int(wait * 1000))
            name = (spec.strip('/').replace('/', '_').replace('?', '_').replace('=', '-').replace('#', '_') or 'home')
            name += f'_{w}x{h}{"_reduced" if reduced else ""}.png'
            page.screenshot(path=os.path.join(out, name))
            info = page.evaluate(OVERFLOW_JS)
            flag = ' OVERFLOW-X' if info['sw'] > info['cw'] else ''
            print('saved', name, info, flag)
            for e in errors:
                print('   ', e[:240])
            ctx.close()
        browser.close()


if __name__ == '__main__':
    main()
