"""Browser interaction tests (Playwright).

Run:  python -m pytest tests/e2e            (Edge by default; installed Microsoft Edge required)
      E2E_BROWSERS=msedge,firefox,webkit python -m pytest tests/e2e
Firefox/WebKit need `python -m playwright install firefox webkit` first.
The whole folder is skipped when Playwright is not installed.
"""
import os
import sys
import threading

import pytest

pw = pytest.importorskip('playwright.sync_api')

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

VIEWPORTS = [(320, 568), (390, 844), (768, 1024), (1440, 900), (1920, 1080)]


@pytest.fixture(scope='session')
def base_url():
    from werkzeug.serving import make_server
    from app import app
    server = make_server('127.0.0.1', 0, app, threaded=True)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown()


def _browsers():
    return [b.strip() for b in os.environ.get('E2E_BROWSERS', 'msedge').split(',') if b.strip()]


@pytest.fixture(scope='session')
def playwright_instance():
    with pw.sync_playwright() as p:
        yield p


@pytest.fixture(scope='session', params=_browsers())
def browser(request, playwright_instance):
    name = request.param
    args = []
    if name in ('msedge', 'chrome', 'chromium'):
        args = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
        launcher = playwright_instance.chromium
        kw = {} if name == 'chromium' else {'channel': name}
    else:
        launcher = getattr(playwright_instance, name)
        kw = {}
    try:
        b = launcher.launch(headless=True, args=args, **kw)
    except Exception as e:  # browser not installed
        pytest.skip(f'{name} unavailable: {str(e).splitlines()[0]}')
    b.name_for_tests = name
    yield b
    b.close()


@pytest.fixture
def new_page(browser, base_url):
    contexts = []

    def make(path='/', width=1440, height=900, reduced=False, offline=False, **ctx_kw):
        mobile = width < 700 and browser.name_for_tests != 'firefox'
        ctx = browser.new_context(viewport={'width': width, 'height': height},
                                  reduced_motion='reduce' if reduced else 'no-preference',
                                  has_touch=mobile, is_mobile=mobile, **ctx_kw)
        contexts.append(ctx)
        if offline:
            ctx.set_offline(True)
        page = ctx.new_page()
        page.errors = []
        page.on('pageerror', lambda e: page.errors.append(str(e)))
        if path is not None:
            page.goto(base_url + path, wait_until='load')
        return page

    yield make
    for c in contexts:
        c.close()
