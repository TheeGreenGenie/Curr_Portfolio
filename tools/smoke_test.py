"""Deployment smoke test — run against any running instance (local or production).

    python tools/smoke_test.py https://your-site.example
    python tools/smoke_test.py http://127.0.0.1:8080

Standard library only. Exits non-zero on the first failed check. Checks the route
contract, static assets, legacy redirects, security/caching headers, and one real
poetry unlock using a cookie jar (exercises SECRET_KEY + signed sessions).
"""
import http.cookiejar
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def main():
    base = sys.argv[1].rstrip('/')
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), NoRedirect)
    fails = []

    def get(path, method='GET', data=None):
        req = urllib.request.Request(base + path, data=data, method=method,
                                     headers={'User-Agent': 'swipas-smoke/1.0'})
        try:
            r = opener.open(req, timeout=20)
            return r.status, dict(r.headers), r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode('utf-8', 'replace')

    def check(name, ok):
        print(('PASS ' if ok else 'FAIL ') + name)
        if not ok:
            fails.append(name)

    expected = {
        '/': 200, '/creator': 200, '/poetry': 200, '/poetry/shitty-poetry-1': 200,
        '/poetry/shitty-poetry-1/myself': 200, '/poetry/shitty-poetry-1/demons-angels': 403,
        '/projects': 200, '/projects/more': 200, '/projects/ticket-leader': 200,
        '/documents/resume': 200, '/healthz': 200, '/definitely-missing': 404,
        '/static/css/swipas.css': 200, '/static/js/core.js': 200, '/static/js/landing3d.js': 200,
        '/static/swipas/signature.json': 200, '/static/swipas/signature-time.png': 200,
        '/static/swipas/international.json': 200, '/static/swipas/og-image.png': 200,
    }
    for path, code in expected.items():
        status, _, _ = get(path)
        check(f'{path} -> {code} (got {status})', status == code)

    status, headers, _ = get('/poetry/myself')
    check('legacy /poetry/myself -> 301 to reader', status == 301 and headers.get('Location', '').endswith('/poetry/shitty-poetry-1/myself'))

    status, _, body = get('/healthz')
    health = json.loads(body) if status == 200 else {}
    check(f'healthz content {health}', health.get('status') == 'ok' and health.get('live', 0) >= 1)

    status, headers, _ = get('/')
    check('security headers', headers.get('X-Content-Type-Options') == 'nosniff' and 'Referrer-Policy' in headers)

    # Real poetry unlock through the signed session cookie
    status, headers, body = get('/poetry/shitty-poetry-1/myself')
    check('reader not cacheable', 'no-store' in headers.get('Cache-Control', ''))
    m = re.search(r'id="key-value"[^>]*>([^<]+)<', body)
    check('key rendered at end of poem', bool(m))
    if m:
        data = urllib.parse.urlencode({'key': m.group(1)}).encode()
        status, headers, _ = get('/poetry/shitty-poetry-1/myself/unlock', 'POST', data)
        check('correct key unlocks next poem (303)', status == 303 and headers.get('Location', '').endswith('/demons-angels'))
        status, _, _ = get('/poetry/shitty-poetry-1/demons-angels')
        check('next poem readable after unlock', status == 200)
    cookie = next((c for c in jar if c.name == 'session'), None)
    check('session cookie is HttpOnly + persistent', bool(cookie) and cookie.expires is not None
          and cookie.has_nonstandard_attr('HttpOnly'))
    if base.startswith('https://'):
        check('session cookie Secure on https', bool(cookie) and cookie.secure)

    print(f'\n{len(fails)} failure(s)')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
