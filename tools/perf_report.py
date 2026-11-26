"""Measure page weight and landing frame rate against the documented budgets.

    python tools/perf_report.py http://127.0.0.1:5000 [--gpu]

Budgets (SWIPAS_AGILE_PLAN.md, Checkpoint 8):
  * landing first-load, excluding the 3D module and fonts ............ <= 200 KB transferred
  * 3D payload (three.js + addon + signature/lettering/time map) ....... <= 250 KB transferred
  * web fonts ........................................................... <= 250 KB transferred
  * any primary page's images on first load ............................. <= 600 KB
  * landing animation: 60 fps target; < 22 fps sustained => automatic poster fallback
Headless runs use software WebGL (SwiftShader), so fps here is a worst-case lower bound
unless --gpu is passed on a machine with a GPU.
"""
import sys

from playwright.sync_api import sync_playwright

PAGES = ['/', '/creator', '/poetry', '/poetry/shitty-poetry-1/myself', '/projects', '/projects/more',
         '/projects/ticket-leader']

SIZES_JS = """() => performance.getEntriesByType('resource').concat(performance.getEntriesByType('navigation'))
  .map(e => ({name: e.name, type: e.initiatorType, size: e.transferSize || e.encodedBodySize || 0, decoded: e.decodedBodySize || 0}))"""

FPS_JS = """() => new Promise(res => { let n = 0; const t0 = performance.now();
  const f = () => { n++; if (performance.now() - t0 < 3000) requestAnimationFrame(f); else res(n / ((performance.now() - t0) / 1000)); };
  requestAnimationFrame(f); })"""


def classify(e):
    n = e['name']
    if 'fonts.g' in n:
        return 'fonts'
    if 'three' in n or n.endswith(('signature.json', 'international.json', 'signature-time.png', 'landing3d.js')):
        return '3d'
    if e['type'] == 'image' or n.endswith(('.png', '.webp', '.jpg', '.svg')):
        return 'images'
    return 'core'


def main():
    base = sys.argv[1].rstrip('/')
    gpu = '--gpu' in sys.argv
    args = [] if gpu else ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
    with sync_playwright() as p:
        b = p.chromium.launch(channel='msedge', headless=True, args=args)
        for path in PAGES:
            ctx = b.new_context(viewport={'width': 1440, 'height': 900})
            page = ctx.new_page()
            # Live-site previews are third-party documents: excluded from this site's budget.
            ctx.route('**/*', lambda route: route.abort() if route.request.frame != page.main_frame
                      and route.request.frame.parent_frame is not None else route.continue_())
            seen = []
            page.on('requestfinished', lambda r: seen.append(r))
            page.goto(base + path, wait_until='load')
            page.wait_for_timeout(2500)
            buckets, biggest = {}, []
            for r in seen:
                try:
                    size = r.sizes()['responseBodySize'] + r.sizes()['responseHeadersSize']
                except Exception:
                    continue
                e = {'name': r.url, 'type': r.resource_type, 'size': size}
                k = classify(e)
                buckets[k] = buckets.get(k, 0) + size
                biggest.append((size, r.url))
            line = '  '.join(f'{k}={v / 1024:.0f}KB' for k, v in sorted(buckets.items()))
            extra = ''
            if path == '/':
                fps = page.evaluate(FPS_JS)
                render = page.get_attribute('.identity', 'data-render')
                extra = f'  render={render} fps={fps:.0f}'
            print(f'{path:<36} {line}{extra}')
            if '-v' in sys.argv:
                for size, url in sorted(biggest, reverse=True)[:4]:
                    print(f'      {size / 1024:7.0f}KB  {url[:110]}')
            ctx.close()
        b.close()


if __name__ == '__main__':
    main()
